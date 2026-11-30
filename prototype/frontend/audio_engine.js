/**
 * Web Audio API Sample-Accurate Orchestral Synthesizer & Hardware Clock Scheduler
 * Kanal 0: Konser Piyanosu | Kanal 1: 1. Keman | Kanal 2: Çello | Kanal 3: 2. Keman
 *
 * Tüm notalar JavaScript setTimeout yerine doğrudan donanım ses saati (AudioContext.currentTime)
 * üzerine mutlak zaman damgalarıyla zamanlanır — sıfır ritmik kayma (zero jitter/drift).
 */

export class OrchestraAudioEngine {
  constructor() {
    this.ctx = null;
    this.masterGain = null;
    this.compressor = null;
    this.reverbNode = null;
    this.reverbGain = null;
    this.dryGain = null;

    this.audioStartTime = 0;
    this.isPlaying = false;
    this.masterVolume = 0.78;
    this.mutedAgents = new Set();
    this.scheduledEventIds = new Set();
    this.activeNodes = new Set();
    this.lastScheduleLeadMs = 0;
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
    }

    if (this.ctx.state === "suspended") {
      await this.ctx.resume();
    }
  }

  _createHallImpulse(ctx, durationSec, decay) {
    const rate = ctx.sampleRate;
    const length = Math.floor(rate * durationSec);
    const impulse = ctx.createBuffer(2, length, rate);
    for (let ch = 0; ch < 2; ch++) {
      const data = impulse.getChannelData(ch);
      for (let i = 0; i < length; i++) {
        const env = Math.pow(1 - i / length, decay);
        // Yumuşak konser salonu yansıması (yüksek frekans sönümlü)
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

  toggleMuteAgent(agent) {
    if (this.mutedAgents.has(agent)) {
      this.mutedAgents.delete(agent);
      return false;
    }
    this.mutedAgents.add(agent);
    return true;
  }

  startSession(preRollMs = 400) {
    if (!this.ctx) return;
    this.scheduledEventIds.clear();
    this.audioStartTime = this.ctx.currentTime + preRollMs / 1000.0;
    this.isPlaying = true;
  }

  stopSession() {
    this.isPlaying = false;
    this.scheduledEventIds.clear();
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
  }

  getElapsedMs() {
    if (!this.ctx || !this.isPlaying) return 0;
    return (this.ctx.currentTime - this.audioStartTime) * 1000.0;
  }

  midiToFreq(midi) {
    return 440.0 * Math.pow(2, (midi - 69) / 12.0);
  }

  /**
   * Look-Ahead Measure Bundle içindeki tüm zaman damgalı MIDI olaylarını
   * donanım ses saatine (AudioContext.currentTime) kesin olarak zamanlar.
   */
  scheduleMeasureBundle(bundle) {
    if (!this.ctx || !this.isPlaying) return { scheduled: 0, leadMs: 0 };

    const measureStartAudio = this.audioStartTime + bundle.measure_start_offset_ms / 1000.0;
    const leadMs = (measureStartAudio - this.ctx.currentTime) * 1000.0;
    this.lastScheduleLeadMs = leadMs;

    let count = 0;
    for (const ev of bundle.events) {
      if (this.scheduledEventIds.has(ev.event_id)) continue;
      this.scheduledEventIds.add(ev.event_id);

      const startSec = this.audioStartTime + ev.timestamp_ms / 1000.0;
      if (startSec < this.ctx.currentTime - 0.12) continue; // geçmiş olayları atla

      const safeStart = Math.max(this.ctx.currentTime + 0.008, startSec);
      const durSec = Math.max(0.08, ev.duration_ms / 1000.0);

      this._scheduleVoice(ev, safeStart, durSec);
      count++;
    }

    // Bellek temizliği
    if (this.scheduledEventIds.size > 1200) {
      const keep = Array.from(this.scheduledEventIds).slice(-500);
      this.scheduledEventIds = new Set(keep);
    }

    return { scheduled: count, leadMs };
  }

  _scheduleVoice(ev, startSec, durSec) {
    if (this.mutedAgents.has(ev.agent)) return;

    const ctx = this.ctx;
    const freq = this.midiToFreq(ev.midi);
    const velNorm = Math.max(0.12, Math.min(1.0, ev.velocity / 127.0));

    if (ev.agent === "piano") {
      this._synthPiano(ctx, freq, velNorm, startSec, durSec, ev.compensated);
    } else if (ev.agent === "cello") {
      this._synthCello(ctx, freq, velNorm, startSec, durSec, ev.articulation);
    } else if (ev.agent === "violin_1") {
      this._synthViolin(ctx, freq, velNorm, startSec, durSec, ev.articulation, -0.28, 2850, 0.22);
    } else if (ev.agent === "violin_2") {
      this._synthViolin(ctx, freq, velNorm, startSec, durSec, ev.articulation, 0.24, 2250, 0.17);
    }
  }

  _connectToBus(node, panVal) {
    const panner = this.ctx.createStereoPanner();
    panner.pan.value = panVal;
    node.connect(panner);
    panner.connect(this.dryGain);
    panner.connect(this.reverbNode);
  }

  _trackOsc(osc, stopAt) {
    this.activeNodes.add(osc);
    osc.onended = () => this.activeNodes.delete(osc);
    osc.stop(stopAt);
  }

  _synthPiano(ctx, freq, vel, start, dur, compensated) {
    // Sıcak konser piyanosu: temel + 2. harmonik + yumuşak çekiç parlaklığı
    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    osc1.type = "triangle";
    osc2.type = "sine";
    osc1.frequency.setValueAtTime(freq, start);
    osc2.frequency.setValueAtTime(freq * 2.0, start);

    const osc2Gain = ctx.createGain();
    osc2Gain.gain.setValueAtTime(compensated ? 0.32 : 0.2, start);
    osc2Gain.gain.exponentialRampToValueAtTime(0.02, start + Math.min(dur, 0.55));

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    const cutoff = compensated ? Math.min(4800, freq * 6.5) : Math.min(3200, freq * 4.8);
    filter.frequency.setValueAtTime(cutoff, start);
    filter.frequency.exponentialRampToValueAtTime(Math.max(420, freq * 1.8), start + dur + 0.25);

    const env = ctx.createGain();
    const peak = (compensated ? 0.29 : 0.21) * vel;
    env.gain.setValueAtTime(0.0001, start);
    env.gain.linearRampToValueAtTime(peak, start + 0.009);
    env.gain.exponentialRampToValueAtTime(peak * 0.42, start + Math.min(0.28, dur * 0.6));
    env.gain.exponentialRampToValueAtTime(0.0008, start + dur + 0.24);

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(env);
    this._connectToBus(env, compensated ? -0.05 : -0.14);

    osc1.start(start);
    osc2.start(start);
    this._trackOsc(osc1, start + dur + 0.28);
    this._trackOsc(osc2, start + dur + 0.28);
  }

  _synthViolin(ctx, freq, vel, start, dur, articulation, pan, filterFreq, baseGain) {
    // İki hafif detune edilmiş yaylı osilatörü + yumuşak vibrato LFO + gövde rezonans filtresi
    const oscA = ctx.createOscillator();
    const oscB = ctx.createOscillator();
    oscA.type = "sawtooth";
    oscB.type = "triangle";
    oscA.frequency.setValueAtTime(freq, start);
    oscB.frequency.setValueAtTime(freq * 1.0022, start);

    // Vibrato (özellikle legato_vibrato için)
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
    this._connectToBus(env, pan);

    oscA.start(start);
    oscB.start(start);
    vibOsc.start(start);
    const stopAt = start + dur + release + 0.04;
    this._trackOsc(oscA, stopAt);
    this._trackOsc(oscB, stopAt);
    this._trackOsc(vibOsc, stopAt);
  }

  _synthCello(ctx, freq, vel, start, dur, articulation) {
    // Zengin sıcak çello: testere + alt sinüs temeli + ahşap gövde düşük geçiren filtre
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
    this._connectToBus(env, 0.32);

    oscSaw.start(start);
    oscSub.start(start);
    const stopAt = start + dur + release + 0.05;
    this._trackOsc(oscSaw, stopAt);
    this._trackOsc(oscSub, stopAt);
  }
}
