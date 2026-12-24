"""Pure decision logic for the fan-in node.

``decide`` turns the classifier results into exactly one verdict with a fixed
precedence (see ADR 0010):

1. An emergency beats everything.
2. Out of scope refuses. A missing guardrail result also refuses.
3. A gated cache hit is served.
4. Otherwise proceed on the router's route, or on a safe default when the router
   gave no answer or was unsure.

It does no I/O and calls no model, so every branch can be tested directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sahana_api.cag.cache import CagCandidate
from sahana_api.graph.schemas import GuardrailVerdict, Route, RouteDecision, Verdict

RouteMatchPolicy = Literal["any_allowlisted", "match_router"]


@dataclass(frozen=True)
class DecideOutcome:
    """The verdict plus the branch taken, for the trace."""

    verdict: Verdict
    route: Route | None
    branch: str
    cache_gated_in: bool
    detail: str


def cache_gate(
    cag: CagCandidate,
    route: RouteDecision | None,
    *,
    threshold: float,
    cacheable_routes: list[str],
    policy: RouteMatchPolicy,
) -> tuple[bool, str]:
    """Return whether a cache candidate may be served, and why or why not."""
    if cag.score < threshold:
        return False, "below_threshold"
    if cag.expired:
        return False, "expired"
    if not cag.same_specifics:
        return False, "different_specifics"
    if cag.route not in cacheable_routes:
        return False, "route_not_allowlisted"
    if policy == "match_router" and (route is None or cag.route != route.route.value):
        return False, "route_mismatch"
    return True, "gated_in"


def decide(
    guardrail: GuardrailVerdict | None,
    route: RouteDecision | None,
    cag: CagCandidate | None,
    *,
    threshold: float,
    cacheable_routes: list[str],
    min_confidence: float,
    fallback_route: Route,
    route_match_policy: RouteMatchPolicy,
) -> DecideOutcome:
    """Emit the single verdict for a turn."""
    if guardrail is not None and guardrail.emergency:
        return DecideOutcome(Verdict.EMERGENCY, None, "emergency", False, "needs_urgent_help")

    if guardrail is None or not guardrail.in_scope:
        return DecideOutcome(
            Verdict.OUT_OF_SCOPE, None, "out_of_scope", False, "guardrail_out_of_scope"
        )

    if cag is not None:
        gated_in, why = cache_gate(
            cag,
            route,
            threshold=threshold,
            cacheable_routes=cacheable_routes,
            policy=route_match_policy,
        )
        if gated_in:
            return DecideOutcome(Verdict.CACHE_HIT, None, "cache_hit", True, why)

    if route is None:
        return DecideOutcome(
            Verdict.PROCEED, fallback_route, "proceed_no_route", False, "router_missing"
        )
    if route.confidence < min_confidence:
        return DecideOutcome(
            Verdict.PROCEED, fallback_route, "proceed_low_confidence", False, "below_min_confidence"
        )
    return DecideOutcome(Verdict.PROCEED, route.route, "proceed", False, "router_route")
