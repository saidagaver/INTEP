"""
app/security/abac.py — v5.2 (VOLUME IV §21.5): Attribute-Based Access
Control (ABAC), a SECOND decision layer added ON TOP OF RBAC.

RBAC answers "does this role have this permission?"; ABAC makes a MORE
FINE-GRAINED decision by taking into account ADDITIONAL context
attributes (region, shift, device origin, security posture). For
example: "a Regional Administrator can ONLY modify radars in their OWN
region" CANNOT be EXPRESSED with RBAC (the role is the same, the
difference is in the ATTRIBUTE) — that is why ABAC is needed.

This is NOT a FULL "policy engine" (Rego/OPA) — it is simple, readable
Python rules (`Policy` functions). If scale grows, migration to an
external engine like OPA/Cedar is possible (the interface — `evaluate()`
— DOES NOT CHANGE).
"""
from dataclasses import dataclass
from typing import Callable, List, Optional

from ..exceptions import AuthorizationException


@dataclass(frozen=True)
class AccessContext:
    """ALL attributes needed for the decision — unlike RBAC, it answers
    not ONLY 'who' but also 'UNDER WHAT CONDITIONS'."""
    username: str
    role: Optional[str] = None
    region: Optional[str] = None
    resource_region: Optional[str] = None
    on_shift: bool = True
    device_trusted: bool = True
    security_posture: str = "NORMAL"   # 'NORMAL' | 'ELEVATED' | 'LOCKDOWN'


class ABACDeniedException(AuthorizationException):
    default_error_code = "ABAC_POLICY_DENIED"


PolicyFunc = Callable[[AccessContext], Optional[str]]


def region_match_policy(ctx: AccessContext) -> Optional[str]:
    """If a region is set, the USER AND the RESOURCE must be in the same
    region (global roles like SuperAdmin/Auditor are EXEMPT from this
    check — the caller must filter them out before passing them to
    `evaluate()`)."""
    if ctx.resource_region and ctx.region and ctx.resource_region != ctx.region:
        return f"istifadəçi regionu ({ctx.region}) resurs regionu ({ctx.resource_region}) ilə uyğun deyil"
    return None


def shift_policy(ctx: AccessContext) -> Optional[str]:
    """Operational actions can be performed ONLY by a user who is
    currently on shift (related to §17 Shift Management)."""
    if not ctx.on_shift:
        return "istifadəçi hazırda növbədə deyil"
    return None


def device_trust_policy(ctx: AccessContext) -> Optional[str]:
    if not ctx.device_trusted:
        return "cihaz etibarlı (trusted) siyahıda deyil"
    return None


def lockdown_policy(ctx: AccessContext) -> Optional[str]:
    """If the system is in 'LOCKDOWN' mode (cyber threat/emergency),
    ONLY a Security Administrator can perform operations."""
    if ctx.security_posture == "LOCKDOWN" and ctx.role != "Security Administrator":
        return "sistem LOCKDOWN rejimindədir — yalnız Security Administrator əməliyyat apara bilər"
    return None


DEFAULT_POLICIES: List[PolicyFunc] = [region_match_policy, shift_policy, device_trust_policy, lockdown_policy]


def evaluate(ctx: AccessContext, policies: Optional[List[PolicyFunc]] = None) -> None:
    """CHECKS all rules — if any one of them returns a REASON,
    `ABACDeniedException` is raised. If no rule objects, access is
    GRANTED (granting by default is RBAC's job — ABAC only imposes
    ADDITIONAL RESTRICTIONS, it does not grant additional PERMISSION)."""
    for policy in (policies if policies is not None else DEFAULT_POLICIES):
        reason = policy(ctx)
        if reason:
            raise ABACDeniedException(f"ABAC siyasəti rədd etdi ({ctx.username}): {reason}")
