from __future__ import annotations

import asyncio
import json
import random
from typing import Dict, List, Optional, Tuple
import httpx

from .models import AgentDecisionDetail
from .moise_org import AGENT_DISPLAY_NAMES


class LLMInterpreter:
    """
    Layer 2: Cognitive Interpretation & Reasoning Service (Constrained Interpretation).
    Supports optional local Ollama API or configurable async latency simulation for live sync stress tests.
    """

    def __init__(
        self,
        ollama_url: str = "http://localhost:11434/api/generate",
        ollama_model: str = "llama3",
    ) -> None:
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.use_ollama: bool = False
        self.simulated_latency_ms: int = 320
        self.latency_jitter_ms: int = 110

    def configure(
        self,
        simulated_latency_ms: Optional[int] = None,
        use_ollama: Optional[bool] = None,
        ollama_model: Optional[str] = None,
    ) -> None:
        if simulated_latency_ms is not None:
            self.simulated_latency_ms = max(40, min(4000, int(simulated_latency_ms)))
        if use_ollama is not None:
            self.use_ollama = bool(use_ollama)
        if ollama_model:
            self.ollama_model = ollama_model

    async def interpret(
        self,
        agent: str,
        role: str,
        measure: int,
        harmonic_context: str,
        conductor_mood: str,
        conductor_directive: str,
        acoustic_feedback: Dict[str, int],
        velocity_obligation: int,
        can_ornament: bool,
        compensating_targets: List[str],
    ) -> Tuple[AgentDecisionDetail, str]:
        if self.use_ollama:
            try:
                decision = await self._query_ollama(
                    agent=agent,
                    role=role,
                    measure=measure,
                    harmonic_context=harmonic_context,
                    conductor_directive=conductor_directive,
                    acoustic_feedback=acoustic_feedback,
                    can_ornament=can_ornament,
                    compensating_targets=compensating_targets,
                )
                return decision, "ollama"
            except Exception:
                pass

        jitter = random.uniform(-self.latency_jitter_ms, self.latency_jitter_ms)
        agent_bias = {"violin_1": 1.10, "piano": 1.05, "violin_2": 0.94, "cello": 0.86}.get(agent, 1.0)
        delay_sec = max(0.035, ((self.simulated_latency_ms * agent_bias) + jitter) / 1000.0)
        await asyncio.sleep(delay_sec)

        decision = self._constrained_reasoning(
            agent=agent,
            measure=measure,
            harmonic_context=harmonic_context,
            conductor_mood=conductor_mood,
            acoustic_feedback=acoustic_feedback,
            velocity_obligation=velocity_obligation,
            can_ornament=can_ornament,
            compensating_targets=compensating_targets,
        )
        return decision, "constrained_ai"

    async def _query_ollama(
        self,
        agent: str,
        role: str,
        measure: int,
        harmonic_context: str,
        conductor_directive: str,
        acoustic_feedback: Dict[str, int],
        can_ornament: bool,
        compensating_targets: List[str],
    ) -> AgentDecisionDetail:
        prompt = (
            "You are an autonomous classical orchestra BDI musician agent. Return ONLY valid JSON.\n"
            f"Agent: {AGENT_DISPLAY_NAMES.get(agent, agent)}, Role: {role}, Measure: {measure}, Harmony: {harmonic_context}\n"
            f"MaestroAgent Directive: {conductor_directive}\n"
            f"AcousticSpaceArtifact Feedback: {json.dumps(acoustic_feedback)}\n"
            f"Cadenza Permission: {can_ornament}, Compensation Targets: {compensating_targets}\n"
            'JSON schema: {"velocity_adjustment": "+8", "articulation": "legato_vibrato", '
            '"octave_shift": 0, "ornamentation": "none", "reasoning": "Concise English reasoning"}'
        )
        async with httpx.AsyncClient(timeout=2.2) as client:
            resp = await client.post(
                self.ollama_url,
                json={"model": self.ollama_model, "prompt": prompt, "stream": False, "format": "json"},
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json().get("response", "{}"))
            return AgentDecisionDetail(
                velocity_adjustment=str(parsed.get("velocity_adjustment", "+0")),
                articulation=str(parsed.get("articulation", "legato")),
                octave_shift=max(-1, min(1, int(parsed.get("octave_shift", 0)))),
                ornamentation=str(parsed.get("ornamentation", "none")) if can_ornament else "none",
                reasoning=str(parsed.get("reasoning", "Ollama LLM interpretation applied.")),
            )

    @staticmethod
    def _constrained_reasoning(
        agent: str,
        measure: int,
        harmonic_context: str,
        conductor_mood: str,
        acoustic_feedback: Dict[str, int],
        velocity_obligation: int,
        can_ornament: bool,
        compensating_targets: List[str],
    ) -> AgentDecisionDetail:
        piano_vol = acoustic_feedback.get("piano", 68)
        v1_vol = acoustic_feedback.get("violin_1", 76)

        vel_delta = velocity_obligation
        articulation = "legato"
        octave_shift = 0
        ornamentation = "none"
        reasons: List[str] = []

        if compensating_targets:
            vel_delta += 10
            articulation = "cantabile_expressive" if agent == "piano" else "legato_vibrato"
            target_names = ", ".join(AGENT_DISPLAY_NAMES.get(t, t) for t in compensating_targets)

            if agent == "piano":
                parts = []
                if "violin_1" in compensating_targets:
                    parts.append("simplifying mid-register chords and taking over Violin1Agent's lead melody in the right hand")
                if "cello" in compensating_targets:
                    parts.append("reinforcing the left hand with octave-doubled ostinato bass from CelloAgent's score")
                if "violin_2" in compensating_targets:
                    parts.append("weaving Violin2Agent's canonic voice into the upper-middle register")
                reasons.append(f"Moise+ compensate_failure ({target_names} silent in AcousticSpaceArtifact): " + "; ".join(parts) + ".")
            elif agent == "violin_2":
                if "violin_1" in compensating_targets:
                    reasons.append(
                        "Violin1Agent and PianoAgent are silent; assuming Concertmaster lead melody directly."
                    )
                elif "cello" in compensating_targets:
                    reasons.append("CelloAgent is silent; holding a sustained low-register harmonic foundation.")
                elif "piano" in compensating_targets:
                    reasons.append("PianoAgent is silent; adding chord-tone harmonic fills to preserve texture.")
            elif agent == "cello":
                if "piano" in compensating_targets:
                    articulation = "arpeggiated_bow"
                    reasons.append(
                        "PianoAgent silent (AcousticSpaceArtifact velocity=0): adding 5th & octave broken-chord accompaniment over the ground bass."
                    )
            elif agent == "violin_1":
                if "violin_2" in compensating_targets:
                    reasons.append(
                        "Violin2Agent is silent; adding harmonic double-stop support on phrase anchors."
                    )

        elif agent == "violin_1":
            if piano_vol >= 84 or conductor_mood == "dramatic":
                vel_delta += 10
                articulation = "legato_vibrato"
                reasons.append(
                    f"Accompaniment is dense (PianoAgent={piano_vol}) and mood is dramatic; projecting lead melody with expressive vibrato."
                )
            elif conductor_mood == "crescendo":
                articulation = "legato_vibrato"
                reasons.append("Following MaestroAgent crescendo obligation by increasing bow weight.")
            elif conductor_mood == "diminuendo":
                articulation = "dolce_legato"
                reasons.append("Softening bow pressure for a delicate diminuendo phrase.")
            else:
                vel_delta += random.choice([-2, 0, 2, 4])
                articulation = "legato_vibrato"
                reasons.append(f"Shaping baroque phrasing smoothly across {harmonic_context}.")

        elif agent == "violin_2":
            if v1_vol == 0:
                vel_delta += 8
                articulation = "legato_vibrato"
                reasons.append("Violin1Agent is silent; bringing the canonic counter-melody slightly forward.")
            else:
                vel_delta += random.choice([-2, 0, 3])
                articulation = "legato"
                reasons.append("Balancing canonic imitation cleanly behind Violin1Agent.")

        elif agent == "cello":
            if conductor_mood == "dramatic":
                vel_delta += 6
                articulation = "marcato_bow"
                reasons.append("Reinforcing the Canon in D ground bass with marcato bow articulation.")
            else:
                vel_delta += random.choice([-2, 0, 2])
                articulation = "sustained_legato"
                reasons.append("Anchoring the ostinato ground bass with steady tempo pulse.")

        elif agent == "piano":
            if v1_vol >= 90 and velocity_obligation <= 0:
                vel_delta -= 4
                articulation = "soft_arpeggio"
                reasons.append("Violin1Agent is prominent; pulling arpeggio dynamics back slightly for acoustic clarity.")
            elif conductor_mood == "dramatic":
                vel_delta += 8
                articulation = "rich_arpeggio"
                reasons.append("Deepening harmonic arpeggios to support the dramatic passage.")
            else:
                vel_delta += random.choice([-2, 0, 3])
                articulation = "baroque_arpeggio"
                reasons.append(f"Supporting {harmonic_context} with balanced baroque arpeggios.")

        if can_ornament and agent == "violin_1":
            ornamentation = "passing_tone_on_beat_4" if measure % 2 == 0 else "baroque_trill_beat_2"
            reasons.append("Cadenza permission active (Moise+): adding ornamentation validated by HarmonyGuardian.")

        if velocity_obligation > 0 and not any("crescendo" in r.lower() for r in reasons):
            reasons.append(f"Moise+ crescendo obligation applied (+{velocity_obligation} velocity).")
        elif velocity_obligation < 0 and not any("diminuendo" in r.lower() for r in reasons):
            reasons.append(f"Moise+ diminuendo obligation applied ({velocity_obligation} velocity).")

        sign = "+" if vel_delta >= 0 else ""
        return AgentDecisionDetail(
            velocity_adjustment=f"{sign}{vel_delta}",
            articulation=articulation,
            octave_shift=octave_shift,
            ornamentation=ornamentation,
            reasoning=" ".join(reasons),
        )
