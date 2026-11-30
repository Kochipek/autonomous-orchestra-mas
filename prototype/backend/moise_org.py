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

# Compensation priority order when an instrument agent falls silent
COMPENSATION_PRIORITY: Dict[str, List[str]] = {
    "violin_1": ["piano", "violin_2"],
    "violin_2": ["piano", "violin_1"],
    "cello": ["piano", "violin_2"],
    "piano": ["cello", "violin_2"],
}


class MoiseOrganization:
    """
    Moise+ Organizational Runtime (orchestra-os.xml).
    Manages roles, groups, obligations, permissions, and multi-agent compensate_failure plans.
    """

    ROLES: Dict[str, str] = {
        "maestro": "Conductor",
        "violin_1": "Concertmaster",
        "violin_2": "SectionLeader",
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

    def __init__(self) -> None:
        self.crisis_active: bool = False
        self.crisis_started_measure: Optional[int] = None
        self.crescendo_until_measure: Optional[int] = None
        self.diminuendo_until_measure: Optional[int] = None
        self.manual_cadenza: bool = False
        self.forced_directive: Optional[str] = None
        self.faulted_agents: Set[str] = set()
        self.compensation_map: Dict[str, str] = {}

    def reset(self) -> None:
        self.crisis_active = False
        self.crisis_started_measure = None
        self.crescendo_until_measure = None
        self.diminuendo_until_measure = None
        self.manual_cadenza = False
        self.forced_directive = None
        self.faulted_agents.clear()
        self.compensation_map.clear()

    def inject_fault(self, agent: str) -> None:
        if agent in self.VALID_INSTRUMENTS:
            self.faulted_agents.add(agent)

    def heal_fault(self, agent: str) -> None:
        self.faulted_agents.discard(agent)

    def resolve_compensation_plan(self, silent_agents: Set[str]) -> Dict[str, str]:
        healthy = self.VALID_INSTRUMENTS - silent_agents - self.faulted_agents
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
        self.crescendo_until_measure = None
        self.diminuendo_until_measure = None
        self.manual_cadenza = False
        self.forced_directive = "normal"

    def trigger_crescendo(self, current_measure: int) -> None:
        self.crescendo_until_measure = current_measure + 2
        self.diminuendo_until_measure = None
        self.forced_directive = "crescendo"

    def trigger_diminuendo(self, current_measure: int) -> None:
        self.diminuendo_until_measure = current_measure + 2
        self.crescendo_until_measure = None
        self.forced_directive = "diminuendo"

    def trigger_dramatic(self) -> None:
        self.forced_directive = "dramatic"

    def trigger_cadenza(self, enabled: bool) -> None:
        self.manual_cadenza = enabled

    def can_ornament(self, agent: str, is_cadenza: bool) -> bool:
        role = self.ROLES.get(agent, "Instrumentalist")
        return (is_cadenza or self.manual_cadenza) and role in ("Concertmaster", "Soloist")

    def get_velocity_obligation(self, measure: int) -> int:
        if self.crescendo_until_measure is not None and measure <= self.crescendo_until_measure:
            return 16
        if self.diminuendo_until_measure is not None and measure <= self.diminuendo_until_measure:
            return -14
        return 0

    def evaluate_norms(self, measure: int, is_cadenza: bool) -> List[ActiveNormState]:
        norms: List[ActiveNormState] = [
            ActiveNormState(
                norm_id="n_sync_all",
                norm_type="obligation",
                role="Musician",
                target_agents=["maestro", "violin_1", "violin_2", "piano", "cello"],
                description="sync_tempo: All BDI agents must buffer Measure N+1 before the Look-Ahead deadline.",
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
                    description="Obligation: dynamic_directive(crescendo) — increase velocity by >= +15 within 2 measures.",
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
                    description="Obligation: dynamic_directive(diminuendo) — reduce dynamics smoothly across 2 measures.",
                    remaining_measures=rem,
                    active=True,
                )
            )

        if self.crisis_active:
            if self.compensation_map:
                pairs = [
                    f"{AGENT_DISPLAY_NAMES.get(helper, helper)} covers {AGENT_DISPLAY_NAMES.get(missing, missing)}"
                    for missing, helper in self.compensation_map.items()
                ]
                targets = sorted(set(self.compensation_map.values()) | {"maestro"})
                desc = "compensate_failure active: " + "; ".join(pairs) + "."
            else:
                targets = ["maestro"]
                desc = "compensate_failure: No healthy instrument agents remain; MaestroAgent holds orchestra on standby."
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
                    description="Permission (Cadenza): Only Concertmaster (Violin1Agent) is permitted to add ornamentations.",
                    active=True,
                )
            )

        return norms
