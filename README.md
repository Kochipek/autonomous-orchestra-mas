# Autonomous Classical Music Orchestra — Multi-Agent Live Sync Prototype

**JaCaMo (Jason · CArtAgO · Moise+) + Python FastAPI + Web Audio API + Cognitive LLM Layer**

An interactive prototype of a three-layer Multi-Agent System (MAS) classical chamber orchestra performing **Pachelbel's *Canon in D***, demonstrating **Look-Ahead Measure Buffering**, **Timestamped MIDI Priority Queue synchronization**, **Moise+ organizational norms**, **HarmonyGuardian dissonance validation**, and **multi-instrument autonomous crisis compensation**.

---

## Quick Start

```bash
pip install -r requirements.txt
python3 -m uvicorn prototype.backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://127.0.0.1:8000** in your browser and click **Start**.

---

## Architecture & Live Synchronization

1. **BDI Musician Agents (`prototype/backend/agents.py` & `jacamo/src/agt/`):**
   - `MaestroAgent` (`Conductor · OrchestraGroup`)
   - `Violin1Agent` (`Concertmaster · StringsGroup · MIDI Ch 1`)
   - `Violin2Agent` (`SectionLeader · StringsGroup · MIDI Ch 3`)
   - `PianoAgent` (`SectionLeader · HarmonyKeysGroup · MIDI Ch 0`)
   - `CelloAgent` (`Instrumentalist · StringsGroup · MIDI Ch 2`)
2. **CArtAgO Environment Artifacts (`prototype/backend/artifacts.py` & `jacamo/src/env/`):**
   - `MetronomeArtifact` — Master BPM & cumulative measure clock
   - `SheetMusicArtifact` — Measure-indexed *Canon in D* score & chord progression
   - `AcousticSpaceArtifact` — Shared concert hall velocity memory for peer awareness & fault detection
3. **Moise+ Organization (`prototype/backend/moise_org.py` & `jacamo/src/org/orchestra-os.xml`):**
   - Enforces `Obligation` norms (`n_sync_all`, `n_crescendo_obey`, `n_crisis_recover: compensate_failure`) and `Permission` norms (`n_cadenza_perm` for `Concertmaster`).
4. **Look-Ahead Measure Buffering (`prototype/backend/sync_scheduler.py` + `prototype/frontend/audio_engine.js`):**
   - While `WebAudioEngine` plays **Measure `N`** locked to `AudioContext.currentTime`, all 5 BDI agents compute **Measure `N+1`** in parallel and push timestamped MIDI events into a Python `heapq` `PriorityQueue`.
   - `DeadlineGuard` automatically falls back to safe base score notes if `LLMInterpreter` latency exceeds the measure's look-ahead deadline.
5. **Multi-Instrument Fault Injection & Autonomous Compensation:**
   - Any instrument (`Violin1Agent`, `Violin2Agent`, `PianoAgent`, `CelloAgent`) can be faulted directly on the illustrated concert stage or mixer panel; healthy peers automatically take over missing voices while `MaestroAgent` balances tempo.
