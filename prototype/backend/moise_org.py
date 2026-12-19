from __future__ import annotations

from typing import Dict, List, Optional, Set
from .models import ActiveNormState

AGENT_DISPLAY_NAMES: Dict[str, str] = {
    "maestro": "MaestroAgent",
    "violin_1": "Violin1Agent",
    "violin_2": "Violin2Agent",
    "piano": "PianoAgent",
    "cello": "CelloAgent",
}

# Compensation priority order when an instrument agent falls silent.
# Covers 100% (10/10) of all single-fault (4) and double-fault (6) scenarios.
# Under 3+ faults, healthy < MIN_ENSEMBLE_QUORUM (2) -> MaestroAgent enters HOLD/STANDBY ([SYNC-06 / 9-A]).
COMPENSATION_PRIORITY: Dict[str, List[str]] = {
    "violin_1": ["piano", "violin_2"],
    "violin_2": ["piano", "violin_1"],
    "cello": ["piano", "violin_2"],
    "piano": ["cello", "violin_2"],
}


class MoiseOrganization:
    """
    Moise+ Organizational Runtime (strictly aligned 1-to-1 with jacamo/src/org/orchestra-os.xml — [ORG-01 / 2-A]).
    Manages roles, groups, obligations, permissions, gradual dynamic ramps with plateau ([ORG-03 / 3-B]),
    persistent dramatic mood ([ORG-04 / 4-A]), and ensemble quorum = 2 ([SYNC-06 / 9-A]).
    """

    ROLES: Dict[str, str] = {
        "maestro": "Conductor",
        "violin_1": "Concertmaster",
        "violin_2": "CanonLeader",
        "piano": "SectionLeader",
        "cello": "Instrumentalist",
    }

    GROUPS: Dict[str, str] = {
        "maestro": "OrchestraGroup",
        "violin_1": "StringsGroup",
        "violin_2": "StringsGroup",
        "cello": "StringsGroup",
        "piano": "HarmonyKeysGroup",
    }

    VALID_INSTRUMENTS: Set[str] = {"violin_1", "violin_2", "piano", "cello"}
    DYNAMIC_OBLIGATION_MEASURES: int = 2
    MIN_ENSEMBLE_QUORUM: int = 2
    CRESCENDO_TARGET: int = 16
    DIMINUENDO_TARGET: int = -14

    def __init__(self) -> None:
        self.crisis_active: bool = False
        self.crisis_started_measure: Optional[int] = None
        self.crescendo_start_measure: Optional[int] = None
        self.crescendo_until_measure: Optional[int] = None
        self.diminuendo_start_measure: Optional[int] = None
        self.diminuendo_until_measure: Optional[int] = None
        self.dynamic_ramp_from: int = 0
        self.dynamic_plateau: int = 0  # Stays on reached forte (+16) or piano (-14) plateau ([ORG-03 / 3-B])
        self.dynamic_plateau_source: Optional[str] = None  # "auto" (score M8) | "manual" (user click)
        self.pending_ramp_source: Optional[str] = None
        self.persistent_mood: Optional[str] = None  # "dramatic" stays active until Normal ([ORG-04 / 4-A])
        self.manual_cadenza: bool = False
        self.forced_directive: Optional[str] = None
        self.faulted_agents: Set[str] = set()
        self.maestro_faulted: bool = False
        self.compensation_map: Dict[str, str] = {}

    def reset(self) -> None:
        self.crisis_active = False
        self.crisis_started_measure = None
        self.crescendo_start_measure = None
        self.crescendo_until_measure = None
        self.diminuendo_start_measure = None
        self.diminuendo_until_measure = None
        self.dynamic_ramp_from = 0
        self.dynamic_plateau = 0
        self.dynamic_plateau_source = None
        self.pending_ramp_source = None
        self.persistent_mood = None
        self.manual_cadenza = False
        self.forced_directive = None
        self.faulted_agents.clear()
        self.maestro_faulted = False
        self.compensation_map.clear()

    def inject_fault(self, agent: str) -> None:
        if agent in self.VALID_INSTRUMENTS:
            self.faulted_agents.add(agent)

    def heal_fault(self, agent: str) -> None:
        self.faulted_agents.discard(agent)

    def resolve_compensation_plan(self, silent_agents: Set[str]) -> Dict[str, str]:
        healthy = self.VALID_INSTRUMENTS - silent_agents
        if len(healthy) < self.MIN_ENSEMBLE_QUORUM:
            self.compensation_map = {}
            return {}
        plan: Dict[str, str] = {}
        for missing in sorted(silent_agents):
            for candidate in COMPENSATION_PRIORITY.get(missing, []):
                if candidate in healthy:
                    plan[missing] = candidate
                    break
        self.compensation_map = plan
        return plan

    def get_compensation_targets_for(self, agent: str) -> List[str]:
        return [missing for missing, helper in self.compensation_map.items() if helper == agent]

    def clear_directives(self) -> None:
        self.crescendo_start_measure = None
        self.crescendo_until_measure = None
        self.diminuendo_start_measure = None
        self.diminuendo_until_measure = None
        self.dynamic_ramp_from = 0
        self.dynamic_plateau = 0
        self.dynamic_plateau_source = None
        self.pending_ramp_source = None
        self.persistent_mood = None
        self.manual_cadenza = False
        self.forced_directive = "normal"

    def maybe_reset_auto_plateau(self, measure: int) -> bool:
        """
        Resets an automatic score-triggered dynamic plateau (from Measure 8 transition) at the start
        of a new 16-measure Canon cycle (M17, M33, ...) while preserving user-clicked manual plateaus.
        """
        cycle_m = ((measure - 1) % 16) + 1
        if measure > 1 and cycle_m == 1 and self.dynamic_plateau != 0 and self.dynamic_plateau_source == "auto":
            self.dynamic_plateau = 0
            self.dynamic_plateau_source = None
            return True
        return False

    def trigger_crescendo(self, current_measure: int, auto: bool = False) -> None:
        self.dynamic_ramp_from = self.dynamic_plateau
        self.crescendo_start_measure = current_measure
        self.crescendo_until_measure = current_measure + (self.DYNAMIC_OBLIGATION_MEASURES - 1)
        self.diminuendo_start_measure = None
        self.diminuendo_until_measure = None
        self.pending_ramp_source = "auto" if auto else "manual"
        self.persistent_mood = None
        if not auto:
            self.forced_directive = "crescendo"

    def trigger_diminuendo(self, current_measure: int, auto: bool = False) -> None:
        self.dynamic_ramp_from = self.dynamic_plateau
        self.diminuendo_start_measure = current_measure
        self.diminuendo_until_measure = current_measure + (self.DYNAMIC_OBLIGATION_MEASURES - 1)
        self.crescendo_start_measure = None
        self.crescendo_until_measure = None
        self.pending_ramp_source = "auto" if auto else "manual"
        self.persistent_mood = None
        if not auto:
            self.forced_directive = "diminuendo"

    def trigger_dramatic(self) -> None:
        # Persistent mood until Normal or another directive is selected ([ORG-04 / 4-A])
        self.persistent_mood = "dramatic"
        self.forced_directive = "dramatic"

    def trigger_cadenza(self, enabled: bool) -> None:
        self.manual_cadenza = enabled

    def can_ornament(self, agent: str, is_cadenza: bool) -> bool:
        role = self.ROLES.get(agent, "Instrumentalist")
        return (is_cadenza or self.manual_cadenza) and role in ("Concertmaster", "Soloist")

    def _sync_completed_ramps(self, measure: int) -> None:
        """Commits completed 2-bar crescendo/diminuendo ramp into the new persistent dynamic plateau (3-B)."""
        if self.crescendo_until_measure is not None and measure > self.crescendo_until_measure:
            self.dynamic_plateau = self.CRESCENDO_TARGET
            self.dynamic_plateau_source = self.pending_ramp_source or "manual"
            self.pending_ramp_source = None
            self.crescendo_start_measure = None
            self.crescendo_until_measure = None
        if self.diminuendo_until_measure is not None and measure > self.diminuendo_until_measure:
            self.dynamic_plateau = self.DIMINUENDO_TARGET
            self.dynamic_plateau_source = self.pending_ramp_source or "manual"
            self.pending_ramp_source = None
            self.diminuendo_start_measure = None
            self.diminuendo_until_measure = None

    def get_velocity_obligation(self, measure: int) -> int:
        """Returns the target velocity obligation for the measure (or active dynamic plateau after ramp finishes)."""
        self._sync_completed_ramps(measure)
        if self.crescendo_until_measure is not None and measure <= self.crescendo_until_measure:
            return self.CRESCENDO_TARGET
        if self.diminuendo_until_measure is not None and measure <= self.diminuendo_until_measure:
            return self.DIMINUENDO_TARGET
        return self.dynamic_plateau

    def get_velocity_obligation_at_beat(self, measure: int, beat: float) -> int:
        """
        Gradual beat-by-beat dynamic ramp across the 2-measure window (8 beats), then holds the new
        dynamic plateau (+16 forte or -14 piano) per classical notation ([ORG-03 / 3-B]).
        """
        self._sync_completed_ramps(measure)
        total_beats = float(self.DYNAMIC_OBLIGATION_MEASURES * 4)

        if (
            self.crescendo_start_measure is not None
            and self.crescendo_until_measure is not None
            and self.crescendo_start_measure <= measure <= self.crescendo_until_measure
        ):
            elapsed_beats = ((measure - self.crescendo_start_measure) * 4.0) + max(0.0, beat) + 1.0
            progress = max(0.0, min(1.0, elapsed_beats / total_beats))
            return int(round(self.dynamic_ramp_from + (self.CRESCENDO_TARGET - self.dynamic_ramp_from) * progress))

        if (
            self.diminuendo_start_measure is not None
            and self.diminuendo_until_measure is not None
            and self.diminuendo_start_measure <= measure <= self.diminuendo_until_measure
        ):
            elapsed_beats = ((measure - self.diminuendo_start_measure) * 4.0) + max(0.0, beat) + 1.0
            progress = max(0.0, min(1.0, elapsed_beats / total_beats))
            return int(round(self.dynamic_ramp_from + (self.DIMINUENDO_TARGET - self.dynamic_ramp_from) * progress))

        return self.dynamic_plateau

    def evaluate_norms(self, measure: int, is_cadenza: bool, quorum_hold: bool = False) -> List[ActiveNormState]:
        self._sync_completed_ramps(measure)
        norms: List[ActiveNormState] = [
            ActiveNormState(
                norm_id="n_sync_all",
                norm_type="obligation",
                role="Musician",
                target_agents=["maestro", "violin_1", "violin_2", "piano", "cello"],
                description="sync_tempo (m_sync): All BDI agents must buffer Measure N+1 before the Look-Ahead deadline.",
                active=True,
            )
        ]

        if self.crescendo_until_measure is not None and measure <= self.crescendo_until_measure:
            rem = self.crescendo_until_measure - measure + 1
            norms.append(
                ActiveNormState(
                    norm_id="n_crescendo_obey",
                    norm_type="obligation",
                    role="Musician",
                    target_agents=["violin_1", "violin_2", "piano", "cello"],
                    description="Obligation (m_dynamics): crescendo — ramp velocity gradually to +16 over 2 measures and hold forte plateau.",
                    remaining_measures=rem,
                    active=True,
                )
            )
        elif self.diminuendo_until_measure is not None and measure <= self.diminuendo_until_measure:
            rem = self.diminuendo_until_measure - measure + 1
            norms.append(
                ActiveNormState(
                    norm_id="n_diminuendo_obey",
                    norm_type="obligation",
                    role="Musician",
                    target_agents=["violin_1", "violin_2", "piano", "cello"],
                    description="Obligation (m_dynamics): diminuendo — taper velocity smoothly to -14 over 2 measures and hold piano plateau.",
                    remaining_measures=rem,
                    active=True,
                )
            )
        elif self.dynamic_plateau != 0:
            label = "forte (+16)" if self.dynamic_plateau > 0 else "piano (-14)"
            norms.append(
                ActiveNormState(
                    norm_id="n_crescendo_obey" if self.dynamic_plateau > 0 else "n_diminuendo_obey",
                    norm_type="obligation",
                    role="Musician",
                    target_agents=["violin_1", "violin_2", "piano", "cello"],
                    description=f"Dynamic plateau active ({label}) until MaestroAgent issues Normal or opposite dynamic.",
                    active=True,
                )
            )

        if self.maestro_faulted:
            norms.append(
                ActiveNormState(
                    norm_id="n_maestro_hold",
                    norm_type="obligation",
                    role="Conductor",
                    target_agents=["maestro"],
                    description="MAESTRO HOLD: MaestroAgent is unwell (stomach ache) — orchestra and measures frozen until Conductor recovers.",
                    active=True,
                )
            )

        if self.crisis_active or quorum_hold:
            if quorum_hold:
                targets = ["maestro"]
                desc = f"QUORUM HOLD (healthy < {self.MIN_ENSEMBLE_QUORUM}): MaestroAgent paused performance until at least {self.MIN_ENSEMBLE_QUORUM} musicians recover."
            elif self.compensation_map:
                pairs = [
                    f"{AGENT_DISPLAY_NAMES.get(helper, helper)} covers {AGENT_DISPLAY_NAMES.get(missing, missing)}"
                    for missing, helper in self.compensation_map.items()
                ]
                targets = sorted(set(self.compensation_map.values()) | {"maestro"})
                desc = "compensate_failure (m_crisis): " + "; ".join(pairs) + "."
            else:
                targets = ["maestro"]
                desc = "compensate_failure: MaestroAgent holding ensemble on standby."
            norms.append(
                ActiveNormState(
                    norm_id="n_crisis_recover",
                    norm_type="obligation",
                    role="SectionLeader + Conductor",
                    target_agents=targets,
                    description=desc,
                    active=True,
                )
            )

        if is_cadenza or self.manual_cadenza:
            norms.append(
                ActiveNormState(
                    norm_id="n_cadenza_perm",
                    norm_type="permission",
                    role="Concertmaster",
                    target_agents=["violin_1"],
                    description="Permission (m_cadenza): Only Concertmaster (Violin1Agent) is permitted to add ornamentations.",
                    active=True,
                )
            )

        return norms
