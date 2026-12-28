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
    role: "CanonLeader",
    group: "StringsGroup",
    duty: "Canon Voice",
    color: "#0f766e",
    channel: "Ch 3",
    faultVerb: "Bow Fault",
  },
  piano: {
    label: "PianoAgent",
    role: "SectionLeader",
    group: "HarmonyKeysGroup",
    duty: "Harmony & Backup",
    color: "#334155",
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

// Luminous colors tailored for dark obsidian-and-brass stage plaques & floor ripples
const STAGE_BADGE_COLORS = {
  violin_1: "#f6c46a",
  violin_2: "#5eead4",
  piano: "#cbd5e1",
  cello: "#d8b4fe",
  maestro: "#f0cc84",
  faulted: "#ff7b8a",
  compensating: "#7cc4ff",
  halted: "#f3c778",
};

const SVG_NS = "http://www.w3.org/2000/svg";
const audio = new OrchestraAudioEngine();

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getOrCreateTabSessionId() {
  try {
    let sid = sessionStorage.getItem("orchestra_session_id");
    if (!sid) {
      sid = `tab-${Math.random().toString(36).slice(2, 10)}`;
      sessionStorage.setItem("orchestra_session_id", sid);
    }
    return sid;
  } catch (_) {
    return `tab-${Math.random().toString(36).slice(2, 10)}`;
  }
}

const state = {
  ws: null,
  connected: false,
  running: false,
  paused: false,
  quorumHold: false,
  maestroFaulted: false,
  maestroHaltedAgents: new Set(),
  showThoughts: true,
  sessionId: getOrCreateTabSessionId(),
  clientRole: "controller",
  pendingSync: null,
  playingMeasure: 0,
  bufferedMeasure: 0,
  bpm: 72,
  baseBpm: 72,
  bundles: new Map(),
  currentLookaheadWindowMs: 3333,
  currentLookaheadDeadlineMs: 3093,
  // Separate queued user intent from LIVE playing stage state so stage visuals match audio 100%!
  queuedFaultedAgents: new Set(),
  faultedAgents: new Set(),       // LIVE playing measure's faulted agents
  compensationMap: {},            // LIVE playing measure's compensation map
  pendingDirective: null,         // Prevents already-buffered N+1 measure from flickering newly clicked button
  pendingDirectiveSetMeasure: 0,
  queuedCadenza: null,            // Tracks queued manual Cadenza toggle until live playing measure reflects it
  liveCadenza: false,
  crisisActive: false,
  harmonyHistory: [],
  lastDriftMs: 0,
  smoothedDriftMs: 0,
  pendingDriftCorrectionMs: 0,
  lastRttMs: 0,
  lastAudioLeadMs: 0,
  floatingNotes: [],
  lastNoteSpawnByAgent: { violin_1: 0, violin_2: 0, piano: 0, cello: 0 },
  bowPhase: 0,
  lastFramePerf: 0,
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
  clientRolePill: document.getElementById("clientRolePill"),
  syncActionBanner: document.getElementById("syncActionBanner"),
  syncActionText: document.getElementById("syncActionText"),
  btnSyncAction: document.getElementById("btnSyncAction"),
  stageStatusPill: document.getElementById("stageStatusPill"),
  maestroBanner: document.getElementById("maestroBanner"),
  maestroDirectiveText: document.getElementById("maestroDirectiveText"),
  maestroMoodPill: document.getElementById("maestroMoodPill"),

  stageCompArcs: document.getElementById("stageCompArcs"),
  stageRipplesLayer: document.getElementById("stageRipplesLayer"),
  stageNotesLayer: document.getElementById("stageNotesLayer"),
  stageThoughtsLayer: document.getElementById("stageThoughtsLayer"),
  chkShowThoughts: document.getElementById("chkShowThoughts"),
  maestroBatonStick: document.getElementById("maestroBatonStick"),
  maestroBatonTip: document.getElementById("maestroBatonTip"),
  pianoKeyGlow: document.getElementById("pianoKeyGlow"),

  instrumentList: document.getElementById("instrumentList"),
  btnHealAll: document.getElementById("btnHealAll"),
  chkUseOllama: document.getElementById("chkUseOllama"),
  ollamaModelSelect: document.getElementById("ollamaModelSelect"),
  ollamaStatusPill: document.getElementById("ollamaStatusPill"),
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

function updatePerformingBodyClass() {
  document.body.classList.toggle("is-performing", Boolean(state.running && !state.paused));
}

const ICON_SPEAKER_ON = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path></svg>`;
const ICON_SPEAKER_MUTED = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><line x1="23" y1="9" x2="17" y2="15"></line><line x1="17" y1="9" x2="23" y2="15"></line></svg>`;

/* ==================== INITIAL DOM SETUP ==================== */
function initViews() {
  const maestroStripHtml = `
      <div class="inst-strip maestro-strip" id="instStrip-maestro">
        <div class="inst-swatch" style="background:var(--burgundy)"></div>
        <div>
          <div class="inst-info-top">
            <span class="inst-name">MaestroAgent</span>
            <span class="inst-role">Conductor · OrchestraGroup · Moise+ Lead</span>
            <span class="status-dot-chip" id="instStatus-maestro">Idle</span>
          </div>
          <div style="font-size:0.73rem; color:var(--muted); margin-top:3px;" id="maestroSubNote">
            Conducts tempo, norms &amp; crisis delegation (click to simulate illness)
          </div>
        </div>
        <div class="inst-actions">
          <button class="btn-fault" id="btnFault-maestro" data-fault-agent="maestro">Maestro Unwell</button>
        </div>
      </div>
  `;

  el.instrumentList.innerHTML =
    maestroStripHtml +
    INSTRUMENTS.map((id) => {
      const m = AGENT_META[id];
      return `
        <div class="inst-strip" id="instStrip-${id}">
          <div class="inst-swatch" style="background:${m.color}"></div>
          <div>
            <div class="inst-info-top">
              <span class="inst-name">${m.label}</span>
              <span class="inst-role">${m.role} · ${m.duty} · ${m.channel}</span>
              <span class="status-dot-chip" id="instStatus-${id}">Idle</span>
            </div>
            <div class="inst-meter-row" title="Velocity published to AcousticSpaceArtifact">
              <div class="vu-track">
                <div class="vu-fill" id="vuFill-${id}" style="background:${m.color};"></div>
              </div>
              <span class="vu-num mono" id="vuVal-${id}">vel 0</span>
            </div>
          </div>
          <div class="inst-actions">
            <button class="btn-icon btn-mute-icon" data-mute-agent="${id}" title="Mute / Unmute audio" aria-label="Mute / Unmute audio">${ICON_SPEAKER_ON}</button>
            <button class="btn-fault" id="btnFault-${id}" data-fault-agent="${id}">${m.faultVerb}</button>
          </div>
        </div>
      `;
    }).join("");

  el.instrumentList.querySelectorAll("[data-mute-agent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.clientRole === "spectator") return;
      const agent = btn.getAttribute("data-mute-agent");
      const muted = audio.toggleMuteAgent(agent);
      btn.classList.toggle("muted", muted);
      btn.innerHTML = muted ? ICON_SPEAKER_MUTED : ICON_SPEAKER_ON;
      btn.title = muted ? "Unmute audio" : "Mute audio";
    });
  });

  el.instrumentList.querySelectorAll("[data-fault-agent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.clientRole === "spectator") return;
      const agent = btn.getAttribute("data-fault-agent");
      if (agent === "maestro") {
        toggleMaestroFault();
      } else {
        toggleAgentFault(agent);
      }
    });
  });

  document.querySelectorAll("[data-stage-agent]").forEach((group) => {
    group.addEventListener("click", () => {
      if (state.clientRole === "spectator") return;
      const agent = group.getAttribute("data-stage-agent");
      if (agent === "maestro") {
        toggleMaestroFault();
      } else {
        toggleAgentFault(agent);
      }
    });
  });

  if (el.chkShowThoughts) {
    el.chkShowThoughts.addEventListener("change", () => {
      state.showThoughts = Boolean(el.chkShowThoughts.checked);
      if (el.stageThoughtsLayer) {
        el.stageThoughtsLayer.classList.toggle("hidden", !state.showThoughts);
      }
    });
  }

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
  if (state.clientRole === "spectator") return;
  const currentlyQueued = state.queuedFaultedAgents.has(agent);
  sendWs({ action: "agent_fault", agent, enabled: !currentlyQueued });
}

function toggleMaestroFault() {
  if (state.clientRole === "spectator") return;
  sendWs({ action: "maestro_fault", enabled: !state.maestroFaulted });
}

/* ==================== WEBSOCKET CLIENT ==================== */
function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(
    `${proto}://${location.host}/ws/orchestra?session_id=${encodeURIComponent(state.sessionId)}`
  );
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
    try {
      const data = JSON.parse(evt.data);
      handleServerMessage(data);
    } catch (err) {
      console.warn("WS message error:", err);
    }
  };
}

function applySpectatorLocks() {
  const isSpectator = state.clientRole === "spectator";
  document.body.classList.toggle("spectator-mode", isSpectator);
  if (el.btnStartStop) el.btnStartStop.disabled = isSpectator;
  if (el.bpmSlider) el.bpmSlider.disabled = isSpectator;
  if (el.latencySlider) el.latencySlider.disabled = isSpectator;
  if (el.chkUseOllama) el.chkUseOllama.disabled = isSpectator;
  if (el.ollamaModelSelect) el.ollamaModelSelect.disabled = isSpectator;
  if (el.chkAutoChaos12) el.chkAutoChaos12.disabled = isSpectator;
  if (el.btnHealAll) el.btnHealAll.disabled = isSpectator;
  document.querySelectorAll("[data-mute-agent], [data-fault-agent], [data-directive]").forEach((btn) => {
    btn.disabled = isSpectator;
  });
}

function updateClientRoleBadge(role, sessionId) {
  state.clientRole = role || "controller";
  if (sessionId) state.sessionId = sessionId;
  if (el.clientRolePill) {
    el.clientRolePill.style.display = "inline-flex";
    const isSpectator = state.clientRole === "spectator";
    el.clientRolePill.textContent = isSpectator ? "Spectator (Read-Only)" : "Controller";
    el.clientRolePill.className = isSpectator ? "pill brass" : "pill slate";
  }
  applySpectatorLocks();
}

function updateOllamaBadge(useOllama, model, ollamaOk, ollamaError) {
  if (el.chkUseOllama) el.chkUseOllama.checked = Boolean(useOllama);
  if (el.ollamaModelSelect && model) {
    const exists = Array.from(el.ollamaModelSelect.options).some((o) => o.value === model);
    if (!exists) {
      const opt = document.createElement("option");
      opt.value = model;
      opt.textContent = model;
      el.ollamaModelSelect.appendChild(opt);
    }
    el.ollamaModelSelect.value = model;
  }
  if (!el.ollamaStatusPill) return;
  if (!useOllama) {
    el.ollamaStatusPill.textContent = "Simulated AI";
    el.ollamaStatusPill.className = "pill";
    el.ollamaStatusPill.title = "Using rule-based Constrained AI simulator";
  } else if (ollamaOk === false) {
    el.ollamaStatusPill.textContent = "Ollama Fallback";
    el.ollamaStatusPill.className = "pill red";
    el.ollamaStatusPill.title = ollamaError || "Ollama unreachable; instant fallback active";
  } else {
    el.ollamaStatusPill.textContent = `Ollama: ${model || "active"}`;
    el.ollamaStatusPill.className = "pill green";
    el.ollamaStatusPill.title = "Live local Ollama API enabled";
  }
}

function showSyncActionBanner(mode, text, btnText) {
  if (!el.syncActionBanner) return;
  el.syncActionBanner.style.display = "flex";
  el.syncActionBanner.dataset.mode = mode;
  el.syncActionText.textContent = text;
  el.btnSyncAction.textContent = btnText;
}

function hideSyncActionBanner() {
  if (!el.syncActionBanner) return;
  el.syncActionBanner.style.display = "none";
  el.syncActionBanner.dataset.mode = "";
}

function applyMidStreamSync(msg) {
  state.running = true;
  state.paused = Boolean(msg.paused);
  state.maestroFaulted = Boolean(msg.maestro_faulted);
  state.maestroHaltedAgents = new Set(msg.maestro_halted_agents || []);
  state.quorumHold = Boolean(msg.quorum_hold);
  state.playingMeasure = msg.playing_measure || 1;
  state.bufferedMeasure = msg.buffered_measure || state.playingMeasure;
  if (msg.engine_mode) updateEngineBadge(msg.engine_mode, msg.engine_mode === "jacamo_jvm");
  if (msg.client_role) updateClientRoleBadge(msg.client_role, msg.session_id);
  syncMaestroVisuals();

  if (Array.isArray(msg.bundles)) {
    for (const b of msg.bundles) {
      state.bundles.set(b.measure, b);
    }
  }

  if (state.maestroFaulted) {
    audio.pauseSession();
    showSyncActionBanner(
      "recover_maestro",
      "MaestroAgent is unwell (stomach ache) — measures frozen until Conductor recovers.",
      state.clientRole === "controller" ? "Recover Maestro & Resume" : "Waiting for Controller"
    );
    if (el.btnSyncAction) el.btnSyncAction.disabled = state.clientRole !== "controller";
    setAgentThought("maestro", "Stomach ache! Pausing orchestra & freezing measures until I recover.", "fault");
    return;
  }

  if (state.paused) {
    audio.pauseSession();
    showSyncActionBanner(
      "resume",
      "Session is paused (sleep / AudioContext suspended). Click Resume to re-synchronize and continue.",
      state.clientRole === "controller" ? "Resume (Resync)" : "Paused by Controller"
    );
    if (el.btnSyncAction) el.btnSyncAction.disabled = state.clientRole !== "controller";
    return;
  }

  // Check Browser Autoplay Policy: if AudioContext isn't running yet, prompt single-click unlock ([SYNC-05])
  if (!audio.ctx || audio.ctx.state !== "running") {
    state.pendingSync = msg;
    showSyncActionBanner(
      "unlock",
      "Live orchestra performance is already in progress. Click to unlock browser audio & sync mid-stream.",
      "Unlock Audio & Sync"
    );
    const active = state.bundles.get(state.playingMeasure);
    if (active) renderPlayingMeta(active);
    return;
  }

  hideSyncActionBanner();
  audio.syncAnchor(msg.server_elapsed_ms || 0, state.lastRttMs || 0);
  if (Array.isArray(msg.bundles)) {
    for (const b of msg.bundles) {
      audio.scheduleMeasureBundle(b);
    }
    const active = state.bundles.get(state.playingMeasure) || msg.bundles[0];
    if (active) {
      renderPlayingMeta(active);
      renderDecisions(active);
      renderNorms(active);
      renderPqTable(active);
    }
  }
  updatePlayButton();
  el.stageStatusPill.textContent = "Live Performance (Synced)";
  el.stageStatusPill.className = "pill green";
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

    case "client_role":
      updateClientRoleBadge(msg.role, msg.session_id);
      if (msg.message) showToast(msg.message);
      break;

    case "state_snapshot":
      state.running = msg.running;
      state.paused = Boolean(msg.paused);
      state.quorumHold = Boolean(msg.quorum_hold);
      state.maestroFaulted = Boolean(msg.maestro_faulted);
      state.maestroHaltedAgents = new Set(msg.maestro_halted_agents || []);
      state.bpm = msg.bpm;
      state.baseBpm = msg.base_bpm || msg.bpm;
      state.queuedFaultedAgents = new Set(msg.faulted_agents || []);
      state.faultedAgents = new Set(msg.faulted_agents || []);
      state.compensationMap = msg.compensation_map || {};
      updateEngineBadge(msg.engine_mode, msg.jacamo_connected);
      updateClientRoleBadge(msg.client_role || "controller", msg.session_id);
      updateOllamaBadge(msg.use_ollama, msg.ollama_model, msg.ollama_ok, msg.ollama_error);
      el.bpmSlider.value = Math.round(state.baseBpm);
      el.bpmSliderLabel.textContent = `${Math.round(state.baseBpm)} BPM`;
      el.latencySlider.value = msg.simulated_latency_ms;
      el.latencyValueLabel.textContent = `${msg.simulated_latency_ms} ms`;
      updateLatencyNote(msg.simulated_latency_ms);
      el.chkAutoChaos12.checked = Boolean(msg.auto_chaos_m12);
      updatePlayButton();
      syncFaultVisuals();
      syncMaestroVisuals();
      break;

    case "session_sync":
      applyMidStreamSync(msg);
      break;

    case "session_paused":
      state.paused = true;
      updatePerformingBodyClass();
      audio.pauseSession();
      el.stageStatusPill.textContent = "Paused";
      el.stageStatusPill.className = "pill brass";
      showSyncActionBanner(
        "resume",
        msg.reason || "Session paused due to sleep or audio suspension.",
        state.clientRole === "controller" ? "Resume (Resync)" : "Paused by Controller"
      );
      if (el.btnSyncAction) el.btnSyncAction.disabled = state.clientRole !== "controller";
      break;

    case "maestro_unwell_started":
      // Phase 1 of decentralized Maestro halt: Maestro stops baton, instruments STILL playing until each notices!
      state.maestroFaulted = true;
      state.maestroHaltedAgents.clear();
      syncMaestroVisuals();
      el.stageStatusPill.textContent = "Maestro Unwell (Agents Halting...)";
      el.stageStatusPill.className = "pill red";
      el.maestroDirectiveText.textContent =
        msg.directive || "MaestroAgent unwell — musicians noticing and halting...";
      el.maestroMoodPill.textContent = "maestro_unwell";
      el.maestroMoodPill.className = "pill red";
      el.maestroBanner.classList.add("crisis");
      setAgentThought(
        "maestro",
        "Oh! My stomach hurts — stopping the baton for a moment!",
        "fault",
        msg.directive
      );
      showToast(msg.directive || "MaestroAgent unwell — musicians noticing!", true);
      break;

    case "agent_maestro_halt": {
      // Phase 2: Each musician independently perceives Maestro stopped & halts its own instrument!
      const aid = msg.agent;
      state.maestroHaltedAgents.add(aid);
      audio.setMaestroHalted(aid, true);
      const fill = document.getElementById(`vuFill-${aid}`);
      const val = document.getElementById(`vuVal-${aid}`);
      const statusPill = document.getElementById(`instStatus-${aid}`);
      const badge = document.getElementById(`stageBadge-${aid}`);
      if (fill) fill.style.width = "0%";
      if (val) val.textContent = "vel 0";
      if (statusPill && !state.faultedAgents.has(aid)) {
        statusPill.textContent = "Halted (No Maestro)";
        statusPill.className = "status-dot-chip is-warn";
      }
      if (badge && !state.faultedAgents.has(aid)) {
        badge.textContent = "Halted · Maestro Stopped";
        badge.setAttribute("fill", STAGE_BADGE_COLORS.halted);
      }
      if (!msg.already_faulted) {
        const haltLine = {
          violin_1: "Maestro stopped — pausing my Violin 1!",
          violin_2: "Maestro stopped — pausing my Violin 2!",
          piano: "Maestro stopped — pausing my Piano!",
          cello: "Maestro stopped — pausing my Cello!",
        }[aid] || "Maestro stopped — halting my instrument!";
        setAgentThought(aid, haltLine, "crisis", msg.thought || haltLine);
      }
      break;
    }

    case "maestro_hold":
      // Phase 3: ALL instruments have independently stopped -> NOW measures freeze until Maestro recovers!
      state.maestroFaulted = Boolean(msg.active);
      if (Array.isArray(msg.halted_agents)) {
        state.maestroHaltedAgents = new Set(msg.halted_agents);
      }
      syncMaestroVisuals();
      if (state.maestroFaulted) {
        if (state.running) {
          state.paused = true;
          audio.pauseSession();
        }
        el.stageStatusPill.textContent = "Maestro Unwell (Measures Frozen)";
        el.stageStatusPill.className = "pill red";
        el.maestroDirectiveText.textContent =
          msg.directive || "All musicians halted — measures frozen until Maestro recovers.";
        el.maestroMoodPill.textContent = "maestro_hold";
        el.maestroMoodPill.className = "pill red";
        el.maestroBanner.classList.add("crisis");
        setAgentThought(
          "maestro",
          "Everyone stopped safely — waiting until I feel better!",
          "fault",
          msg.directive
        );
        showSyncActionBanner(
          "recover_maestro",
          msg.directive || "All musicians halted after MaestroAgent fell unwell — click Recover Maestro to resume.",
          state.clientRole === "controller" ? "Recover Maestro & Resume" : "Waiting for Controller"
        );
        if (el.btnSyncAction) el.btnSyncAction.disabled = state.clientRole !== "controller";
      } else {
        state.maestroHaltedAgents.clear();
        audio.clearMaestroHalts();
        el.maestroBanner.classList.remove("crisis");
        if (!state.quorumHold) {
          hideSyncActionBanner();
          if (el.btnSyncAction) el.btnSyncAction.disabled = false;
        }
        clearThoughtBubbles();
        syncFaultVisuals();
        showToast(msg.directive || "MaestroAgent recovered — orchestra resuming.");
      }
      break;

    case "quorum_hold":
      state.quorumHold = Boolean(msg.active);
      if (state.quorumHold) {
        audio.pauseSession();
        el.stageStatusPill.textContent = "Maestro HOLD (Quorum < 2)";
        el.stageStatusPill.className = "pill red";
        el.maestroDirectiveText.textContent = msg.directive || "Ensemble quorum (<2 healthy) breached — paused.";
        el.maestroMoodPill.textContent = "quorum_hold";
        el.maestroMoodPill.className = "pill red";
        el.maestroBanner.classList.add("crisis");
        setAgentThought(
          "maestro",
          "Too few players left — pausing until two return!",
          "fault",
          msg.directive
        );
        showSyncActionBanner(
          "repair_quorum",
          msg.directive || "MaestroAgent HOLD: Repair instruments until at least 2 musicians are healthy to resume.",
          state.clientRole === "controller" ? "Repair All & Resume" : "Waiting for Controller"
        );
        if (el.btnSyncAction) el.btnSyncAction.disabled = state.clientRole !== "controller";
        showToast(msg.directive || "MaestroAgent HOLD/STANDBY: Ensemble quorum (<2) breached.", true);
      } else {
        hideSyncActionBanner();
        if (el.btnSyncAction) el.btnSyncAction.disabled = false;
        showToast(msg.directive || "Ensemble quorum restored — resuming performance.");
      }
      break;

    case "session_resumed":
      state.paused = false;
      updatePerformingBodyClass();
      state.quorumHold = false;
      state.maestroFaulted = false;
      state.maestroHaltedAgents.clear();
      audio.clearMaestroHalts();
      syncMaestroVisuals();
      if (el.btnSyncAction) el.btnSyncAction.disabled = false;
      applyMidStreamSync({ ...msg, paused: false, running: true });
      showToast("Session resumed and audio clocks re-synchronized.");
      break;

    case "session_started":
      state.running = true;
      state.paused = false;
      state.maestroFaulted = false;
      state.maestroHaltedAgents.clear();
      state.quorumHold = false;
      state.pendingSync = null;
      hideSyncActionBanner();
      clearThoughtBubbles();
      state.bundles.clear();
      state.harmonyHistory = [];
      state.queuedFaultedAgents.clear();
      state.faultedAgents.clear();
      state.compensationMap = {};
      state.pendingDirective = null;
      state.queuedCadenza = null;
      state.liveCadenza = false;
      state.crisisActive = false;
      syncDirectiveButtons("normal");
      state.playingMeasure = 1;
      state.bufferedMeasure = 1;
      updateEngineBadge(msg.engine_mode, msg.engine_mode === "jacamo_jvm");
      audio.startSession(msg.pre_roll_ms || 400);
      updatePlayButton();
      syncFaultVisuals();
      syncMaestroVisuals();
      el.stageStatusPill.textContent = "Live Performance";
      el.stageStatusPill.className = "pill green";
      showToast(
        `Orchestra started on ${msg.engine_mode === "jacamo_jvm" ? "JaCaMo 1.3.1 JVM" : "Python MAS"} — Measure 1 pre-buffered (${msg.pre_roll_ms} ms lead).`
      );
      break;

    case "session_stopped":
      state.running = false;
      state.paused = false;
      state.maestroFaulted = false;
      state.maestroHaltedAgents.clear();
      state.quorumHold = false;
      state.pendingSync = null;
      state.pendingDirective = null;
      state.queuedCadenza = null;
      state.liveCadenza = false;
      hideSyncActionBanner();
      clearThoughtBubbles();
      audio.stopSession();
      updatePlayButton();
      syncDirectiveButtons("normal");
      syncCadenzaButton();
      syncMaestroVisuals();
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

    case "cancel_measure":
      if (typeof msg.measure === "number") {
        audio.cancelMeasure(msg.measure);
        state.bundles.delete(msg.measure);
      }
      break;

    case "measure_playing": {
      state.playingMeasure = msg.measure;
      const drift = audio.getElapsedMs() - msg.server_elapsed_ms;
      state.lastDriftMs = drift;
      const evCount = msg.buffered_events_count ?? msg.priority_queue_size ?? 0;
      el.pqCountPill.textContent = `Measure Bundle: ${evCount} events`;
      updateSyncPill();
      const b = state.bundles.get(msg.measure);
      if (b) renderPlayingMeta(b);
      break;
    }

    case "clock_pong": {
      const rtt = performance.now() - msg.client_ts;
      state.lastRttMs = rtt;
      updateEngineBadge(msg.engine_mode, msg.jacamo_connected);
      if (state.running && !state.paused && !state.quorumHold && audio.isPlaying && msg.server_elapsed_ms > 0) {
        const estServer = msg.server_elapsed_ms + rtt / 2.0;
        const rawDrift = audio.getElapsedMs() - estServer;
        state.lastDriftMs = rawDrift;
        updateSyncPill();

        // Edge Case 4 ([SYNC-04]): huge jump (>2000 ms, e.g. OS sleep) -> auto-pause cleanly
        if (Math.abs(rawDrift) > 2000 && state.clientRole === "controller") {
          sendWs({
            action: "pause",
            reason: `Large clock jump detected (${Math.round(rawDrift)} ms, likely OS sleep). Paused safely.`,
          });
        } else if (rtt < 150) {
          // Client-side EWMA drift filter + gentle measure-boundary micro-alignment ([SYNC-02 / 8-A])
          state.smoothedDriftMs = 0.35 * rawDrift + 0.65 * state.smoothedDriftMs;
          if (Math.abs(state.smoothedDriftMs) >= 40) {
            state.pendingDriftCorrectionMs = Math.max(-15, Math.min(15, state.smoothedDriftMs * 0.5));
          } else {
            state.pendingDriftCorrectionMs = 0;
          }
        }
      }
      break;
    }

    case "control_ack":
      if (Array.isArray(msg.faulted_agents)) {
        // Option B: Instant 0 ms fault silence + live stage lock for newly faulted agents;
        // Repairs stay cleanly queued until the pre-emptively re-buffered Measure N+1 downbeat!
        const nextFaulted = new Set(msg.faulted_agents);
        state.queuedFaultedAgents = nextFaulted;

        for (const id of INSTRUMENTS) {
          if (nextFaulted.has(id)) {
            audio.setFaultMuted(id, true);
            state.faultedAgents.add(id);
            const fill = document.getElementById(`vuFill-${id}`);
            const val = document.getElementById(`vuVal-${id}`);
            const strip = document.getElementById(`instStrip-${id}`);
            const statusPill = document.getElementById(`instStatus-${id}`);
            if (fill) fill.style.width = "0%";
            if (val) val.textContent = "vel 0";
            if (strip) {
              strip.classList.add("faulted");
              strip.classList.remove("compensating");
            }
            if (statusPill) {
              statusPill.textContent = "Faulted (vel=0)";
              statusPill.className = "pill red";
            }
            setAgentThought(id, FAULT_SPEECH_LINES[id] || "Out of action until repaired!", "fault");
          } else if (!state.running) {
            audio.setFaultMuted(id, false);
            state.faultedAgents.delete(id);
          }
        }
        syncFaultVisuals();
      }
      if (typeof msg.maestro_faulted === "boolean") {
        state.maestroFaulted = msg.maestro_faulted;
        syncMaestroVisuals();
      }
      if (typeof msg.use_ollama === "boolean") {
        updateOllamaBadge(msg.use_ollama, msg.ollama_model, null, null);
      }
      if (typeof msg.manual_cadenza === "boolean") {
        state.queuedCadenza = msg.manual_cadenza;
        if (!state.running) {
          state.liveCadenza = msg.manual_cadenza;
        }
        syncCadenzaButton();
      }
      if (msg.message) {
        const isDanger = (msg.action === "agent_fault" && msg.enabled === true) || Boolean(msg.rejected);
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
  // NOTE: Do NOT mutate LIVE stage faultedAgents / compensationMap here because `bundle` is FUTURE Measure N+1!
  // Live stage visuals are strictly updated in renderPlayingMeta(playingBundle) when audio actually plays.

  for (const k of state.bundles.keys()) {
    if (k < bundle.measure - 5) state.bundles.delete(k);
  }

  // Apply queued client-side EWMA drift micro-alignment strictly on measure boundary ([SYNC-02 / 8-A])
  if (Math.abs(state.pendingDriftCorrectionMs) >= 1 && audio.isPlaying) {
    audio.nudgeAnchorMs(state.pendingDriftCorrectionMs);
    state.smoothedDriftMs -= state.pendingDriftCorrectionMs;
    state.pendingDriftCorrectionMs = 0;
  }

  const { leadMs } = audio.scheduleMeasureBundle(bundle);
  state.lastAudioLeadMs = leadMs;
  updateSyncPill();

  const effectiveLead = Math.max(0, Math.round(leadMs || bundle.lookahead_lead_ms));
  el.lookaheadProgressFill.style.width = "100%";
  el.tlLookaheadMeta.textContent = bundle.rebuffered
    ? `Measure ${bundle.measure} RE-BUFFERED (${bundle.events.length} MIDI notes · Option B)`
    : `Measure ${bundle.measure} buffered (${bundle.events.length} MIDI notes)`;
  el.tlLookaheadLead.textContent = `+${effectiveLead} ms`;
  el.tlLookaheadLead.style.color = effectiveLead > 450 ? "var(--forest)" : "var(--amber)";
  el.pqCountPill.textContent = `Measure Bundle: ${bundle.buffered_events_count ?? bundle.events.length} events`;
  if (bundle.rebuffered) {
    showToast(`Pre-emptive Re-Buffer: Measure ${bundle.measure} updated live for instant recovery (+${effectiveLead} ms lead).`);
  }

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

  if (bundle.measure === 1) {
    renderPlayingMeta(bundle);
  }
}

function renderPlayingMeta(bundle) {
  // Lock LIVE stage visuals & audio fault mutes strictly to the PLAYING measure!
  // Preserve any mid-measure newly snapped agent that was muted at 0 ms before this bundle was built.
  state.crisisActive = Boolean(bundle.crisis_active);
  const combinedFaulted = new Set(bundle.faulted_agents || []);
  for (const qId of state.queuedFaultedAgents) {
    combinedFaulted.add(qId);
  }
  state.faultedAgents = combinedFaulted;
  state.compensationMap = bundle.compensation_map || {};
  audio.syncFaultMutes(Array.from(combinedFaulted));
  syncFaultVisuals();
  syncMaestroVisuals();
  renderThoughtBubbles(bundle);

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

  // Sync segmented directive buttons with real backend conductor_mood & dynamic_plateau ([ORG-04 / 4-A])
  // Show "(Queued...)" on freshly clicked directive until the affected measure actually starts playing!
  const activeDir = resolveActiveDirective(bundle);
  if (state.pendingDirective) {
    if (activeDir === state.pendingDirective || bundle.measure >= state.pendingDirectiveSetMeasure + 3) {
      state.pendingDirective = null;
    }
  }
  syncDirectiveButtons(activeDir);

  state.liveCadenza = Boolean(bundle.is_cadenza);
  if (state.queuedCadenza !== null && state.liveCadenza === state.queuedCadenza) {
    state.queuedCadenza = null;
  }
  syncCadenzaButton();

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
    const isFaulted = state.faultedAgents.has(id);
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
        statusPill.className = "status-dot-chip is-live";
      }
    }
  }
}

const DIRECTIVE_BASE_LABELS = {
  normal: "Normal",
  crescendo: "Crescendo (+15)",
  diminuendo: "Diminuendo",
  dramatic: "Dramatic",
};

function resolveActiveDirective(bundle) {
  if (!bundle) return "normal";
  const mood = bundle.conductor_mood;
  if (mood === "crescendo" || mood === "forte_plateau") return "crescendo";
  if (mood === "diminuendo" || mood === "piano_plateau") return "diminuendo";
  if (mood === "dramatic") return "dramatic";
  // Orthogonal states (cadenza / crisis_recovery / serene): preserve underlying dynamic plateau
  const plateau = Number(bundle.dynamic_plateau || 0);
  if (plateau > 0) return "crescendo";
  if (plateau < 0) return "diminuendo";
  return "normal";
}

function syncDirectiveButtons(liveActiveDir) {
  const effectiveLive = liveActiveDir || "normal";
  document.querySelectorAll("[data-directive]").forEach((b) => {
    const dir = b.getAttribute("data-directive");
    if (dir === "cadenza_toggle") return;
    const baseLabel = DIRECTIVE_BASE_LABELS[dir] || dir;
    const isQueued = Boolean(state.running && state.pendingDirective === dir && effectiveLive !== dir);
    const isActive = state.running ? dir === effectiveLive : dir === (state.pendingDirective || effectiveLive);
    b.classList.toggle("active", isActive && !isQueued);
    b.classList.toggle("queued", isQueued);
    b.textContent = isQueued ? `${baseLabel} (Queued...)` : baseLabel;
  });
}

function syncCadenzaButton() {
  if (!el.btnCadenza) return;
  const isQueued = state.running && state.queuedCadenza !== null && state.queuedCadenza !== state.liveCadenza;
  el.btnCadenza.classList.toggle("active", state.liveCadenza && !isQueued);
  el.btnCadenza.classList.toggle("queued", isQueued);
  if (isQueued) {
    el.btnCadenza.textContent = state.queuedCadenza ? "Cadenza (Queued...)" : "Cadenza Off (Queued...)";
  } else {
    el.btnCadenza.textContent = "Cadenza Perm.";
  }
}

/* ==================== STAGE FAULTS, MAESTRO ILLNESS & THOUGHT BUBBLES ==================== */
const SHORT_NAME = {
  violin_1: "Violin 1",
  violin_2: "Violin 2",
  piano: "Piano",
  cello: "Cello",
  maestro: "Maestro",
};

const ROLE_CUE = {
  violin_1: "take the melody",
  violin_2: "cover the canon",
  piano: "fill the harmony",
  cello: "take the bass",
};

const FAULT_SPEECH_LINES = {
  violin_1: "My string just snapped! Pausing until it's fixed.",
  violin_2: "My bow slipped out! Quiet until I'm back.",
  piano: "My keys are stuck! Stepping out until repaired.",
  cello: "My bass string snapped! Silent until it's fixed.",
};

function buildNaturalStageThought(agentId, bundle, isFaulted, isComp) {
  const compMap = bundle?.compensation_map || {};
  const entries = Object.entries(compMap);

  if (agentId === "maestro") {
    if (state.quorumHold) {
      return "Too few players left — pausing until two return.";
    }
    if (bundle?.crisis_active && entries.length > 0) {
      const bpmStr = bundle.bpm ? `${Number(bundle.bpm).toFixed(1)} BPM` : "";
      if (entries.length === 1) {
        const [missing, helper] = entries[0];
        const mName = SHORT_NAME[missing] || missing;
        const hName = SHORT_NAME[helper] || helper;
        const cue = ROLE_CUE[missing] || "cover the part";
        return bpmStr
          ? `${mName} is out — ${hName}, ${cue}! Slowing to ${bpmStr}.`
          : `${mName} is out — ${hName}, ${cue}!`;
      }
      const uniqueHelpers = [...new Set(entries.map(([, h]) => h))];
      const missingNames = entries.map(([m]) => SHORT_NAME[m] || m);
      if (uniqueHelpers.length === 1) {
        const hName = SHORT_NAME[uniqueHelpers[0]] || uniqueHelpers[0];
        return bpmStr
          ? `${missingNames.join(" & ")} are out — ${hName}, cover both! ${bpmStr}.`
          : `${missingNames.join(" & ")} are out — ${hName}, cover both!`;
      }
      const helperNames = uniqueHelpers.map((h) => SHORT_NAME[h] || h);
      return bpmStr
        ? `${entries.length} players out — ${helperNames.join(" & ")}, cover the gaps! ${bpmStr}.`
        : `${entries.length} players out — ${helperNames.join(" & ")}, cover the gaps!`;
    }
    return "Hold steady, everyone — we'll adjust together!";
  }

  if (isFaulted) {
    return FAULT_SPEECH_LINES[agentId] || "Stepping out until I'm repaired!";
  }

  if (isComp) {
    const targets = entries.filter(([, h]) => h === agentId).map(([m]) => m);
    if (agentId === "piano") {
      if (targets.includes("violin_1") && targets.includes("violin_2")) {
        return "I'll carry both violin melodies on piano!";
      }
      if (targets.includes("violin_1") && targets.includes("cello")) {
        return "Got Violin 1's melody and Cello's bass covered!";
      }
      if (targets.includes("violin_2") && targets.includes("cello")) {
        return "Covering the canon and doubling the bass line!";
      }
      if (targets.includes("cello")) {
        return "No worries, I'll double the bass in my left hand!";
      }
      if (targets.includes("violin_1")) {
        return "I've got Violin 1's melody in my right hand!";
      }
      if (targets.includes("violin_2")) {
        return "Weaving Violin 2's canon into my chords!";
      }
    }
    if (agentId === "violin_2") {
      if (targets.includes("violin_1")) return "I'll step up and lead the main melody!";
      if (targets.includes("cello")) return "Holding a warm low line to cover Cello!";
      if (targets.includes("piano")) return "Adding harmony notes to fill Piano's space!";
    }
    if (agentId === "cello") {
      if (targets.includes("piano")) return "Playing broken chords to cover Piano's harmony!";
      if (targets.includes("violin_1")) return "Bringing the theme forward while Violin 1 is out!";
      if (targets.includes("violin_2")) return "Supporting the canon line from the bass!";
    }
    if (agentId === "violin_1") {
      if (targets.includes("violin_2")) return "Adding double-stops to cover Violin 2!";
      if (targets.includes("piano")) return "Filling the phrase texture while Piano is out!";
      if (targets.includes("cello")) return "Anchoring the phrase until Cello returns!";
    }
    const tNames = targets.map((t) => SHORT_NAME[t] || t).join(" & ");
    return `Covering ${tNames} until they're back!`;
  }

  return "";
}

function formatAgentThought(rawReasoning) {
  if (!rawReasoning) return "";
  let txt = String(rawReasoning).trim();
  // Strip leading/trailing bracketed technical prefixes like "[Jason BDI MaestroAgent]"
  txt = txt.replace(/^\[[^\]]+\]\s*/g, "").replace(/\s*\[[^\]]+\]$/g, "").trim();
  // If Jason BDI prepended "PlanThought | LLMReason", prefer the agent's concise plan thought
  if (txt.includes(" | ")) {
    txt = txt.split(" | ")[0].trim();
  }
  // Never slice mid-word: only trim on a clean word boundary if unexpectedly very long
  if (txt.length > 120) {
    const cut = txt.slice(0, 120);
    const lastSpace = cut.lastIndexOf(" ");
    txt = (lastSpace > 60 ? cut.slice(0, lastSpace) : cut).trimEnd() + "…";
  }
  return txt;
}

function setAgentThought(agentId, text, variant = "normal", fullTitle = null) {
  const bubble = document.getElementById(`thought-${agentId}`);
  if (!bubble) return;
  const clean = (text || "").trim();
  if (!clean) {
    bubble.classList.remove("visible", "crisis", "fault");
    bubble.textContent = "";
    bubble.title = "";
    return;
  }
  bubble.textContent = `“${clean}”`;
  bubble.title = fullTitle || clean;
  bubble.classList.remove("crisis", "fault");
  if (variant === "crisis") bubble.classList.add("crisis");
  if (variant === "fault") bubble.classList.add("fault");
  bubble.classList.add("visible");
}

function clearThoughtBubbles() {
  for (const id of AGENT_ORDER) {
    setAgentThought(id, "");
  }
}

function renderThoughtBubbles(bundle) {
  // Show concise, natural spoken bubbles during coordination events (faults, compensation, Maestro crisis/illness, Quorum HOLD)
  // Full technical BDI / CArtAgO / Moise+ reasoning stays intact in hover tooltip (`title`) and Decisions tab.
  if (!bundle || !Array.isArray(bundle.decisions)) return;
  if (state.maestroFaulted) return; // Preserve live Maestro-unwell + musician halt cascade bubbles

  const compHelpers = new Set(Object.values(bundle.compensation_map || {}));
  const hasAnyCrisis = Boolean(bundle.crisis_active) || state.faultedAgents.size > 0 || state.quorumHold;

  if (!hasAnyCrisis) {
    clearThoughtBubbles();
    return;
  }

  for (const d of bundle.decisions) {
    const id = d.agent;
    const raw = d.decision?.reasoning || "";

    if (id === "maestro") {
      if (bundle.crisis_active || state.quorumHold) {
        const spoken = buildNaturalStageThought("maestro", bundle, false, false) || formatAgentThought(raw || bundle.conductor_directive);
        setAgentThought(
          "maestro",
          spoken,
          state.quorumHold ? "fault" : "crisis",
          `[MaestroAgent · M${bundle.measure}] ${raw || bundle.conductor_directive}`
        );
      } else {
        setAgentThought("maestro", "");
      }
      continue;
    }

    const isFaulted = state.faultedAgents.has(id);
    const isComp = !isFaulted && compHelpers.has(id);

    if (isFaulted) {
      const spoken = buildNaturalStageThought(id, bundle, true, false) || formatAgentThought(raw);
      setAgentThought(
        id,
        spoken,
        "fault",
        `[${AGENT_META[id]?.label || id} · M${bundle.measure}] ${raw}`
      );
    } else if (isComp) {
      const spoken = buildNaturalStageThought(id, bundle, false, true) || formatAgentThought(raw);
      setAgentThought(
        id,
        spoken,
        "crisis",
        `[${AGENT_META[id]?.label || id} · M${bundle.measure}] ${raw}`
      );
    } else {
      // Healthy non-compensating peer stays quiet (no visual noise)
      setAgentThought(id, "");
    }
  }
}

function syncMaestroVisuals() {
  const isUnwell = state.maestroFaulted;
  const faultMark = document.getElementById("fault-maestro");
  const badge = document.getElementById("stageBadge-maestro");
  const stageGroup = document.getElementById("stage-maestro");
  const strip = document.getElementById("instStrip-maestro");
  const statusPill = document.getElementById("instStatus-maestro");
  const btn = document.getElementById("btnFault-maestro");

  if (stageGroup) stageGroup.classList.toggle("is-faulted", isUnwell);
  if (faultMark) faultMark.style.display = isUnwell ? "block" : "none";
  if (badge) {
    badge.textContent = isUnwell ? "Unwell · Orchestra HOLD" : "Conductor · Moise+ Lead";
    badge.setAttribute("fill", isUnwell ? STAGE_BADGE_COLORS.faulted : STAGE_BADGE_COLORS.maestro);
  }
  if (strip) strip.classList.toggle("faulted", isUnwell);
  if (statusPill) {
    if (isUnwell) {
      statusPill.textContent = "Unwell (HOLD)";
      statusPill.className = "pill red";
    } else if (state.running) {
      statusPill.textContent = "Conducting";
      statusPill.className = "status-dot-chip is-live";
    } else {
      statusPill.textContent = "Idle";
      statusPill.className = "status-dot-chip";
    }
  }
  if (btn) {
    btn.classList.toggle("is-faulted", isUnwell);
    btn.textContent = isUnwell ? "Recover Maestro" : "Maestro Unwell";
  }
  syncFaultButtons();
}

function syncFaultButtons() {
  const anyQueuedOrLive =
    state.queuedFaultedAgents.size > 0 || state.faultedAgents.size > 0 || state.maestroFaulted;
  el.btnHealAll.style.display = anyQueuedOrLive ? "inline-flex" : "none";

  for (const id of INSTRUMENTS) {
    const meta = AGENT_META[id];
    const isQueued = state.queuedFaultedAgents.has(id);
    const isLive = state.faultedAgents.has(id);
    const btn = document.getElementById(`btnFault-${id}`);
    if (!btn) continue;

    btn.classList.toggle("is-faulted", isQueued);
    if (isQueued && !isLive && state.running) {
      btn.textContent = "Fault Queued...";
    } else if (!isQueued && isLive && state.running) {
      btn.textContent = "Repair Queued...";
    } else {
      btn.textContent = isQueued ? "Repair" : meta.faultVerb;
    }
  }
}

function syncFaultVisuals() {
  const compMap = state.compensationMap || {};
  const helpers = new Set(Object.values(compMap));
  syncFaultButtons();

  for (const id of INSTRUMENTS) {
    const meta = AGENT_META[id];
    const isFaulted = state.faultedAgents.has(id);
    const isComp = !isFaulted && helpers.has(id);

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
        badge.setAttribute("fill", STAGE_BADGE_COLORS.faulted);
      } else if (isComp) {
        const targets = Object.entries(compMap)
          .filter(([, h]) => h === id)
          .map(([m]) => AGENT_META[m]?.label || m);
        badge.textContent = `Covering ${targets.join(" + ")}`;
        badge.setAttribute("fill", STAGE_BADGE_COLORS.compensating);
      } else {
        badge.textContent = `${meta.role} · ${meta.duty}`;
        badge.setAttribute("fill", STAGE_BADGE_COLORS[id] || "#fbf5e8");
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

    const isVerticalPair = Math.abs(from.x - to.x) < 100;
    const midX = isVerticalPair
      ? (from.x < 380 ? from.x + 112 : from.x - 112)
      : (from.x + to.x) / 2;
    const midY = isVerticalPair
      ? (from.y + to.y) / 2 + 18
      : (from.y + to.y) / 2 - 42;

    const glowPath = document.createElementNS(SVG_NS, "path");
    glowPath.setAttribute("d", `M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`);
    glowPath.setAttribute("fill", "none");
    glowPath.setAttribute("stroke", "#ff5a6e");
    glowPath.setAttribute("stroke-width", "6");
    glowPath.setAttribute("stroke-linecap", "round");
    glowPath.setAttribute("opacity", "0.22");
    el.stageCompArcs.appendChild(glowPath);

    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", `M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`);
    path.setAttribute("class", "comp-arc-flow");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "#ff6b7d");
    path.setAttribute("stroke-width", "2.4");
    path.setAttribute("stroke-dasharray", "6 5");
    path.setAttribute("opacity", "0.96");
    path.setAttribute("marker-end", "url(#compArrow)");
    el.stageCompArcs.appendChild(path);

    const shortFrom = AGENT_META[helper].label.replace(/Agent$/, "");
    const shortTo = AGENT_META[missing].label.replace(/Agent$/, "");
    const labelText = `${shortFrom} → ${shortTo}`;
    const labelX = isVerticalPair ? (from.x < 380 ? midX - 18 : midX + 18) : midX;
    const labelY = isVerticalPair ? midY + 4 : midY - 6;
    const bg = document.createElementNS(SVG_NS, "rect");
    const boxW = labelText.length * 6.0 + 18;
    bg.setAttribute("x", String(labelX - boxW / 2));
    bg.setAttribute("y", String(labelY - 11));
    bg.setAttribute("width", String(boxW));
    bg.setAttribute("height", "20");
    bg.setAttribute("rx", "10");
    bg.setAttribute("fill", "#240b10");
    bg.setAttribute("fill-opacity", "0.92");
    bg.setAttribute("stroke", "#f06575");
    bg.setAttribute("stroke-width", "1.1");
    el.stageCompArcs.appendChild(bg);

    const txt = document.createElementNS(SVG_NS, "text");
    txt.setAttribute("x", String(labelX));
    txt.setAttribute("y", String(labelY + 2.5));
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("font-size", "9.2");
    txt.setAttribute("font-weight", "700");
    txt.setAttribute("fill", "#ffe4e8");
    txt.textContent = labelText;
    el.stageCompArcs.appendChild(txt);
  }
}

/* ==================== TABBED INSPECTOR PANELS (XSS-Safe [QUAL-01]) ==================== */
function renderDecisions(bundle) {
  el.decisionsMeasurePill.textContent = `Measure ${bundle.measure}`;
  const timingByAgent = new Map((bundle.agent_timings || []).map((t) => [t.agent, t]));
  el.decisionsGrid.innerHTML = bundle.decisions
    .map((d) => {
      const m = AGENT_META[d.agent] || { label: d.agent, color: "#1e1c19" };
      const orn =
        d.decision.ornamentation !== "none"
          ? `<span class="pill brass">${escapeHtml(d.decision.ornamentation)}</span>`
          : "";
      const src = timingByAgent.get(d.agent)?.source || "";
      let srcBadge = "";
      if (src === "ollama_sanitized") {
        srcBadge = `<span class="pill brass" title="LLMOutputValidator sanitized 1 invalid field">LLM Sanitized</span>`;
      } else if (src === "ollama_rejected") {
        srcBadge = `<span class="pill red" title="LLMOutputValidator rejected 2+ invalid fields; deterministic fallback used">LLM Rejected</span>`;
      } else if (src === "deadline_fallback") {
        srcBadge = `<span class="pill brass" title="DeadlineGuard timeout fallback">DeadlineGuard</span>`;
      } else if (src === "ollama" || src === "jacamo_ollama") {
        srcBadge = `<span class="pill green" title="Validated Ollama LLM response">Ollama</span>`;
      }
      const badges = orn || srcBadge
        ? `<span style="display:inline-flex; gap:4px; align-items:center;">${srcBadge}${orn}</span>`
        : "";
      return `
        <div class="dec-card" style="border-top: 2.5px solid ${m.color};">
          <div class="dec-head">
            <strong style="color:${m.color}">${escapeHtml(m.label)} <span style="font-weight:400; color:var(--muted);">(${escapeHtml(d.role)})</span></strong>
            ${badges}
          </div>
          <div class="dec-params mono">
            vel ${escapeHtml(d.decision.velocity_adjustment)} · ${escapeHtml(d.decision.articulation)} · oct ${escapeHtml(d.decision.octave_shift)}
          </div>
          <div class="dec-reason">${escapeHtml(d.decision.reasoning)}</div>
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
      const rem = n.remaining_measures ? ` <span class="pill brass">${escapeHtml(n.remaining_measures)} bar(s)</span>` : "";
      return `
        <div class="${cls}">
          <div style="font-weight:700; margin-bottom:2px;">
            ${escapeHtml(String(n.norm_type || "").toUpperCase())} · ${escapeHtml(n.norm_id)} (${escapeHtml(n.role)}) ${rem}
          </div>
          <div style="color:var(--ink-soft);">${escapeHtml(n.description)}</div>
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
        <strong>Measure ${escapeHtml(h.measure)} · ${escapeHtml(AGENT_META[h.agent]?.label || h.agent)}</strong>:
        <span class="mono">${escapeHtml(h.original_note)} → ${escapeHtml(h.corrected_note)}</span>
        <div style="color:var(--ink-soft); font-size:0.75rem; margin-top:2px;">${escapeHtml(h.reason)}</div>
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
        tag = `<span class="pill slate">Compensating ${escapeHtml(who)}</span>`;
      } else if (ev.harmony_corrected) {
        tag = `<span class="pill green">HarmonyGuardian Fix</span>`;
      } else if (ev.is_ornament) {
        tag = `<span class="pill brass">Cadenza Ornament</span>`;
      }
      return `
        <tr>
          <td>${(ev.timestamp_ms / 1000).toFixed(3)} s</td>
          <td>Ch ${escapeHtml(ev.channel)}</td>
          <td style="color:${meta.color}; font-weight:700;">${escapeHtml(meta.label)}</td>
          <td>${escapeHtml(ev.note_name)}</td>
          <td>${escapeHtml(ev.velocity)}</td>
          <td>${tag}</td>
        </tr>
      `;
    })
    .join("");
}

/* ==================== 60FPS CONCERT STAGE & PIANO ROLL ==================== */
function spawnAcousticRipple(agent) {
  if (!el.stageRipplesLayer) return;
  const pos = STAGE_POS[agent];
  if (!pos) return;
  const compHelpers = new Set(Object.values(state.compensationMap || {}));
  const isComp = compHelpers.has(agent);
  const strokeCol = isComp ? "#60a5fa" : (STAGE_BADGE_COLORS[agent] || "#f6c46a");

  const ring = document.createElementNS(SVG_NS, "ellipse");
  ring.setAttribute("class", "stage-ripple");
  ring.setAttribute("cx", String(pos.x));
  ring.setAttribute("cy", String(pos.y + 18));
  ring.setAttribute("rx", "40");
  ring.setAttribute("ry", "15");
  ring.setAttribute("fill", "none");
  ring.setAttribute("stroke", strokeCol);
  ring.setAttribute("stroke-width", isComp ? "2.2" : "1.6");
  el.stageRipplesLayer.appendChild(ring);
  setTimeout(() => ring.remove(), 1650);
}

function spawnFloatingNote(agent) {
  const pos = STAGE_POS[agent];
  if (!pos) return;
  const glyph = Math.random() > 0.45 ? "♪" : "♫";
  const node = document.createElementNS(SVG_NS, "text");
  node.textContent = glyph;
  node.setAttribute("font-size", String(13 + Math.round(Math.random() * 5)));
  node.setAttribute("font-weight", "700");
  node.setAttribute("fill", STAGE_BADGE_COLORS[agent] || "#f6c46a");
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

  // MaestroAgent 4/4 conducting baton pattern (freezes immediately when Maestro is unwell, while instruments halt one by one!)
  if (state.maestroFaulted) {
    el.maestroBatonStick.setAttribute("x2", "18");
    el.maestroBatonStick.setAttribute("y2", "-6");
    el.maestroBatonTip.setAttribute("cx", "18");
    el.maestroBatonTip.setAttribute("cy", "-6");
  } else {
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
  }

  // Detect live sounding agents at exact AudioContext time
  const activeVel = { violin_1: 0, violin_2: 0, piano: 0, cello: 0 };
  for (const ev of playingBundle.events) {
    if (
      elapsedMs >= ev.timestamp_ms &&
      elapsedMs <= ev.end_timestamp_ms &&
      !audio.mutedAgents.has(ev.agent) &&
      !state.maestroHaltedAgents.has(ev.agent)
    ) {
      activeVel[ev.agent] = Math.max(activeVel[ev.agent], ev.velocity);
    }
  }

  const nowPerf = performance.now();
  const dtSec = state.lastFramePerf > 0 ? Math.min(0.1, (nowPerf - state.lastFramePerf) / 1000.0) : 0.016;
  state.lastFramePerf = nowPerf;
  // Continuous phase integration prevents bow teleport/jitter when BPM changes ([SYNC-07])
  state.bowPhase += dtSec * Math.PI * (playingBundle.bpm / 60.0);
  const bowWave = Math.sin(state.bowPhase);

  for (const id of INSTRUMENTS) {
    const vel = activeVel[id];
    const isSilent = state.faultedAgents.has(id) || state.maestroHaltedAgents.has(id);
    const glow = document.getElementById(`glow-${id}`);
    if (glow) {
      const targetOpacity = isSilent ? 0.04 : vel > 0 ? 0.34 + (vel / 127) * 0.56 : 0.16;
      glow.setAttribute("opacity", targetOpacity.toFixed(2));
    }

    if (id === "violin_1" || id === "violin_2" || id === "cello") {
      const bow = document.getElementById(`bow-${id}`);
      if (bow) {
        const amp = !isSilent && vel > 0 ? (id === "cello" ? 13 : 10) : 0;
        const dx = bowWave * amp * (id === "violin_2" ? -1 : 1);
        bow.setAttribute("transform", `translate(${dx.toFixed(1)}, 0)`);
      }
    }

    if (id === "piano" && el.pianoKeyGlow) {
      el.pianoKeyGlow.setAttribute("opacity", !isSilent && vel > 0 ? "0.75" : "0");
    }

    if (!isSilent && vel > 0 && nowPerf - state.lastNoteSpawnByAgent[id] > 820 + Math.random() * 500) {
      state.lastNoteSpawnByAgent[id] = nowPerf;
      spawnFloatingNote(id);
      spawnAcousticRipple(id);
    }
  }
}

function findPlayingBundleByAudioClock(elapsedMs) {
  // Lock active visual bundle directly to hardware DAC clock elapsedMs ([SYNC-07])
  for (const b of state.bundles.values()) {
    const start = b.measure_start_offset_ms;
    const end = start + b.measure_duration_ms;
    if (elapsedMs >= start && elapsedMs < end) {
      return b;
    }
  }
  return state.bundles.get(state.playingMeasure);
}

function renderFrame() {
  requestAnimationFrame(renderFrame);
  const elapsedMs = state.running && !state.paused && audio.isPlaying ? audio.getElapsedMs() : 0;
  const playingBundle = findPlayingBundleByAudioClock(elapsedMs);

  animateConcertStage(elapsedMs, playingBundle);
  drawPianoRoll(elapsedMs);

  if (!state.running || state.paused || !audio.isPlaying || !playingBundle) return;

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

  const registerGuides = [
    { midi: 84, label: "C6" },
    { midi: 72, label: "C5" },
    { midi: 60, label: "C4" },
    { midi: 48, label: "C3" },
    { midi: 36, label: "C2" },
  ];
  ctx.strokeStyle = "rgba(110, 102, 88, 0.16)";
  ctx.lineWidth = 1;
  for (const g of registerGuides) {
    const y = midiToY(g.midi);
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
        ctx.save();
        ctx.shadowColor = fillCol;
        ctx.shadowBlur = 9;
        ctx.fillStyle = fillCol;
        ctx.beginPath();
        ctx.roundRect(x, y, w, 9, 4);
        ctx.fill();
        ctx.restore();
        ctx.strokeStyle = "#1e1c19";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      } else if (ev.compensated) {
        ctx.strokeStyle = "#dc2626";
        ctx.lineWidth = 2.2;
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

  const phGrad = ctx.createLinearGradient(playheadX - 24, 0, playheadX + 6, 0);
  phGrad.addColorStop(0, "rgba(139, 38, 53, 0)");
  phGrad.addColorStop(1, "rgba(139, 38, 53, 0.14)");
  ctx.fillStyle = phGrad;
  ctx.fillRect(playheadX - 24, 0, 24, H);

  ctx.strokeStyle = "#8b2635";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(playheadX, 0);
  ctx.lineTo(playheadX, H);
  ctx.stroke();

  ctx.font = "700 10.5px -apple-system, sans-serif";
  ctx.fillStyle = "#8b2635";
  ctx.textAlign = "right";
  ctx.fillText("LIVE AUDIO (N)", playheadX - 10, H - 6);
  ctx.fillStyle = "#2563eb";
  ctx.textAlign = "left";
  ctx.fillText("LOOK-AHEAD BUFFER (N+1) →", playheadX + 10, H - 6);

  // Subtle left-edge pitch-register gutter (C6..C2)
  ctx.fillStyle = "rgba(251, 248, 241, 0.88)";
  ctx.fillRect(0, 0, 28, H);
  ctx.strokeStyle = "rgba(110, 102, 88, 0.18)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(28, 0);
  ctx.lineTo(28, H);
  ctx.stroke();
  ctx.font = "600 9.5px ui-monospace, Menlo, monospace";
  ctx.fillStyle = "rgba(92, 83, 70, 0.72)";
  ctx.textAlign = "center";
  for (const g of registerGuides) {
    const y = midiToY(g.midi);
    ctx.fillText(g.label, 14, y + 3);
  }
  ctx.textAlign = "left";

  ctx.restore();
}

/* ==================== USER CONTROLS ==================== */
function updatePlayButton() {
  updatePerformingBodyClass();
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
  if (state.clientRole === "spectator") return;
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
  if (state.clientRole === "spectator") return;
  sendWs({ action: "heal_all" });
});

if (el.chkUseOllama) {
  el.chkUseOllama.addEventListener("change", () => {
    if (state.clientRole === "spectator") return;
    sendWs({
      action: "set_ollama",
      use_ollama: el.chkUseOllama.checked,
      ollama_model: el.ollamaModelSelect ? el.ollamaModelSelect.value : "qwen2.5:3b",
    });
  });
}

if (el.ollamaModelSelect) {
  el.ollamaModelSelect.addEventListener("change", () => {
    if (state.clientRole === "spectator") return;
    sendWs({
      action: "set_ollama",
      use_ollama: el.chkUseOllama ? el.chkUseOllama.checked : false,
      ollama_model: el.ollamaModelSelect.value,
    });
  });
}

if (el.btnSyncAction) {
  el.btnSyncAction.addEventListener("click", async () => {
    await audio.ensureContext();
    const mode = el.syncActionBanner?.dataset.mode;
    if (mode === "resume") {
      if (state.clientRole === "spectator") return;
      sendWs({ action: "resume" });
    } else if (mode === "repair_quorum") {
      if (state.clientRole === "spectator") return;
      sendWs({ action: "heal_all" });
    } else if (mode === "recover_maestro") {
      if (state.clientRole === "spectator") return;
      sendWs({ action: "maestro_fault", enabled: false });
    } else {
      sendWs({ action: "request_sync" });
    }
  });
}

// Detect AudioContext suspension (OS sleep / device interruption) -> auto-pause cleanly ([SYNC-04])
audio.onContextStateChange = (ctxState) => {
  if (state.running && !state.paused && ctxState !== "running" && state.clientRole === "controller") {
    sendWs({ action: "pause", reason: `Browser AudioContext changed to "${ctxState}" — paused safely.` });
  }
};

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
    if (state.clientRole === "spectator") return;
    const dir = btn.getAttribute("data-directive");
    if (dir !== "cadenza_toggle") {
      state.pendingDirective = dir;
      state.pendingDirectiveSetMeasure = state.playingMeasure || 1;
      const curBundle = state.bundles.get(state.playingMeasure);
      const liveDir = resolveActiveDirective(curBundle);
      if (state.running && dir === liveDir) {
        state.pendingDirective = null;
      }
      syncDirectiveButtons(liveDir);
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
