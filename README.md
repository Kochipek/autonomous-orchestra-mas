# Autonomous Classical Music Orchestra — Multi-Agent Live Sync Prototype (`v1.3.0`)

**JaCaMo 1.3.1 JVM (Jason · CArtAgO · Moise+) + Python FastAPI + Real Ollama LLM + Web Audio Offline Acoustic Engine**

An interactive prototype of a three-layer, dual-mode Multi-Agent System (MAS) classical chamber orchestra performing **Pachelbel's *Canon in D***, demonstrating **Measure-Batched Look-Ahead Buffering**, **Option B Event-Driven Pre-emptive Re-Buffering + 0 ms Fault Mute**, **Moise+ organizational norms**, **FastTheory HarmonyGuardian dissonance validation**, **Ensemble Quorum = 2 HOLD/STANDBY**, and **28 bundled offline FluidR3_GM acoustic multisamples**.

---

## Quick Start (OS-Independent: Windows / Linux / macOS)

```bash
pip install -r requirements.txt
python run_orchestra.py
```

`run_orchestra.py` automatically checks for Java 17+, downloads the JaCaMo 1.3.1 runtime into `.jacamo_runtime/` if missing, compiles the 6 Java artifact/internal-action classes, and launches both **FastAPI (`http://127.0.0.1:8000`)** and the **live JaCaMo 1.3.1 JVM**.

- Open **http://127.0.0.1:8000** in your browser and click **Start**.
- Strict academic mode (fail instead of falling back to Python MAS if JVM is unavailable):
  ```bash
  python run_orchestra.py --require-jacamo
  ```
- Run the automated test suite (`20 tests`):
  ```bash
  pytest -v tests/test_orchestra_core.py
  ```

---

## Architecture & Live Synchronization (`v1.3.0`)

1. **Organizational & BDI Agent Layer (`jacamo/` & Python fallback `prototype/backend/agents.py`):**
   - `MaestroAgent` (`Conductor · OrchestraGroup`)
   - `Violin1Agent` (`Concertmaster · StringsGroup · MIDI Ch 1`)
   - `Violin2Agent` (`CanonLeader · StringsGroup · MIDI Ch 3`)
   - `PianoAgent` (`SectionLeader · HarmonyKeysGroup · MIDI Ch 0`)
   - `CelloAgent` (`Instrumentalist · StringsGroup · MIDI Ch 2`)
   - Each musician `.asl` defines role-specific BDI compensation strategies (`!select_bdi_comp_strategy`), live Moise+ role verification (`play(Ag, concertmaster, _)`), and non-blocking `suspendIntention()` internal actions (`consult_llm.java`, `submit_decision.java`).
2. **CArtAgO Environment Artifacts (`jacamo/src/env/orchestra/env/` & `prototype/backend/artifacts.py`):**
   - `MetronomeArtifact` — Master BPM, cumulative absolute timestamps, HTTP/1.1 long-poll with `boot_id` restart recovery
   - `SheetMusicArtifact` — Measure-indexed *Canon in D* score, chords, cadenza windows, and part metadata
   - `AcousticSpaceArtifact` — Shared concert hall velocity memory, live string-snap detection (`sync_live_levels`), and stigmergic recovery handoff (`ready_agents`)
3. **Moise+ Organization (`jacamo/src/org/orchestra-os.xml` ↔ `prototype/backend/moise_org.py`):**
   - 1-to-1 aligned `Obligation` (`n_sync_all`, 2-bar gradual `n_crescendo_obey` / `n_diminuendo_obey` with classical dynamic plateaus, `n_crisis_recover`) and `Permission` (`n_cadenza_perm` for `Concertmaster`).
4. **LLM Interpretation, Theory & Look-Ahead Scheduling (`prototype/backend/`):**
   - **Real Ollama LLM Mode** enabled by default (`qwen2.5:3b` / `llama3.2:3b`, toggleable live in UI) with shared `httpx.AsyncClient` pooling and zero-LLM `< 1 ms` `DeadlineGuard` fallback.
   - **HarmonyGuardian (`FastTheory ChordSnap`)** validates every note in `< 0.2 ms` against minor-second (`m2`) clashes, out-of-key pitches, and strong-beat ornaments.
   - **Measure-Batched Look-Ahead + Option B Pre-emptive Re-Buffer:** While Measure `N` plays on the browser DAC clock, Measure `N+1` is pre-computed in parallel. On a mid-measure fault/repair with `>= 750 ms` remaining, Measure `N+1` is speculatively invalidated and re-buffered in-place (`rebuffered: true`) while the faulted channel mutes at `0 ms`.
   - **Ensemble Quorum = 2 (`Maestro HOLD / STANDBY`):** Under 3+ simultaneous faults (`healthy < 2`), measures freeze cleanly until at least 2 musicians recover, then clocks re-anchor automatically.
   - **Hybrid `SessionHub`:** Isolated per-tab sessions in Python mode; single `Controller` + live `Spectator` tabs with mid-stream `session_sync` in JaCaMo JVM mode.
5. **Real-Time Audio & Illustrated Concert Stage (`prototype/frontend/`):**
   - 28 bundled MIT-licensed **FluidR3_GM** offline MP3 samples (`~684 KB`, zero CDN dependency) with loudness matching, persistent 4-channel `GainNode + StereoPannerNode` buses (`0 ms` instant Mute & FaultMute), surgical `cancelMeasure()`, and client-side EWMA drift auto-resync.
