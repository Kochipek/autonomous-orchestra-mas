/**
 * Web Audio API Sample-Accurate Orchestral Engine & Hardware Clock Scheduler
 * Kanal 0: Konser Piyanosu | Kanal 1: 1. Keman | Kanal 2: Çello | Kanal 3: 2. Keman
 *
 * - Offline bundled FluidR3_GM acoustic multisamples (/static/samples/, ~684 KB total) with automatic
 *   oscillator fallback and live A/B sound-mode toggle ([MUS-08 / 5-B])
 * - Persistent 4-channel GainNode + StereoPannerNode buses for instant 0 ms Mute/Unmute ([MUS-07])
 * - Full Piano articulation shaping ([MUS-01])
 * - Gentle measure-boundary anchor nudging for EWMA drift auto-resync ([SYNC-02 / 8-A])
 */

const CHANNEL_PAN = {
  piano: -0.14,
  violin_1: -0.28,
  violin_2: 0.24,
  cello: 0.32,
};

const OFFLINE_SAMPLE_MAP = {
  piano: [
    [33, "A1"], [38, "D2"], [43, "G2"], [48, "C3"], [53, "F3"], [57, "A3"],
    [62, "D4"], [67, "G4"], [72, "C5"], [77, "F5"], [81, "A5"], [86, "D6"],
  ],
  violin: [
    [55, "G3"], [60, "C4"], [65, "F4"], [69, "A4"], [74, "D5"], [79, "G5"], [83, "B5"], [86, "D6"],
  ],
  cello: [
    [36, "C2"], [41, "F2"], [45, "A2"], [50, "D3"], [55, "G3"], [60, "C4"], [65, "F4"], [69, "A4"],
  ],
};

export class OrchestraAudioEngine {
  constructor() {
    this.ctx = null;
    this.masterGain = null;
    this.compressor = null;
    this.reverbNode = null;
    this.reverbGain = null;
    this.dryGain = null;
    this.channelBuses = {};

    this.soundMode = "samples"; // "samples" (offline bundled FluidR3_GM) | "oscillator"
    this.sampleBuffers = { piano: [], violin: [], cello: [] };
    this.samplesLoaded = false;
    this._samplesLoadingPromise = null;

    this.audioStartTime = 0;
    this.isPlaying = false;
    this.masterVolume = 0.78;
    this.mutedAgents = new Set();
    this.faultMutedAgents = new Set();
    this.maestroHaltedAgents = new Set();
    this.scheduledEventIds = new Set();
    this.eventIdsByMeasure = new Map();
    this.activeNodes = new Set();
    this.nodesByMeasure = new Map();
    this._currentSchedulingMeasure = 0;
    this.lastScheduleLeadMs = 0;
    this.onContextStateChange = null;
  }

  async ensureContext() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx({ latencyHint: "interactive" });

      this.compressor = this.ctx.createDynamicsCompressor();
      this.compressor.threshold.value = -14;
      this.compressor.knee.value = 18;
      this.compressor.ratio.value = 4;
      this.compressor.attack.value = 0.005;
      this.compressor.release.value = 0.16;

      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = this.masterVolume;

      this.dryGain = this.ctx.createGain();
      this.dryGain.gain.value = 0.84;

      this.reverbNode = this.ctx.createConvolver();
      this.reverbNode.buffer = this._createHallImpulse(this.ctx, 1.85, 2.6);

      this.reverbGain = this.ctx.createGain();
      this.reverbGain.gain.value = 0.24;

      this.dryGain.connect(this.compressor);
      this.reverbNode.connect(this.reverbGain);
      this.reverbGain.connect(this.compressor);
      this.compressor.connect(this.masterGain);
      this.masterGain.connect(this.ctx.destination);

      for (const [agent, panVal] of Object.entries(CHANNEL_PAN)) {
        const gain = this.ctx.createGain();
        const isSilent =
          this.mutedAgents.has(agent) || this.faultMutedAgents.has(agent) || this.maestroHaltedAgents.has(agent);
        gain.gain.value = isSilent ? 0.0 : 1.0;
        const panner = this.ctx.createStereoPanner();
        panner.pan.value = panVal;
        gain.connect(panner);
        panner.connect(this.dryGain);
        panner.connect(this.reverbNode);
        this.channelBuses[agent] = { gain, panner };
      }

      this.ctx.onstatechange = () => {
        if (typeof this.onContextStateChange === "function") {
          this.onContextStateChange(this.ctx.state);
        }
      };
    }

    if (this.ctx.state === "suspended") {
      await this.ctx.resume();
    }

    // Load offline bundled MP3 multisamples once from local server (/static/samples/)
    if (!this.samplesLoaded && !this._samplesLoadingPromise) {
      this._samplesLoadingPromise = this._loadOfflineSamples();
    }
    if (this._samplesLoadingPromise) {
      await this._samplesLoadingPromise;
    }
  }

  async _loadOfflineSamples() {
    if (!this.ctx) return;
    let loadedCount = 0;
    const tasks = [];

    for (const [bank, entries] of Object.entries(OFFLINE_SAMPLE_MAP)) {
      this.sampleBuffers[bank] = [];
      for (const [midi, name] of entries) {
        tasks.push(
          fetch(`/static/samples/${bank}/${name}.mp3`)
            .then((res) => {
              if (!res.ok) throw new Error(`HTTP ${res.status}`);
              return res.arrayBuffer();
            })
            .then((buf) => this.ctx.decodeAudioData(buf))
            .then((decoded) => {
              this.sampleBuffers[bank].push({ midi, buffer: decoded });
              loadedCount++;
            })
            .catch(() => {
              // Individual sample unavailable -> oscillator fallback handles automatically
            })
        );
      }
    }

    await Promise.all(tasks);
    this.samplesLoaded = loadedCount > 0;
    this._samplesLoadingPromise = null;
  }

  setSoundMode(mode) {
    this.soundMode = mode === "oscillator" ? "oscillator" : "samples";
    return this.soundMode;
  }

  /**
   * Immediately re-schedules all upcoming notes from cached MeasureBundles using the new soundMode
   * so switching between Offline Acoustic Samples and Oscillators takes effect on the very next note (~50-200 ms).
   */
  rescheduleBundles(bundles) {
    if (!this.ctx || !this.isPlaying || !bundles) return;
    this._stopActiveNodes();
    this.scheduledEventIds.clear();
    const now = this.ctx.currentTime;
    for (const bundle of bundles) {
      if (!bundle || !Array.isArray(bundle.events)) continue;
      for (const ev of bundle.events) {
        const startSec = this.audioStartTime + ev.timestamp_ms / 1000.0;
        if (startSec < now + 0.015) continue;
        const durSec = Math.max(0.08, ev.duration_ms / 1000.0);
        this.scheduledEventIds.add(ev.event_id);
        this._scheduleVoice(ev, startSec, durSec);
      }
    }
  }

  _findNearestSample(bank, targetMidi) {
    const list = this.sampleBuffers[bank];
    if (!list || !list.length) return null;
    let best = list[0];
    let bestDist = Math.abs(targetMidi - best.midi);
    for (let i = 1; i < list.length; i++) {
      const d = Math.abs(targetMidi - list[i].midi);
      if (d < bestDist) {
        bestDist = d;
        best = list[i];
      }
    }
    return best;
  }

  _createHallImpulse(ctx, durationSec, decay) {
    const rate = ctx.sampleRate;
    const length = Math.floor(rate * durationSec);
    const impulse = ctx.createBuffer(2, length, rate);
    for (let ch = 0; ch < 2; ch++) {
      const data = impulse.getChannelData(ch);
      for (let i = 0; i < length; i++) {
        const env = Math.pow(1 - i / length, decay);
        const noise = (Math.random() * 2 - 1) * env;
        data[i] = i > 0 ? data[i - 1] * 0.45 + noise * 0.55 : noise;
      }
    }
    return impulse;
  }

  setMasterVolume(vol) {
    this.masterVolume = Math.max(0, Math.min(1, vol));
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(this.masterVolume, this.ctx.currentTime, 0.03);
    }
  }

  _applyBusGain(agent, timeConst = 0.012) {
    const bus = this.channelBuses[agent];
    if (bus && this.ctx) {
      const isSilent =
        this.mutedAgents.has(agent) || this.faultMutedAgents.has(agent) || this.maestroHaltedAgents.has(agent);
      bus.gain.gain.setTargetAtTime(isSilent ? 0.0 : 1.0, this.ctx.currentTime, timeConst);
    }
  }

  toggleMuteAgent(agent) {
    let muted;
    if (this.mutedAgents.has(agent)) {
      this.mutedAgents.delete(agent);
      muted = false;
    } else {
      this.mutedAgents.add(agent);
      muted = true;
    }
    this._applyBusGain(agent, 0.012);
    return muted;
  }

  /**
   * Option B: Instant 0 ms fault silence (8 ms anti-click ramp) independent of manual Mute toggle.
   */
  setFaultMuted(agent, isFaulted) {
    if (isFaulted) {
      this.faultMutedAgents.add(agent);
    } else {
      this.faultMutedAgents.delete(agent);
    }
    this._applyBusGain(agent, 0.008);
  }

  syncFaultMutes(faultedList = []) {
    const nextSet = new Set(faultedList || []);
    for (const agent of Object.keys(CHANNEL_PAN)) {
      const shouldMute = nextSet.has(agent);
      const wasMuted = this.faultMutedAgents.has(agent);
      if (shouldMute !== wasMuted) {
        this.setFaultMuted(agent, shouldMute);
      }
    }
  }

  setMaestroHalted(agent, isHalted) {
    if (isHalted) {
      this.maestroHaltedAgents.add(agent);
    } else {
      this.maestroHaltedAgents.delete(agent);
    }
    this._applyBusGain(agent, 0.028);
  }

  clearMaestroHalts() {
    this.maestroHaltedAgents.clear();
    for (const agent of Object.keys(CHANNEL_PAN)) {
      this._applyBusGain(agent, 0.012);
    }
  }

  clearFaultMutes() {
    this.faultMutedAgents.clear();
    this.maestroHaltedAgents.clear();
    for (const agent of Object.keys(CHANNEL_PAN)) {
      this._applyBusGain(agent, 0.008);
    }
  }

  startSession(preRollMs = 400) {
    if (!this.ctx) return;
    this._stopActiveNodes();
    this.scheduledEventIds.clear();
    this.eventIdsByMeasure.clear();
    this.clearFaultMutes();
    this.audioStartTime = this.ctx.currentTime + preRollMs / 1000.0;
    this.isPlaying = true;
  }

  syncAnchor(serverElapsedMs, rttMs = 0) {
    if (!this.ctx) return false;
    this._stopActiveNodes();
    this.scheduledEventIds.clear();
    this.eventIdsByMeasure.clear();
    const estElapsedSec = (serverElapsedMs + rttMs / 2.0) / 1000.0;
    this.audioStartTime = this.ctx.currentTime - estElapsedSec;
    this.isPlaying = true;
    return true;
  }

  /**
   * Gentle measure-boundary anchor micro-alignment for client-side EWMA drift auto-resync ([SYNC-02 / 8-A]).
   * Positive driftMs means browser DAC is ahead of server -> shift audioStartTime slightly forward (+deltaSec).
   */
  nudgeAnchorMs(deltaMs) {
    if (!this.ctx || !this.isPlaying) return;
    const clamped = Math.max(-15.0, Math.min(15.0, deltaMs));
    this.audioStartTime += clamped / 1000.0;
  }

  pauseSession() {
    this.isPlaying = false;
    this._stopActiveNodes();
  }

  stopSession() {
    this.isPlaying = false;
    this.scheduledEventIds.clear();
    this.eventIdsByMeasure.clear();
    this.clearFaultMutes();
    this._stopActiveNodes();
  }

  /**
   * Option B: Surgically cancels ONLY the scheduled future audio nodes belonging to `measure` (e.g. N+1)
   * without interrupting a single currently sounding note of Measure N.
   */
  cancelMeasure(measure) {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const nodes = this.nodesByMeasure.get(measure);
    if (nodes) {
      for (const node of nodes) {
        try {
          if (typeof node.stop === "function") {
            node.stop(now + 0.005);
          }
          if (typeof node.disconnect === "function") {
            node.disconnect();
          }
        } catch (_) {
          // already stopped
        }
        this.activeNodes.delete(node);
      }
      this.nodesByMeasure.delete(measure);
    }
    const ids = this.eventIdsByMeasure.get(measure);
    if (ids) {
      for (const id of ids) {
        this.scheduledEventIds.delete(id);
      }
      this.eventIdsByMeasure.delete(measure);
    }
  }

  _stopActiveNodes() {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    for (const node of this.activeNodes) {
      try {
        if (typeof node.stop === "function") {
          node.stop(now + 0.02);
        }
      } catch (_) {
        // already stopped
      }
    }
    this.activeNodes.clear();
    this.nodesByMeasure.clear();
  }

  getElapsedMs() {
    if (!this.ctx || !this.isPlaying) return 0;
    return (this.ctx.currentTime - this.audioStartTime) * 1000.0;
  }

  midiToFreq(midi) {
    return 440.0 * Math.pow(2, (midi - 69) / 12.0);
  }

  scheduleMeasureBundle(bundle) {
    if (!this.ctx || !this.isPlaying) return { scheduled: 0, leadMs: 0 };

    // Option B: If this bundle is a pre-emptive re-buffer replacement for Measure N+1,
    // atomically cancel ONLY Measure N+1's old scheduled nodes before scheduling the replacement.
    if (bundle.rebuffered) {
      this.cancelMeasure(bundle.measure);
    }

    const measureStartAudio = this.audioStartTime + bundle.measure_start_offset_ms / 1000.0;
    const leadMs = (measureStartAudio - this.ctx.currentTime) * 1000.0;
    this.lastScheduleLeadMs = leadMs;

    let idBucket = this.eventIdsByMeasure.get(bundle.measure);
    if (!idBucket) {
      idBucket = new Set();
      this.eventIdsByMeasure.set(bundle.measure, idBucket);
    }

    let count = 0;
    for (const ev of bundle.events) {
      if (this.scheduledEventIds.has(ev.event_id)) continue;
      this.scheduledEventIds.add(ev.event_id);
      idBucket.add(ev.event_id);

      const startSec = this.audioStartTime + ev.timestamp_ms / 1000.0;
      if (startSec < this.ctx.currentTime - 0.12) continue;

      const safeStart = Math.max(this.ctx.currentTime + 0.008, startSec);
      const durSec = Math.max(0.08, ev.duration_ms / 1000.0);

      this._scheduleVoice(ev, safeStart, durSec);
      count++;
    }

    // Prune very old measure tracking buckets
    for (const mKey of this.eventIdsByMeasure.keys()) {
      if (mKey < bundle.measure - 5) {
        this.eventIdsByMeasure.delete(mKey);
        this.nodesByMeasure.delete(mKey);
      }
    }

    if (this.scheduledEventIds.size > 1200) {
      const keep = Array.from(this.scheduledEventIds).slice(-500);
      this.scheduledEventIds = new Set(keep);
    }

    return { scheduled: count, leadMs };
  }

  _scheduleVoice(ev, startSec, durSec) {
    const bus = this.channelBuses[ev.agent];
    if (!bus) return;
    this._currentSchedulingMeasure = ev.measure || 0;

    const ctx = this.ctx;
    const velNorm = Math.max(0.12, Math.min(1.0, ev.velocity / 127.0));

    if (ev.agent === "piano") {
      bus.panner.pan.setTargetAtTime(ev.compensated ? -0.05 : CHANNEL_PAN.piano, startSec, 0.03);
    }

    // Prefer offline acoustic FluidR3_GM multisamples when enabled & loaded ([MUS-08 / 5-B])
    if (this.soundMode === "samples" && this.samplesLoaded) {
      const bank = ev.agent === "violin_1" || ev.agent === "violin_2" ? "violin" : ev.agent;
      const sample = this._findNearestSample(bank, ev.midi);
      if (sample) {
        this._playSampledVoice(ctx, bus.gain, sample, ev, velNorm, startSec, durSec);
        return;
      }
    }

    // Automatic oscillator fallback
    const freq = this.midiToFreq(ev.midi);
    if (ev.agent === "piano") {
      this._synthPiano(ctx, bus.gain, freq, velNorm, startSec, durSec, ev.compensated, ev.articulation);
    } else if (ev.agent === "cello") {
      this._synthCello(ctx, bus.gain, freq, velNorm, startSec, durSec, ev.articulation);
    } else if (ev.agent === "violin_1") {
      this._synthViolin(ctx, bus.gain, freq, velNorm, startSec, durSec, ev.articulation, 2850, 0.22);
    } else if (ev.agent === "violin_2") {
      this._synthViolin(ctx, bus.gain, freq, velNorm, startSec, durSec, ev.articulation, 2250, 0.17);
    }
  }

  _playSampledVoice(ctx, destBus, sample, ev, vel, start, dur) {
    const src = ctx.createBufferSource();
    src.buffer = sample.buffer;
    const semitoneDiff = ev.midi - sample.midi;
    src.playbackRate.setValueAtTime(Math.pow(2, semitoneDiff / 12.0), start);

    const art = (ev.articulation || "").toLowerCase();
    const isSoft = art.includes("soft") || art.includes("dolce");
    const isCrisp = art.includes("staccato") || art.includes("marcato");
    const isCantabile = art.includes("cantabile") || art.includes("rich");

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    let cutoff = 6800;
    if (ev.agent === "piano") {
      cutoff = ev.compensated ? 7600 : isCantabile ? 6400 : isSoft ? 2900 : 5200;
    } else if (ev.agent === "violin_2") {
      cutoff = 4200;
    } else if (ev.agent === "cello") {
      cutoff = isCrisp ? 2800 : 2100;
    }
    filter.frequency.setValueAtTime(cutoff, start);

    // Subtle vibrato modulation for bowed strings when legato_vibrato is active
    let vibOsc = null;
    if ((ev.agent === "violin_1" || ev.agent === "violin_2") && art.includes("vibrato")) {
      vibOsc = ctx.createOscillator();
      const vibGain = ctx.createGain();
      vibOsc.frequency.setValueAtTime(5.2, start);
      vibGain.gain.setValueAtTime(0, start);
      vibGain.gain.linearRampToValueAtTime(11, start + Math.min(0.24, dur * 0.5)); // +/-11 cents
      vibOsc.connect(vibGain);
      vibGain.connect(src.detune);
    }

    const env = ctx.createGain();
    // Loudness-matched to Web Audio Oscillators (FluidR3_GM MP3s have conservative -18..-24 dBFS headroom)
    const gainScale =
      ev.agent === "piano"
        ? ev.compensated ? 1.62 : isSoft ? 1.05 : 1.38
        : ev.agent === "violin_1"
        ? 1.28
        : ev.agent === "violin_2"
        ? 0.98
        : 1.48;
    const peak = gainScale * vel;
    const attack = ev.agent === "piano" ? (isCrisp ? 0.004 : isSoft ? 0.015 : 0.008) : (isCrisp ? 0.025 : 0.045);
    const release = ev.agent === "piano" ? (isCrisp ? 0.09 : isCantabile ? 0.38 : 0.28) : 0.16;

    env.gain.setValueAtTime(0.0001, start);
    env.gain.linearRampToValueAtTime(peak, start + attack);
    env.gain.setValueAtTime(peak * 0.9, start + Math.max(attack + 0.02, dur - 0.03));
    env.gain.exponentialRampToValueAtTime(0.0008, start + dur + release);

    src.connect(filter);
    filter.connect(env);
    env.connect(destBus);

    const stopAt = start + dur + release + 0.05;
    src.start(start);
    this._trackOsc(src, stopAt);
    if (vibOsc) {
      vibOsc.start(start);
      this._trackOsc(vibOsc, stopAt);
    }
  }

  _trackOsc(osc, stopAt) {
    const m = this._currentSchedulingMeasure;
    this.activeNodes.add(osc);
    if (m > 0) {
      let bucket = this.nodesByMeasure.get(m);
      if (!bucket) {
        bucket = new Set();
        this.nodesByMeasure.set(m, bucket);
      }
      bucket.add(osc);
    }
    osc.onended = () => {
      this.activeNodes.delete(osc);
      const bucket = this.nodesByMeasure.get(m);
      if (bucket) {
        bucket.delete(osc);
        if (bucket.size === 0) this.nodesByMeasure.delete(m);
      }
    };
    osc.stop(stopAt);
  }

  _synthPiano(ctx, destBus, freq, vel, start, dur, compensated, articulation = "baroque_arpeggio") {
    const art = (articulation || "").toLowerCase();
    const isCantabile = art.includes("cantabile") || art.includes("rich");
    const isSoft = art.includes("soft") || art.includes("dolce");
    const isCrisp = art.includes("staccato") || art.includes("marcato");

    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    osc1.type = "triangle";
    osc2.type = "sine";
    osc1.frequency.setValueAtTime(freq, start);
    osc2.frequency.setValueAtTime(freq * 2.0, start);

    const osc2Gain = ctx.createGain();
    const h2Level = compensated ? 0.32 : isCantabile ? 0.27 : isSoft ? 0.13 : isCrisp ? 0.26 : 0.20;
    osc2Gain.gain.setValueAtTime(h2Level, start);
    osc2Gain.gain.exponentialRampToValueAtTime(0.02, start + Math.min(dur, isCrisp ? 0.22 : 0.55));

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    const cutoffMult = compensated ? 6.5 : isCantabile ? 5.6 : isSoft ? 3.2 : isCrisp ? 6.0 : 4.8;
    const cutoffCap = compensated ? 4800 : isCantabile ? 4100 : isSoft ? 2100 : 3200;
    const cutoff = Math.min(cutoffCap, freq * cutoffMult);
    const releaseTail = isCrisp ? 0.08 : isCantabile ? 0.34 : isSoft ? 0.28 : 0.24;

    filter.frequency.setValueAtTime(cutoff, start);
    filter.frequency.exponentialRampToValueAtTime(Math.max(420, freq * 1.8), start + dur + releaseTail);

    const env = ctx.createGain();
    const basePeak = compensated ? 0.28 : isCantabile ? 0.24 : isSoft ? 0.17 : 0.21;
    const peak = basePeak * vel;
    const attack = isCrisp ? 0.004 : isSoft ? 0.018 : isCantabile ? 0.012 : 0.009;

    env.gain.setValueAtTime(0.0001, start);
    env.gain.linearRampToValueAtTime(peak, start + attack);
    env.gain.exponentialRampToValueAtTime(peak * (isCrisp ? 0.25 : 0.45), start + Math.min(0.28, dur * 0.6));
    env.gain.exponentialRampToValueAtTime(0.0008, start + dur + releaseTail);

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(env);
    env.connect(destBus);

    osc1.start(start);
    osc2.start(start);
    const stopAt = start + dur + releaseTail + 0.04;
    this._trackOsc(osc1, stopAt);
    this._trackOsc(osc2, stopAt);
  }

  _synthViolin(ctx, destBus, freq, vel, start, dur, articulation, filterFreq, baseGain) {
    const oscA = ctx.createOscillator();
    const oscB = ctx.createOscillator();
    oscA.type = "sawtooth";
    oscB.type = "triangle";
    oscA.frequency.setValueAtTime(freq, start);
    oscB.frequency.setValueAtTime(freq * 1.0022, start);

    const vibOsc = ctx.createOscillator();
    const vibGain = ctx.createGain();
    const hasVibrato = (articulation || "").includes("vibrato");
    vibOsc.frequency.setValueAtTime(5.3, start);
    vibGain.gain.setValueAtTime(0.0, start);
    vibGain.gain.linearRampToValueAtTime(hasVibrato ? freq * 0.0065 : freq * 0.0025, start + Math.min(0.22, dur * 0.5));
    vibOsc.connect(vibGain);
    vibGain.connect(oscA.frequency);
    vibGain.connect(oscB.frequency);

    const lp = ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.setValueAtTime(filterFreq, start);
    lp.Q.value = 1.1;

    const hp = ctx.createBiquadFilter();
    hp.type = "highpass";
    hp.frequency.setValueAtTime(190, start);

    const mixA = ctx.createGain();
    const mixB = ctx.createGain();
    mixA.gain.value = 0.42;
    mixB.gain.value = 0.58;

    const env = ctx.createGain();
    const peak = baseGain * vel;
    const attack = Math.min(0.075, dur * 0.24);
    const release = 0.13;

    env.gain.setValueAtTime(0.0001, start);
    env.gain.linearRampToValueAtTime(peak, start + attack);
    env.gain.setValueAtTime(peak * 0.88, start + Math.max(attack + 0.02, dur - 0.04));
    env.gain.exponentialRampToValueAtTime(0.0008, start + dur + release);

    oscA.connect(mixA);
    oscB.connect(mixB);
    mixA.connect(lp);
    mixB.connect(lp);
    lp.connect(hp);
    hp.connect(env);
    env.connect(destBus);

    oscA.start(start);
    oscB.start(start);
    vibOsc.start(start);
    const stopAt = start + dur + release + 0.04;
    this._trackOsc(oscA, stopAt);
    this._trackOsc(oscB, stopAt);
    this._trackOsc(vibOsc, stopAt);
  }

  _synthCello(ctx, destBus, freq, vel, start, dur, articulation) {
    const oscSaw = ctx.createOscillator();
    const oscSub = ctx.createOscillator();
    oscSaw.type = "sawtooth";
    oscSub.type = "sine";
    oscSaw.frequency.setValueAtTime(freq, start);
    oscSub.frequency.setValueAtTime(freq, start);

    const sawGain = ctx.createGain();
    const subGain = ctx.createGain();
    sawGain.gain.value = 0.48;
    subGain.gain.value = 0.52;

    const lp = ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.setValueAtTime((articulation || "").includes("marcato") ? 1150 : 820, start);
    lp.Q.value = 1.6;

    const env = ctx.createGain();
    const peak = 0.27 * vel;
    const attack = (articulation || "").includes("marcato") ? 0.035 : 0.085;
    const release = 0.18;

    env.gain.setValueAtTime(0.0001, start);
    env.gain.linearRampToValueAtTime(peak, start + attack);
    env.gain.setValueAtTime(peak * 0.85, start + Math.max(attack + 0.02, dur - 0.06));
    env.gain.exponentialRampToValueAtTime(0.0008, start + dur + release);

    oscSaw.connect(sawGain);
    oscSub.connect(subGain);
    sawGain.connect(lp);
    subGain.connect(lp);
    lp.connect(env);
    env.connect(destBus);

    oscSaw.start(start);
    oscSub.start(start);
    const stopAt = start + dur + release + 0.05;
    this._trackOsc(oscSaw, stopAt);
    this._trackOsc(oscSub, stopAt);
  }
}
