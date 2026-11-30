import { OrchestraAudioEngine } from "/static/audio_engine.js";

const AGENT_META = {
  maestro: {
    label: "MaestroAgent",
    role: "Conductor",
    group: "OrchestraGroup",
    duty: "Tempo & Norms",
    color: "#8b2635",
    channel: "—",
    faultVerb: "",
  },
  violin_1: {
    label: "Violin1Agent",
    role: "Concertmaster",
    group: "StringsGroup",
    duty: "Lead Melody",
    color: "#b07424",
    channel: "Ch 1",
    faultVerb: "Snap String",
  },
  violin_2: {
    label: "Violin2Agent",
    role: "SectionLeader",
    group: "StringsGroup",
    duty: "Canon Voice",
    color: "#b84a5b",
    channel: "Ch 3",
    faultVerb: "Bow Fault",
  },
  piano: {
    label: "PianoAgent",
    role: "SectionLeader",
    group: "HarmonyKeysGroup",
    duty: "Harmony & Backup",
    color: "#2b5f8a",
    channel: "Ch 0",
    faultVerb: "Key Lock",
  },
  cello: {
    label: "CelloAgent",
    role: "Instrumentalist",
    group: "StringsGroup",
    duty: "Ground Bass",
    color: "#6b4682",
    channel: "Ch 2",
    faultVerb: "Snap Bass",
  },
};

const INSTRUMENTS = ["violin_1", "violin_2", "piano", "cello"];
const AGENT_ORDER = ["maestro", ...INSTRUMENTS];

const STAGE_POS = {
  piano: { x: 176, y: 146 },
  cello: { x: 584, y: 148 },
  violin_1: { x: 164, y: 260 },
  violin_2: { x: 596, y: 260 },
  maestro: { x: 380, y: 270 },
};

const SVG_NS = "http://www.w3.org/2000/svg";
const audio = new OrchestraAudioEngine();

const state = {
  ws: null,
  connected: false,
  running: false,
  playingMeasure: 0,
  bufferedMeasure: 0,
  bpm: 72,
  baseBpm: 72,
  bundles: new Map(),
  currentLookaheadWindowMs: 3333,
  currentLookaheadDeadlineMs: 3093,
  faultedAgents: new Set(),
  compensationMap: {},
  crisisActive: false,
  harmonyHistory: [],
  lastDriftMs: 0,
  lastRttMs: 0,
  lastAudioLeadMs: 0,
  floatingNotes: [],
  lastNoteSpawnByAgent: { violin_1: 0, violin_2: 0, piano: 0, cello: 0 },
};

const el = {
  btnStartStop: document.getElementById("btnStartStop"),
  playBtnText: document.getElementById("playBtnText"),
  playIconSvg: document.getElementById("playIconSvg"),
  volumeSlider: document.getElementById("volumeSlider"),
  toast: document.getElementById("toastBanner"),

  kpiPlayingMeasure: document.getElementById("kpiPlayingMeasure"),
  kpiCycleText: document.getElementById("kpiCycleText"),
  kpiBpm: document.getElementById("kpiBpm"),
  kpiCrisisBadge: document.getElementById("kpiCrisisBadge"),
  kpiChordText: document.getElementById("kpiChordText"),
  beatPips: [0, 1, 2, 3].map((i) => document.getElementById(`beatPip${i}`)),

  syncDot: document.getElementById("syncDot"),
  syncPillText: document.getElementById("syncPillText"),
  engineModePill: document.getElementById("engineModePill"),
  stageStatusPill: document.getElementById("stageStatusPill"),
  maestroBanner: document.getElementById("maestroBanner"),
  maestroDirectiveText: document.getElementById("maestroDirectiveText"),
  maestroMoodPill: document.getElementById("maestroMoodPill"),

  stageCompArcs: document.getElementById("stageCompArcs"),
  stageNotesLayer: document.getElementById("stageNotesLayer"),
  maestroBatonStick: document.getElementById("maestroBatonStick"),
  maestroBatonTip: document.getElementById("maestroBatonTip"),
  pianoKeyGlow: document.getElementById("pianoKeyGlow"),

  instrumentList: document.getElementById("instrumentList"),
  btnHealAll: document.getElementById("btnHealAll"),
  latencySlider: document.getElementById("latencySlider"),
  latencyValueLabel: document.getElementById("latencyValueLabel"),
  latencyStatusNote: document.getElementById("latencyStatusNote"),
  bpmSlider: document.getElementById("bpmSlider"),
  bpmSliderLabel: document.getElementById("bpmSliderLabel"),
  chkAutoChaos12: document.getElementById("chkAutoChaos12"),
  btnCadenza: document.getElementById("btnCadenza"),

  windowInfoPill: document.getElementById("windowInfoPill"),
  tlPlayingMeta: document.getElementById("tlPlayingMeta"),
  tlPlayingTime: document.getElementById("tlPlayingTime"),
  playingProgressFill: document.getElementById("playingProgressFill"),
  tlLookaheadMeta: document.getElementById("tlLookaheadMeta"),
  tlLookaheadLead: document.getElementById("tlLookaheadLead"),
  lookaheadProgressFill: document.getElementById("lookaheadProgressFill"),
  waterfallList: document.getElementById("waterfallList"),

  pqCountPill: document.getElementById("pqCountPill"),
  canvas: document.getElementById("pianoRollCanvas"),

  decisionsMeasurePill: document.getElementById("decisionsMeasurePill"),
  decisionsGrid: document.getElementById("decisionsGrid"),
  normsList: document.getElementById("normsList"),
  harmonyLogList: document.getElementById("harmonyLogList"),
  pqTableBody: document.getElementById("pqTableBody"),
};

let toastTimer = null;
function showToast(msg, isDanger = false) {
  el.toast.textContent = msg;
  el.toast.className = `toast-banner visible${isDanger ? " danger" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.classList.remove("visible");
  }, 4600);
}

/* ==================== INITIAL DOM SETUP ==================== */
function initViews() {
  el.instrumentList.innerHTML = INSTRUMENTS.map((id) => {
    const m = AGENT_META[id];
    return `
      <div class="inst-strip" id="instStrip-${id}">
        <div class="inst-swatch" style="background:${m.color}"></div>
        <div>
          <div class="inst-info-top">
            <span class="inst-name">${m.label}</span>
            <span class="inst-role">${m.role} · ${m.duty} · ${m.channel}</span>
            <span class="pill" id="instStatus-${id}">Idle</span>
          </div>
          <div class="inst-meter-row" title="Velocity published to AcousticSpaceArtifact">
            <div class="vu-track">
              <div class="vu-fill" id="vuFill-${id}" style="background:${m.color};"></div>
            </div>
            <span class="vu-num mono" id="vuVal-${id}">vel 0</span>
          </div>
        </div>
        <div class="inst-actions">
          <button class="btn-icon" data-mute-agent="${id}" title="Mute / Unmute audio">Mute</button>
          <button class="btn-fault" id="btnFault-${id}" data-fault-agent="${id}">${m.faultVerb}</button>
        </div>
      </div>
    `;
  }).join("");

  el.instrumentList.querySelectorAll("[data-mute-agent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const agent = btn.getAttribute("data-mute-agent");
      const muted = audio.toggleMuteAgent(agent);
      btn.classList.toggle("muted", muted);
      btn.textContent = muted ? "Muted" : "Mute";
    });
  });

  el.instrumentList.querySelectorAll("[data-fault-agent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const agent = btn.getAttribute("data-fault-agent");
      toggleAgentFault(agent);
    });
  });

  document.querySelectorAll("[data-stage-agent]").forEach((group) => {
    group.addEventListener("click", () => {
      const agent = group.getAttribute("data-stage-agent");
      toggleAgentFault(agent);
    });
  });

  el.waterfallList.innerHTML = AGENT_ORDER.map((id) => {
    const m = AGENT_META[id];
    return `
      <div class="wf-row">
        <div class="wf-name">
          <span class="wf-dot" style="background:${m.color}"></span>
          <span>${m.label}</span>
        </div>
        <div class="wf-track">
          <div class="wf-deadline" id="wfDeadline-${id}" style="left:92%;"></div>
          <div class="wf-segs" id="wfBar-${id}"></div>
          <span class="wf-ms mono" id="wfTime-${id}">Ready</span>
        </div>
        <div class="wf-state mono" id="wfStatus-${id}" style="color:var(--muted);">IDLE</div>
      </div>
    `;
  }).join("");

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-tab");
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === `tab-${target}`));
    });
  });
}

function toggleAgentFault(agent) {
  const currentlyFaulted = state.faultedAgents.has(agent);
  sendWs({ action: "agent_fault", agent, enabled: !currentlyFaulted });
}

/* ==================== WEBSOCKET CLIENT ==================== */
function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/orchestra`);
  state.ws = ws;

  ws.onopen = () => {
    state.connected = true;
    el.syncDot.className = "sync-dot online";
    el.syncPillText.textContent = "Server connected";
  };

  ws.onclose = () => {
    state.connected = false;
    el.syncDot.className = "sync-dot error";
    el.syncPillText.textContent = "Reconnecting...";
    setTimeout(connectWs, 1500);
  };

  ws.onmessage = (evt) => {
    handleServerMessage(JSON.parse(evt.data));
  };
}

function sendWs(payload) {
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify(payload));
  }
}

function updateEngineBadge(engineMode, jacamoConnected) {
  if (!el.engineModePill) return;
  const isJacamo = engineMode === "jacamo_jvm" || jacamoConnected === true;
  if (isJacamo) {
    el.engineModePill.textContent = "JaCaMo 1.3.1 JVM";
    el.engineModePill.className = "pill green";
    el.engineModePill.title = "Live Jason (.asl) + CArtAgO (.java) + Moise+ (orchestra-os.xml) running on JVM";
  } else {
    el.engineModePill.textContent = "Python MAS";
    el.engineModePill.className = "pill";
    el.engineModePill.title = "Standalone Python MAS mode (start jacamo/run_jacamo.sh for live JVM)";
  }
}

function handleServerMessage(msg) {
  switch (msg.type) {
    case "engine_status":
      updateEngineBadge(msg.engine_mode, msg.jacamo_connected);
      if (msg.jacamo_connected) {
        showToast("Connected to live JaCaMo 1.3.1 JVM (Jason + CArtAgO + Moise+).");
      }
      break;

    case "state_snapshot":
      state.running = msg.running;
      state.bpm = msg.bpm;
      state.baseBpm = msg.base_bpm || msg.bpm;
      state.faultedAgents = new Set(msg.faulted_agents || []);
      state.compensationMap = msg.compensation_map || {};
      updateEngineBadge(msg.engine_mode, msg.jacamo_connected);
      el.bpmSlider.value = Math.round(state.baseBpm);
      el.bpmSliderLabel.textContent = `${Math.round(state.baseBpm)} BPM`;
      el.latencySlider.value = msg.simulated_latency_ms;
      el.latencyValueLabel.textContent = `${msg.simulated_latency_ms} ms`;
      updateLatencyNote(msg.simulated_latency_ms);
      el.chkAutoChaos12.checked = Boolean(msg.auto_chaos_m12);
      updatePlayButton();
      syncFaultVisuals();
      break;

    case "session_started":
      state.running = true;
      state.bundles.clear();
      state.harmonyHistory = [];
      state.faultedAgents.clear();
      state.compensationMap = {};
      state.crisisActive = false;
      state.playingMeasure = 1;
      state.bufferedMeasure = 1;
      updateEngineBadge(msg.engine_mode, msg.engine_mode === "jacamo_jvm");
      audio.startSession(msg.pre_roll_ms || 400);
      updatePlayButton();
      syncFaultVisuals();
      el.stageStatusPill.textContent = "Live Performance";
      el.stageStatusPill.className = "pill green";
      showToast(
        `Orchestra started on ${msg.engine_mode === "jacamo_jvm" ? "JaCaMo 1.3.1 JVM" : "Python MAS"} — Measure 1 pre-buffered (${msg.pre_roll_ms} ms lead).`
      );
      break;

    case "session_stopped":
      state.running = false;
      audio.stopSession();
      updatePlayButton();
      el.stageStatusPill.textContent = "Stopped";
      el.stageStatusPill.className = "pill";
      el.syncPillText.textContent = "Server connected";
      el.beatPips.forEach((p) => p.classList.remove("active"));
      break;

    case "lookahead_started": {
      state.currentLookaheadWindowMs = msg.window_ms;
      state.currentLookaheadDeadlineMs = msg.deadline_ms;
      el.windowInfoPill.textContent = `Window: ${Math.round(msg.window_ms)} ms · Deadline: ${Math.round(msg.deadline_ms)} ms`;
      el.tlLookaheadMeta.textContent = `Computing Measure ${msg.measure}`;
      el.lookaheadProgressFill.style.width = "16%";
      const deadlinePct = Math.min(96, Math.max(40, (msg.deadline_ms / msg.window_ms) * 100));
      AGENT_ORDER.forEach((id) => {
        const line = document.getElementById(`wfDeadline-${id}`);
        if (line) line.style.left = `${deadlinePct}%`;
        const st = document.getElementById(`wfStatus-${id}`);
        if (st) {
          st.textContent = "WAIT";
          st.style.color = "var(--muted)";
        }
      });
      break;
    }

    case "agent_stage":
      updateAgentLiveStage(msg);
      break;

    case "measure_bundle":
      handleMeasureBundle(msg);
      break;

    case "measure_playing": {
      state.playingMeasure = msg.measure;
      const drift = audio.getElapsedMs() - msg.server_elapsed_ms;
      state.lastDriftMs = drift;
      el.pqCountPill.textContent = `PriorityQueue: ${msg.priority_queue_size} events`;
      updateSyncPill();
      const b = state.bundles.get(msg.measure);
      if (b) renderPlayingMeta(b);
      break;
    }

    case "clock_pong": {
      const rtt = performance.now() - msg.client_ts;
      state.lastRttMs = rtt;
      updateEngineBadge(msg.engine_mode, msg.jacamo_connected);
      if (state.running && msg.server_elapsed_ms > 0) {
        const estServer = msg.server_elapsed_ms + rtt / 2.0;
        state.lastDriftMs = audio.getElapsedMs() - estServer;
        updateSyncPill();
      }
      break;
    }

    case "control_ack":
      if (Array.isArray(msg.faulted_agents)) {
        state.faultedAgents = new Set(msg.faulted_agents);
        syncFaultVisuals();
      }
      if (typeof msg.manual_cadenza === "boolean") {
        el.btnCadenza.classList.toggle("active", msg.manual_cadenza);
      }
      if (msg.message) {
        const isDanger = msg.action === "agent_fault" && msg.enabled === true;
        showToast(msg.message, isDanger);
      }
      break;

    case "system_event":
      showToast(`${msg.title}: ${msg.detail}`, msg.level === "danger");
      break;
  }
}

function updateSyncPill() {
  if (!state.running) return;
  const leadSec = Math.max(0, state.lastAudioLeadMs / 1000).toFixed(2);
  const driftStr = `${state.lastDriftMs >= 0 ? "+" : ""}${state.lastDriftMs.toFixed(1)} ms`;
  el.syncPillText.textContent = `Buffer +${leadSec}s · Drift ${driftStr}`;
  el.syncDot.className =
    Math.abs(state.lastDriftMs) < 35 && state.lastAudioLeadMs > 250
      ? "sync-dot online"
      : "sync-dot warn";
}

function updateAgentLiveStage(msg) {
  const stEl = document.getElementById(`wfStatus-${msg.agent}`);
  const timeEl = document.getElementById(`wfTime-${msg.agent}`);
  const barEl = document.getElementById(`wfBar-${msg.agent}`);
  if (!stEl || !barEl) return;

  const labels = {
    PERCEIVING: ["PERCEIVE", "#2c5282"],
    LLM_THINKING: ["LLM", "#6b4682"],
    HARMONY_CHECK: ["HARMONY", "#276749"],
    BUFFERED: ["BUFFERED", "#276749"],
    COMPENSATING: ["COVERING", "#2c5282"],
    FALLBACK_DEADLINE: ["FALLBACK", "#b45309"],
    FAULT_SILENT: ["FAULTED", "#8b2635"],
  };
  const [text, color] = labels[msg.stage] || [msg.stage, "var(--muted)"];
  stEl.textContent = text;
  stEl.style.color = color;

  if (msg.stage === "PERCEIVING") {
    barEl.innerHTML = `<div class="wf-s-perceive" style="width:6%;"></div>`;
    timeEl.textContent = "Perceiving artifacts...";
  } else if (msg.stage === "LLM_THINKING") {
    barEl.innerHTML = `<div class="wf-s-perceive" style="width:5%;"></div><div class="wf-s-llm" style="width:30%;"></div>`;
    timeEl.textContent = "LLMInterpreter...";
    el.lookaheadProgressFill.style.width = "52%";
  } else if (msg.stage === "HARMONY_CHECK") {
    barEl.innerHTML = `<div class="wf-s-perceive" style="width:5%;"></div><div class="wf-s-llm" style="width:38%;"></div><div class="wf-s-harmony" style="width:6%;"></div>`;
    timeEl.textContent = "HarmonyGuardian...";
    el.lookaheadProgressFill.style.width = "80%";
  }
}

function handleMeasureBundle(bundle) {
  state.bundles.set(bundle.measure, bundle);
  state.bufferedMeasure = bundle.measure;
  state.crisisActive = bundle.crisis_active;
  state.faultedAgents = new Set(bundle.faulted_agents || []);
  state.compensationMap = bundle.compensation_map || {};

  for (const k of state.bundles.keys()) {
    if (k < bundle.measure - 5) state.bundles.delete(k);
  }

  const { leadMs } = audio.scheduleMeasureBundle(bundle);
  state.lastAudioLeadMs = leadMs;
  updateSyncPill();

  const effectiveLead = Math.max(0, Math.round(leadMs || bundle.lookahead_lead_ms));
  el.lookaheadProgressFill.style.width = "100%";
  el.tlLookaheadMeta.textContent = `Measure ${bundle.measure} queued (${bundle.events.length} MIDI notes)`;
  el.tlLookaheadLead.textContent = `+${effectiveLead} ms`;
  el.tlLookaheadLead.style.color = effectiveLead > 450 ? "var(--forest)" : "var(--amber)";
  el.pqCountPill.textContent = `PriorityQueue: ${bundle.priority_queue_size} events`;

  const scaleMs = Math.max(state.currentLookaheadWindowMs, bundle.measure_duration_ms);
  for (const tim of bundle.agent_timings) {
    const barEl = document.getElementById(`wfBar-${tim.agent}`);
    const timeEl = document.getElementById(`wfTime-${tim.agent}`);
    const stEl = document.getElementById(`wfStatus-${tim.agent}`);
    const lineEl = document.getElementById(`wfDeadline-${tim.agent}`);
    if (!barEl || !timeEl || !stEl) continue;

    if (lineEl) lineEl.style.left = `${Math.min(97, (tim.deadline_ms / scaleMs) * 100)}%`;

    if (tim.status === "FAULT_SILENT") {
      barEl.innerHTML = `<div class="wf-s-fault"></div>`;
      timeEl.textContent = "Silent (Fault)";
      stEl.textContent = "FAULTED";
      stEl.style.color = "var(--burgundy)";
      continue;
    }

    const pPct = Math.max(1.6, (tim.perceive_ms / scaleMs) * 100);
    const lPct = Math.max(2.2, (tim.llm_ms / scaleMs) * 100);
    const hPct = Math.max(1.2, (tim.harmony_ms / scaleMs) * 100);
    const llmCls = tim.status === "FALLBACK_DEADLINE" ? "wf-s-fallback" : "wf-s-llm";

    barEl.innerHTML = `
      <div class="wf-s-perceive" style="width:${pPct.toFixed(1)}%"></div>
      <div class="${llmCls}" style="width:${Math.min(93 - pPct, lPct).toFixed(1)}%"></div>
      <div class="wf-s-harmony" style="width:${hPct.toFixed(1)}%"></div>
    `;
    timeEl.textContent = `${Math.round(tim.total_ms)} ms (+${Math.max(0, Math.round(tim.headroom_ms))} ms lead)`;

    if (tim.status === "FALLBACK_DEADLINE") {
      stEl.textContent = "FALLBACK";
      stEl.style.color = "var(--amber)";
    } else if (tim.status === "COMPENSATING") {
      stEl.textContent = "COVERING";
      stEl.style.color = "var(--slate)";
    } else {
      stEl.textContent = "BUFFERED";
      stEl.style.color = "var(--forest)";
    }
  }

  renderDecisions(bundle);
  renderNorms(bundle);
  renderHarmonyLogs(bundle);
  renderPqTable(bundle);
  syncFaultVisuals();

  if (bundle.measure === 1) {
    renderPlayingMeta(bundle);
  }
}

function renderPlayingMeta(bundle) {
  el.kpiPlayingMeasure.textContent = `M${bundle.measure}`;
  el.kpiCycleText.textContent = `(${bundle.cycle_measure}/16)`;
  el.kpiBpm.textContent = `${bundle.bpm.toFixed(1)} BPM`;
  el.kpiCrisisBadge.style.display = bundle.crisis_active ? "inline-flex" : "none";
  el.kpiChordText.textContent = bundle.harmonic_context;
  el.tlPlayingMeta.textContent = `Measure ${bundle.measure} · ${bundle.harmonic_context}`;

  el.maestroDirectiveText.textContent = bundle.conductor_directive;
  el.maestroMoodPill.textContent = bundle.conductor_mood;
  el.maestroMoodPill.className = `pill ${bundle.crisis_active ? "red" : "brass"}`;
  el.maestroBanner.classList.toggle("crisis", bundle.crisis_active);

  if (bundle.crisis_active) {
    el.stageStatusPill.textContent = "Moise+ Crisis Recovery";
    el.stageStatusPill.className = "pill red";
  } else if (state.running) {
    el.stageStatusPill.textContent = "Live Performance";
    el.stageStatusPill.className = "pill green";
  }

  const compHelpers = new Set(Object.values(bundle.compensation_map || {}));
  for (const id of INSTRUMENTS) {
    const vel = bundle.acoustic_summary[id] ?? 0;
    const isFaulted = (bundle.faulted_agents || []).includes(id);
    const isComp = compHelpers.has(id);

    const fill = document.getElementById(`vuFill-${id}`);
    const val = document.getElementById(`vuVal-${id}`);
    const strip = document.getElementById(`instStrip-${id}`);
    const statusPill = document.getElementById(`instStatus-${id}`);

    if (fill) fill.style.width = `${Math.min(100, (vel / 120) * 100)}%`;
    if (val) val.textContent = isFaulted ? "vel 0" : `vel ${vel}`;
    if (strip) {
      strip.classList.toggle("faulted", isFaulted);
      strip.classList.toggle("compensating", !isFaulted && isComp);
    }
    if (statusPill) {
      if (isFaulted) {
        statusPill.textContent = "Faulted (vel=0)";
        statusPill.className = "pill red";
      } else if (isComp) {
        const targets = Object.entries(bundle.compensation_map)
          .filter(([, h]) => h === id)
          .map(([m]) => AGENT_META[m]?.label || m);
        statusPill.textContent = `Covering ${targets.join(", ")}`;
        statusPill.className = "pill slate";
      } else {
        statusPill.textContent = "Playing";
        statusPill.className = "pill green";
      }
    }
  }
}

/* ==================== STAGE FAULTS & COMPENSATION ARCS ==================== */
function syncFaultVisuals() {
  const compMap = state.compensationMap || {};
  const helpers = new Set(Object.values(compMap));
  el.btnHealAll.style.display = state.faultedAgents.size > 0 ? "inline-flex" : "none";

  for (const id of INSTRUMENTS) {
    const meta = AGENT_META[id];
    const isFaulted = state.faultedAgents.has(id);
    const isComp = !isFaulted && helpers.has(id);

    const btn = document.getElementById(`btnFault-${id}`);
    if (btn) {
      btn.classList.toggle("is-faulted", isFaulted);
      btn.textContent = isFaulted ? "Repair" : meta.faultVerb;
    }

    const stageGroup = document.getElementById(`stage-${id}`);
    const faultMark = document.getElementById(`fault-${id}`);
    const badge = document.getElementById(`stageBadge-${id}`);
    const glow = document.getElementById(`glow-${id}`);

    if (stageGroup) stageGroup.classList.toggle("is-faulted", isFaulted);
    if (faultMark) faultMark.style.display = isFaulted ? "block" : "none";
    if (glow) glow.setAttribute("fill", isComp ? "url(#compSpot)" : "url(#warmSpot)");

    if (badge) {
      if (isFaulted) {
        badge.textContent = "Faulted · velocity=0";
        badge.setAttribute("fill", "#8b2635");
      } else if (isComp) {
        const targets = Object.entries(compMap)
          .filter(([, h]) => h === id)
          .map(([m]) => AGENT_META[m]?.label || m);
        badge.textContent = `Covering ${targets.join(" + ")}`;
        badge.setAttribute("fill", "#2c5282");
      } else {
        badge.textContent = `${meta.role} · ${meta.duty}`;
        badge.setAttribute("fill", meta.color);
      }
    }
  }

  drawCompensationArcs(compMap);
}

function drawCompensationArcs(compMap) {
  el.stageCompArcs.innerHTML = "";
  const entries = Object.entries(compMap);
  if (!entries.length) return;

  for (const [missing, helper] of entries) {
    const from = STAGE_POS[helper];
    const to = STAGE_POS[missing];
    if (!from || !to) continue;

    const midX = (from.x + to.x) / 2;
    const midY = (from.y + to.y) / 2 - 42;

    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", `M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "#8b2635");
    path.setAttribute("stroke-width", "2.2");
    path.setAttribute("stroke-dasharray", "6 5");
    path.setAttribute("opacity", "0.85");
    path.setAttribute("marker-end", "url(#compArrow)");
    el.stageCompArcs.appendChild(path);

    const labelText = `${AGENT_META[helper].label} → ${AGENT_META[missing].label}`;
    const bg = document.createElementNS(SVG_NS, "rect");
    const boxW = labelText.length * 6.2 + 16;
    bg.setAttribute("x", String(midX - boxW / 2));
    bg.setAttribute("y", String(midY - 12));
    bg.setAttribute("width", String(boxW));
    bg.setAttribute("height", "20");
    bg.setAttribute("rx", "10");
    bg.setAttribute("fill", "#ffffff");
    bg.setAttribute("stroke", "#d9b4ba");
    el.stageCompArcs.appendChild(bg);

    const txt = document.createElementNS(SVG_NS, "text");
    txt.setAttribute("x", String(midX));
    txt.setAttribute("y", String(midY + 2));
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("font-size", "9.8");
    txt.setAttribute("font-weight", "700");
    txt.setAttribute("fill", "#8b2635");
    txt.textContent = labelText;
    el.stageCompArcs.appendChild(txt);
  }
}

/* ==================== TABBED INSPECTOR PANELS ==================== */
function renderDecisions(bundle) {
  el.decisionsMeasurePill.textContent = `Measure ${bundle.measure}`;
  el.decisionsGrid.innerHTML = bundle.decisions
    .map((d) => {
      const m = AGENT_META[d.agent] || { label: d.agent, color: "#1e1c19" };
      const orn = d.decision.ornamentation !== "none" ? `<span class="pill brass">${d.decision.ornamentation}</span>` : "";
      return `
        <div class="dec-card">
          <div class="dec-head">
            <strong style="color:${m.color}">${m.label} <span style="font-weight:400; color:var(--muted);">(${d.role})</span></strong>
            ${orn}
          </div>
          <div class="dec-params mono">
            vel ${d.decision.velocity_adjustment} · ${d.decision.articulation} · oct ${d.decision.octave_shift}
          </div>
          <div class="dec-reason">${d.decision.reasoning}</div>
        </div>
      `;
    })
    .join("");
}

function renderNorms(bundle) {
  el.normsList.innerHTML = bundle.norms_active
    .map((n) => {
      const cls =
        n.norm_id === "n_crisis_recover"
          ? "norm-row crisis"
          : n.norm_type === "permission"
          ? "norm-row permission"
          : "norm-row";
      const rem = n.remaining_measures ? ` <span class="pill brass">${n.remaining_measures} bar(s)</span>` : "";
      return `
        <div class="${cls}">
          <div style="font-weight:700; margin-bottom:2px;">
            ${n.norm_type.toUpperCase()} · ${n.norm_id} (${n.role}) ${rem}
          </div>
          <div style="color:var(--ink-soft);">${n.description}</div>
        </div>
      `;
    })
    .join("");
}

function renderHarmonyLogs(bundle) {
  if (bundle.harmony_logs && bundle.harmony_logs.length > 0) {
    state.harmonyHistory = [...bundle.harmony_logs, ...state.harmonyHistory].slice(0, 12);
  }
  if (!state.harmonyHistory.length) return;
  el.harmonyLogList.innerHTML = state.harmonyHistory
    .map(
      (h) => `
      <div class="harmony-row">
        <strong>Measure ${h.measure} · ${AGENT_META[h.agent]?.label || h.agent}</strong>:
        <span class="mono">${h.original_note} → ${h.corrected_note}</span>
        <div style="color:var(--ink-soft); font-size:0.75rem; margin-top:2px;">${h.reason}</div>
      </div>
    `
    )
    .join("");
}

function renderPqTable(bundle) {
  const rows = bundle.events.slice(0, 14);
  if (!rows.length) {
    el.pqTableBody.innerHTML = `<tr><td colspan="6" class="empty-note">No MIDI events scheduled for this measure.</td></tr>`;
    return;
  }
  el.pqTableBody.innerHTML = rows
    .map((ev) => {
      const meta = AGENT_META[ev.agent] || { label: ev.agent, color: "var(--ink)" };
      let tag = `<span class="pill">base_score</span>`;
      if (ev.compensated) {
        const who = AGENT_META[ev.compensated_for]?.label || "peer";
        tag = `<span class="pill slate">Compensating ${who}</span>`;
      } else if (ev.harmony_corrected) {
        tag = `<span class="pill green">HarmonyGuardian Fix</span>`;
      } else if (ev.is_ornament) {
        tag = `<span class="pill brass">Cadenza Ornament</span>`;
      }
      return `
        <tr>
          <td>${(ev.timestamp_ms / 1000).toFixed(3)} s</td>
          <td>Ch ${ev.channel}</td>
          <td style="color:${meta.color}; font-weight:700;">${meta.label}</td>
          <td>${ev.note_name}</td>
          <td>${ev.velocity}</td>
          <td>${tag}</td>
        </tr>
      `;
    })
    .join("");
}

/* ==================== 60FPS CONCERT STAGE & PIANO ROLL ==================== */
function spawnFloatingNote(agent) {
  const pos = STAGE_POS[agent];
  if (!pos) return;
  const glyph = Math.random() > 0.45 ? "♪" : "♫";
  const node = document.createElementNS(SVG_NS, "text");
  node.textContent = glyph;
  node.setAttribute("font-size", String(13 + Math.round(Math.random() * 5)));
  node.setAttribute("font-weight", "700");
  node.setAttribute("fill", AGENT_META[agent]?.color || "#8b2635");
  el.stageNotesLayer.appendChild(node);

  state.floatingNotes.push({
    el: node,
    x: pos.x + (Math.random() - 0.5) * 34,
    y: pos.y - 26,
    vx: (Math.random() - 0.5) * 0.35,
    vy: -0.68 - Math.random() * 0.35,
    life: 1.0,
  });
}

function updateFloatingNotes() {
  for (let i = state.floatingNotes.length - 1; i >= 0; i--) {
    const n = state.floatingNotes[i];
    n.x += n.vx;
    n.y += n.vy;
    n.life -= 0.017;
    if (n.life <= 0) {
      n.el.remove();
      state.floatingNotes.splice(i, 1);
    } else {
      n.el.setAttribute("x", n.x.toFixed(1));
      n.el.setAttribute("y", n.y.toFixed(1));
      n.el.setAttribute("opacity", (n.life * 0.85).toFixed(2));
    }
  }
}

function animateConcertStage(elapsedMs, playingBundle) {
  updateFloatingNotes();

  if (!state.running || !audio.isPlaying || !playingBundle) {
    el.maestroBatonStick.setAttribute("x2", "26");
    el.maestroBatonStick.setAttribute("y2", "-24");
    el.maestroBatonTip.setAttribute("cx", "26");
    el.maestroBatonTip.setAttribute("cy", "-24");
    return;
  }

  // MaestroAgent 4/4 conducting baton pattern
  const localMs = Math.max(0, elapsedMs - playingBundle.measure_start_offset_ms);
  const beatFloat = ((localMs / playingBundle.measure_duration_ms) * 4) % 4;
  const pts = [
    [0, -40],
    [0, 14],
    [-30, -8],
    [32, -10],
    [0, -40],
  ];
  const idx = Math.floor(beatFloat);
  const frac = beatFloat - idx;
  const ease = 0.5 - 0.5 * Math.cos(frac * Math.PI);
  const bx = pts[idx][0] + (pts[idx + 1][0] - pts[idx][0]) * ease;
  const by = pts[idx][1] + (pts[idx + 1][1] - pts[idx][1]) * ease;

  el.maestroBatonStick.setAttribute("x2", bx.toFixed(1));
  el.maestroBatonStick.setAttribute("y2", by.toFixed(1));
  el.maestroBatonTip.setAttribute("cx", bx.toFixed(1));
  el.maestroBatonTip.setAttribute("cy", by.toFixed(1));

  // Detect live sounding agents at exact AudioContext time
  const activeVel = { violin_1: 0, violin_2: 0, piano: 0, cello: 0 };
  for (const ev of playingBundle.events) {
    if (elapsedMs >= ev.timestamp_ms && elapsedMs <= ev.end_timestamp_ms && !audio.mutedAgents.has(ev.agent)) {
      activeVel[ev.agent] = Math.max(activeVel[ev.agent], ev.velocity);
    }
  }

  const nowPerf = performance.now();
  const bowWave = Math.sin((elapsedMs / 1000) * Math.PI * (playingBundle.bpm / 60));

  for (const id of INSTRUMENTS) {
    const vel = activeVel[id];
    const isFaulted = state.faultedAgents.has(id);
    const glow = document.getElementById(`glow-${id}`);
    if (glow) {
      const targetOpacity = isFaulted ? 0.04 : vel > 0 ? 0.34 + (vel / 127) * 0.56 : 0.16;
      glow.setAttribute("opacity", targetOpacity.toFixed(2));
    }

    if (id === "violin_1" || id === "violin_2" || id === "cello") {
      const bow = document.getElementById(`bow-${id}`);
      if (bow) {
        const amp = !isFaulted && vel > 0 ? (id === "cello" ? 13 : 10) : 0;
        const dx = bowWave * amp * (id === "violin_2" ? -1 : 1);
        bow.setAttribute("transform", `translate(${dx.toFixed(1)}, 0)`);
      }
    }

    if (id === "piano" && el.pianoKeyGlow) {
      el.pianoKeyGlow.setAttribute("opacity", !isFaulted && vel > 0 ? "0.75" : "0");
    }

    if (!isFaulted && vel > 0 && nowPerf - state.lastNoteSpawnByAgent[id] > 820 + Math.random() * 500) {
      state.lastNoteSpawnByAgent[id] = nowPerf;
      spawnFloatingNote(id);
    }
  }
}

function renderFrame() {
  requestAnimationFrame(renderFrame);
  const elapsedMs = state.running && audio.isPlaying ? audio.getElapsedMs() : 0;
  const playingBundle = state.bundles.get(state.playingMeasure);

  animateConcertStage(elapsedMs, playingBundle);
  drawPianoRoll(elapsedMs);

  if (!state.running || !audio.isPlaying || !playingBundle) return;

  const localMs = elapsedMs - playingBundle.measure_start_offset_ms;
  const pct = Math.max(0, Math.min(100, (localMs / playingBundle.measure_duration_ms) * 100));
  el.playingProgressFill.style.width = `${pct.toFixed(1)}%`;
  el.tlPlayingTime.textContent = `${Math.max(0, Math.round(localMs))} / ${Math.round(playingBundle.measure_duration_ms)} ms`;

  const beatIdx = Math.floor(Math.max(0, (localMs / playingBundle.measure_duration_ms) * 4)) % 4;
  el.beatPips.forEach((pip, i) => pip.classList.toggle("active", i === beatIdx));
}

function drawPianoRoll(elapsedMs) {
  const canvas = el.canvas;
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  if (rect.width === 0) return;

  if (canvas.width !== Math.floor(rect.width * dpr) || canvas.height !== Math.floor(rect.height * dpr)) {
    canvas.width = Math.floor(rect.width * dpr);
    canvas.height = Math.floor(rect.height * dpr);
  }

  const ctx = canvas.getContext("2d");
  ctx.save();
  ctx.scale(dpr, dpr);

  const W = rect.width;
  const H = rect.height;

  ctx.fillStyle = "#fbf8f1";
  ctx.fillRect(0, 0, W, H);

  const playheadX = W * 0.36;
  const pxPerMs = W / 9200.0;
  const minMidi = 36;
  const maxMidi = 89;
  const midiToY = (midi) => H - 22 - ((midi - minMidi) / (maxMidi - minMidi)) * (H - 44);

  ctx.strokeStyle = "rgba(110, 102, 88, 0.14)";
  ctx.lineWidth = 1;
  for (let m = 42; m <= 86; m += 5) {
    const y = midiToY(m);
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(W, y);
    ctx.stroke();
  }

  for (const bundle of state.bundles.values()) {
    const xStart = playheadX + (bundle.measure_start_offset_ms - elapsedMs) * pxPerMs;
    const xEnd = xStart + bundle.measure_duration_ms * pxPerMs;
    if (xEnd < 0 || xStart > W) continue;

    if (bundle.measure > state.playingMeasure) {
      ctx.fillStyle = "rgba(44, 82, 130, 0.06)";
      ctx.fillRect(Math.max(playheadX, xStart), 0, xEnd - Math.max(playheadX, xStart), H);
    }

    ctx.strokeStyle = "rgba(110, 102, 88, 0.3)";
    ctx.beginPath();
    ctx.moveTo(xStart, 0);
    ctx.lineTo(xStart, H);
    ctx.stroke();

    ctx.fillStyle = bundle.measure > state.playingMeasure ? "#2c5282" : "#7a746a";
    ctx.font = "600 11px ui-monospace, Menlo, monospace";
    const tag = bundle.measure > state.playingMeasure ? `Measure ${bundle.measure} (Buffered)` : `Measure ${bundle.measure}`;
    ctx.fillText(tag, xStart + 6, 15);
  }

  for (const bundle of state.bundles.values()) {
    const isFuture = bundle.measure > state.playingMeasure;
    for (const ev of bundle.events) {
      const x = playheadX + (ev.timestamp_ms - elapsedMs) * pxPerMs;
      const w = Math.max(7, ev.duration_ms * pxPerMs - 2);
      if (x + w < 0 || x > W) continue;

      const y = midiToY(ev.midi) - 4.5;
      const isNow = elapsedMs >= ev.timestamp_ms && elapsedMs <= ev.end_timestamp_ms;
      const fillCol = ev.harmony_corrected ? "#276749" : AGENT_META[ev.agent]?.color || "#1e1c19";

      ctx.globalAlpha = isFuture ? 0.52 : isNow ? 1.0 : 0.85;
      ctx.fillStyle = fillCol;
      ctx.beginPath();
      ctx.roundRect(x, y, w, 9, 4);
      ctx.fill();

      if (isNow) {
        ctx.strokeStyle = "#1e1c19";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      } else if (ev.compensated) {
        ctx.strokeStyle = "#8b2635";
        ctx.lineWidth = 1.4;
        ctx.stroke();
      } else if (isFuture) {
        ctx.setLineDash([3, 2]);
        ctx.strokeStyle = "rgba(30, 28, 25, 0.35)";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }
  }
  ctx.globalAlpha = 1.0;

  ctx.strokeStyle = "#8b2635";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(playheadX, 0);
  ctx.lineTo(playheadX, H);
  ctx.stroke();

  ctx.fillStyle = "#8b2635";
  ctx.font = "700 10.5px -apple-system, sans-serif";
  ctx.fillText("LIVE AUDIO (N)", playheadX - 38, H - 6);
  ctx.fillStyle = "#2c5282";
  ctx.fillText("LOOK-AHEAD BUFFER (N+1) →", playheadX + 12, H - 6);

  ctx.restore();
}

/* ==================== USER CONTROLS ==================== */
function updatePlayButton() {
  if (state.running) {
    el.btnStartStop.classList.add("playing");
    el.playBtnText.textContent = "Stop";
    el.playIconSvg.innerHTML = `<rect x="3" y="3" width="10" height="10" rx="1.5" />`;
  } else {
    el.btnStartStop.classList.remove("playing");
    el.playBtnText.textContent = "Start";
    el.playIconSvg.innerHTML = `<path d="M3.5 2.5l10 5.5-10 5.5V2.5z" />`;
  }
}

function updateLatencyNote(val) {
  const windowMs = (60 / state.bpm) * 4 * 1000;
  if (val > windowMs - 300) {
    el.latencyStatusNote.textContent =
      "Exceeds deadline margin: DeadlineGuard will fall back to safe base score to prevent audio glitches.";
    el.latencyStatusNote.style.color = "var(--amber)";
  } else if (val >= 1200) {
    el.latencyStatusNote.textContent =
      "High LLM latency — LookAheadSyncScheduler absorbs this delay before Measure N+1 begins.";
    el.latencyStatusNote.style.color = "var(--slate)";
  } else {
    el.latencyStatusNote.textContent =
      "Well inside look-ahead window — all BDI agents buffer Measure N+1 with ample headroom.";
    el.latencyStatusNote.style.color = "var(--muted)";
  }
}

el.btnStartStop.addEventListener("click", async () => {
  await audio.ensureContext();
  if (state.running) {
    sendWs({ action: "stop" });
  } else {
    sendWs({ action: "start", bpm: Number(el.bpmSlider.value) });
  }
});

el.volumeSlider.addEventListener("input", () => {
  audio.setMasterVolume(Number(el.volumeSlider.value) / 100.0);
});

el.btnHealAll.addEventListener("click", () => {
  sendWs({ action: "heal_all" });
});

el.latencySlider.addEventListener("input", () => {
  const val = Number(el.latencySlider.value);
  el.latencyValueLabel.textContent = `${val} ms`;
  updateLatencyNote(val);
});

el.latencySlider.addEventListener("change", () => {
  sendWs({ action: "set_latency", latency_ms: Number(el.latencySlider.value) });
});

el.bpmSlider.addEventListener("input", () => {
  const val = Number(el.bpmSlider.value);
  state.bpm = val;
  el.bpmSliderLabel.textContent = `${val} BPM`;
  updateLatencyNote(Number(el.latencySlider.value));
});

el.bpmSlider.addEventListener("change", () => {
  sendWs({ action: "set_bpm", bpm: Number(el.bpmSlider.value) });
});

el.chkAutoChaos12.addEventListener("change", () => {
  sendWs({ action: "auto_chaos_m12", enabled: el.chkAutoChaos12.checked });
});

document.querySelectorAll("[data-directive]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const dir = btn.getAttribute("data-directive");
    if (dir !== "cadenza_toggle") {
      document.querySelectorAll("[data-directive]").forEach((b) => {
        if (b.getAttribute("data-directive") !== "cadenza_toggle") {
          b.classList.toggle("active", b === btn);
        }
      });
    }
    sendWs({ action: "directive", directive: dir });
  });
});

setInterval(() => {
  if (state.connected) {
    sendWs({ action: "clock_ping", client_ts: performance.now() });
  }
}, 2000);

initViews();
connectWs();
requestAnimationFrame(renderFrame);
