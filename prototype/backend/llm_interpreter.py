from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import random
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from .models import AgentDecisionDetail
from .moise_org import AGENT_DISPLAY_NAMES


@dataclass
class LLMValidationResult:
    decision: Optional[AgentDecisionDetail]
    source: str  # "ollama" | "ollama_sanitized" | "ollama_rejected"
    violations: List[str]


class LLMOutputValidator:
    """Centralized validator and two-stage sanitizer/rejector for raw Ollama JSON responses ([A1-c])."""

    ALLOWED_ARTICULATIONS = frozenset({
        "legato",
        "legato_vibrato",
        "dolce_legato",
        "cantabile_expressive",
        "staccato",
        "marcato",
        "baroque_arpeggio",
        "arpeggiated_bow",
        "legato_safe",
        "soft_arpeggio",
    })
    ALLOWED_ORNAMENTATIONS = frozenset({
        "none",
        "passing_tone_on_beat_4",
        "baroque_trill_beat_2",
    })
    VELOCITY_PATTERN = re.compile(r"^[+-]?\d{1,2}$")
    MIN_VELOCITY = -30
    MAX_VELOCITY = 35
    MAX_REASONING_LEN = 220

    @classmethod
    def validate_and_sanitize_decision(
        cls,
        raw_data: Any,
        *,
        velocity_obligation: int = 0,
        can_ornament: bool = False,
    ) -> LLMValidationResult:
        if not isinstance(raw_data, dict):
            return LLMValidationResult(
                decision=None,
                source="ollama_rejected",
                violations=["payload_not_dict"],
            )

        violations: List[str] = []

        # 1. articulation whitelist
        art_raw = raw_data.get("articulation")
        if isinstance(art_raw, str) and art_raw.strip().lower() in cls.ALLOWED_ARTICULATIONS:
            articulation = art_raw.strip().lower()
        else:
            articulation = "legato"
            violations.append("articulation")

        # 2. ornamentation whitelist + Moise+ cadenza permission guard
        orn_raw = raw_data.get("ornamentation")
        orn_str = orn_raw.strip().lower() if isinstance(orn_raw, str) else ""
        if orn_str not in cls.ALLOWED_ORNAMENTATIONS:
            ornamentation = "none"
            violations.append("ornamentation")
        elif not can_ornament and orn_str != "none":
            ornamentation = "none"
            violations.append("ornamentation")
        else:
            ornamentation = orn_str

        # 3. velocity_adjustment strict regex & [-30, +35] range
        vel_raw = raw_data.get("velocity_adjustment")
        vel_str: Optional[str] = None
        if isinstance(vel_raw, str):
            vel_str = vel_raw.strip()
        elif isinstance(vel_raw, int) and not isinstance(vel_raw, bool):
            vel_str = str(vel_raw)

        if vel_str is not None and cls.VELOCITY_PATTERN.fullmatch(vel_str):
            vel_int = int(vel_str)
            if cls.MIN_VELOCITY <= vel_int <= cls.MAX_VELOCITY:
                velocity_adjustment = f"+{vel_int}" if vel_int >= 0 else str(vel_int)
            else:
                obl = max(cls.MIN_VELOCITY, min(cls.MAX_VELOCITY, int(velocity_obligation)))
                velocity_adjustment = f"+{obl}" if obl >= 0 else str(obl)
                violations.append("velocity_adjustment")
        else:
            obl = max(cls.MIN_VELOCITY, min(cls.MAX_VELOCITY, int(velocity_obligation)))
            velocity_adjustment = f"+{obl}" if obl >= 0 else str(obl)
            violations.append("velocity_adjustment")

        # 4. octave_shift safe int & [-1, 1] clamp
        oct_raw = raw_data.get("octave_shift")
        octave_shift = 0
        if oct_raw is None or isinstance(oct_raw, bool):
            violations.append("octave_shift")
        elif isinstance(oct_raw, int):
            if oct_raw < -1 or oct_raw > 1:
                octave_shift = max(-1, min(1, oct_raw))
                violations.append("octave_shift")
            else:
                octave_shift = oct_raw
        elif isinstance(oct_raw, str) and re.fullmatch(r"[+-]?\d+", oct_raw.strip()):
            oct_int = int(oct_raw.strip())
            if oct_int < -1 or oct_int > 1:
                octave_shift = max(-1, min(1, oct_int))
                violations.append("octave_shift")
            else:
                octave_shift = oct_int
        else:
            octave_shift = 0
            violations.append("octave_shift")

        # 5. reasoning normalization (does not count toward the 2-field musical corruption limit)
        raw_reason = raw_data.get("reasoning")
        if isinstance(raw_reason, str) and raw_reason.strip():
            reasoning = raw_reason.strip()
        else:
            reasoning = "Ollama LLM interpretation applied."
        if len(reasoning) > cls.MAX_REASONING_LEN:
            reasoning = reasoning[: cls.MAX_REASONING_LEN - 3].rstrip() + "..."

        # Two-stage rejection policy
        if len(violations) >= 2:
            return LLMValidationResult(
                decision=None,
                source="ollama_rejected",
                violations=violations,
            )

        if len(violations) == 1:
            tag = f" [Sanitized: {violations[0]}]"
            max_prefix = cls.MAX_REASONING_LEN - len(tag)
            if len(reasoning) > max_prefix:
                reasoning = reasoning[: max(0, max_prefix - 3)].rstrip() + "..."
            reasoning = f"{reasoning}{tag}"
            return LLMValidationResult(
                decision=AgentDecisionDetail(
                    velocity_adjustment=velocity_adjustment,
                    articulation=articulation,
                    octave_shift=octave_shift,
                    ornamentation=ornamentation,
                    reasoning=reasoning,
                ),
                source="ollama_sanitized",
                violations=violations,
            )

        return LLMValidationResult(
            decision=AgentDecisionDetail(
                velocity_adjustment=velocity_adjustment,
                articulation=articulation,
                octave_shift=octave_shift,
                ornamentation=ornamentation,
                reasoning=reasoning,
            ),
            source="ollama",
            violations=[],
        )


validate_and_sanitize_decision = LLMOutputValidator.validate_and_sanitize_decision


class LLMInterpreter:
    """
    Layer 2: Cognitive Interpretation & Reasoning Service (Constrained Interpretation).
    Supports optional local Ollama API or configurable async latency simulation for live sync stress tests.
    """

    def __init__(
        self,
        ollama_url: str = "http://localhost:11434/api/generate",
        ollama_model: str = "qwen2.5:3b",
        random_seed: Optional[int] = None,
    ) -> None:
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.use_ollama: bool = True
        self.simulated_latency_ms: int = 320
        self.latency_jitter_ms: int = 110
        self.random_seed: Optional[int] = random_seed
        self._rng = random.Random(random_seed)
        self._http_client: Optional[httpx.AsyncClient] = None
        self.last_ollama_ok: Optional[bool] = None
        self.last_ollama_error: Optional[str] = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=6)
            )
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def configure(
        self,
        simulated_latency_ms: Optional[int] = None,
        use_ollama: Optional[bool] = None,
        ollama_model: Optional[str] = None,
        random_seed: Optional[int] = None,
    ) -> None:
        if simulated_latency_ms is not None:
            self.simulated_latency_ms = max(40, min(4000, int(simulated_latency_ms)))
        if use_ollama is not None:
            self.use_ollama = bool(use_ollama)
            if not self.use_ollama:
                self.last_ollama_ok = None
                self.last_ollama_error = None
        if ollama_model:
            self.ollama_model = ollama_model.strip()
        if random_seed is not None:
            self.random_seed = random_seed
            self._rng = random.Random(random_seed)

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
        timeout_sec: Optional[float] = None,
    ) -> Tuple[AgentDecisionDetail, str]:
        ollama_failed = False
        if self.use_ollama:
            try:
                effective_timeout = max(0.25, timeout_sec if timeout_sec is not None else 2.2)
                validation = await self._query_ollama(
                    agent=agent,
                    role=role,
                    measure=measure,
                    harmonic_context=harmonic_context,
                    conductor_directive=conductor_directive,
                    acoustic_feedback=acoustic_feedback,
                    velocity_obligation=velocity_obligation,
                    can_ornament=can_ornament,
                    compensating_targets=compensating_targets,
                    timeout_sec=effective_timeout,
                )
                if validation.source in ("ollama", "ollama_sanitized") and validation.decision is not None:
                    self.last_ollama_ok = True
                    self.last_ollama_error = None
                    return validation.decision, validation.source

                # 2+ invalid fields or non-dict JSON -> deterministic constrained fallback tagged ollama_rejected
                self.last_ollama_ok = True
                self.last_ollama_error = f"Rejected invalid fields: {', '.join(validation.violations)}"
                fallback = self._constrained_reasoning(
                    agent=agent,
                    measure=measure,
                    harmonic_context=harmonic_context,
                    conductor_mood=conductor_mood,
                    acoustic_feedback=acoustic_feedback,
                    velocity_obligation=velocity_obligation,
                    can_ornament=can_ornament,
                    compensating_targets=compensating_targets,
                    rng=self._rng,
                )
                fallback.reasoning = (
                    f"{fallback.reasoning} [LLMOutputValidator rejected: {', '.join(validation.violations)}]"
                )
                return fallback, "ollama_rejected"
            except Exception as exc:
                self.last_ollama_ok = False
                self.last_ollama_error = str(exc)[:140]
                ollama_failed = True

        # Skip simulated sleep when falling back immediately from a failed Ollama call!
        if not ollama_failed:
            jitter = self._rng.uniform(-self.latency_jitter_ms, self.latency_jitter_ms)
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
            rng=self._rng,
        )
        return decision, ("ollama_fallback" if ollama_failed else "constrained_ai")

    async def _query_ollama(
        self,
        agent: str,
        role: str,
        measure: int,
        harmonic_context: str,
        conductor_directive: str,
        acoustic_feedback: Dict[str, int],
        velocity_obligation: int,
        can_ornament: bool,
        compensating_targets: List[str],
        timeout_sec: float = 2.2,
    ) -> LLMValidationResult:
        obl_str = (
            f"+{velocity_obligation} minimum (Moise+ crescendo obligation)"
            if velocity_obligation > 0
            else (
                f"{velocity_obligation} maximum (Moise+ diminuendo obligation)"
                if velocity_obligation < 0
                else "none"
            )
        )
        prompt = (
            "You are an autonomous classical orchestra BDI musician agent. Return ONLY valid JSON.\n"
            f"Agent: {AGENT_DISPLAY_NAMES.get(agent, agent)}, Role: {role}, Measure: {measure}, Harmony: {harmonic_context}\n"
            f"MaestroAgent Directive: {conductor_directive}\n"
            f"Moise+ Velocity Obligation: {obl_str}\n"
            f"AcousticSpaceArtifact Feedback: {json.dumps(acoustic_feedback)}\n"
            f"Cadenza Permission: {can_ornament}, Compensation Targets: {compensating_targets}\n"
            'JSON schema: {"velocity_adjustment": "+8", "articulation": "legato_vibrato", '
            '"octave_shift": 0, "ornamentation": "none", "reasoning": "Concise English reasoning"}'
        )
        client = self._get_http_client()
        resp = await client.post(
            self.ollama_url,
            json={"model": self.ollama_model, "prompt": prompt, "stream": False, "format": "json"},
            timeout=timeout_sec,
        )
        resp.raise_for_status()
        parsed = json.loads(resp.json().get("response", "{}"))
        return LLMOutputValidator.validate_and_sanitize_decision(
            parsed,
            velocity_obligation=velocity_obligation,
            can_ornament=can_ornament,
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
        rng: Optional[random.Random] = None,
    ) -> AgentDecisionDetail:
        _rng = rng if rng is not None else random
        piano_vol = acoustic_feedback.get("piano", 68)
        v1_vol = acoustic_feedback.get("violin_1", 76)

        vel_delta = velocity_obligation
        articulation = "legato"
        octave_shift = 0
        ornamentation = "none"
        reasons: List[str] = []

        if compensating_targets:
            # Keep compensation boost single-sourced (compensated notes receive +8 in MusicianAgent; +2 gentle base lift)
            vel_delta += 2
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
                vel_delta += _rng.choice([-2, 0, 2, 4])
                articulation = "legato_vibrato"
                reasons.append(f"Shaping baroque phrasing smoothly across {harmonic_context}.")

        elif agent == "violin_2":
            if v1_vol == 0:
                vel_delta += 8
                articulation = "legato_vibrato"
                reasons.append("Violin1Agent is silent; bringing the canonic counter-melody slightly forward.")
            else:
                vel_delta += _rng.choice([-2, 0, 3])
                articulation = "legato"
                reasons.append("Balancing canonic imitation cleanly behind Violin1Agent.")

        elif agent == "cello":
            if conductor_mood == "dramatic":
                vel_delta += 6
                articulation = "marcato_bow"
                reasons.append("Reinforcing the Canon in D ground bass with marcato bow articulation.")
            else:
                vel_delta += _rng.choice([-2, 0, 2])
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
                vel_delta += _rng.choice([-2, 0, 3])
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
