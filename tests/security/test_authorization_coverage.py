"""tests/security/test_authorization_coverage.py — permanent authorization
regression guard.

CONTEXT: a prior security audit found several service methods that
mutated privileged state while accepting an `actor_username`-shaped
first argument but performing NO permission check at all
(FineService.mark_paid, HumanReviewService.escalate,
IAGService.revoke_jit_grant, IAGService.deactivate_break_glass,
AuthorizationService.assign_role, AuthenticationService.change_password /
enable_mfa / disable_mfa / create_admin). All of these gaps have since
been fixed. create_admin was the trickiest: it has a genuine bootstrap
requirement (the very first admin account cannot be authorized by
anyone, since no one with CAN_MANAGE_USERS exists yet), resolved via a
narrow, behaviorally-verified bootstrap condition (see
`test_create_admin_bootstrap_is_genuinely_bootstrap_only` below) rather
than a blanket exemption.

WHAT THIS TEST DOES
--------------------
It walks every `.py` file in `radar_sistemi/app/services/` (so newly-added
service files are covered automatically, with no test edit required), finds
every method shaped like `def foo(self, <actor-param>, ...)`, and requires
each one to be in exactly one of three buckets:

  1. DECORATED    — wrapped in `@require_permission(...)` (checked via the
                     `required_permission` attribute the decorator sets).
  2. MANUAL-CHECK  — the method body itself calls `check_permission(` (used
                     by AuthorizationService's own methods, which cannot use
                     the decorator on themselves, and by the self-service
                     methods in AuthenticationService that allow
                     `actor_username == target` OR a permission check).
  3. ALLOW-LISTED  — an explicit, individually-justified entry in
                     `_JUSTIFIED_EXEMPTIONS` below. Every exemption below was
                     produced by reading the method's body and callers, not
                     by assumption — see the inline reasoning for each.

Anything that falls into NONE of these buckets fails the test. That is the
whole point: a future developer who adds
`def approve_something(self, actor_username, ...)` to any service class
without either decorating it or adding a *reviewed* exemption will break this
test, the same way the four originally-audited gaps should have been caught
before they shipped.

DESIGN NOTES / WHY THESE HEURISTICS
------------------------------------
- Only `services/` is scanned. RBAC is a service-layer concern by this
  project's own architecture (`docs/architecture.md`) — repositories are
  intentionally not RBAC-aware, so scanning them would produce noise, not
  signal.
- Candidate parameter names are `actor_username`, `username`, `actor` — the
  three names actually used across this codebase for "who is calling."
  `target_username` is deliberately excluded: in this codebase it is always
  the SECOND identity parameter (e.g. `grant_jit_access(actor_username,
  target_username, ...)`), never the first, so it never signals "who is
  performing the action."
- Private methods (leading `_`) are excluded — they are only reachable
  through an already-public (and therefore already-scanned) method on the
  same class.
- Read-only prefixes (`get_`, `list_`, `has_`, `is_`, `count_`, `find_`,
  `verify_`) are excluded — a getter or a validity check does not mutate
  privileged state by itself. If this list ever produces a false negative
  (a "getter" that secretly mutates something sensitive), that is a code
  smell in the method's naming, not just a gap in this test — worth fixing
  the name, not just the guard.
"""
import ast
import importlib
import os

import pytest

SERVICES_DIR = os.path.join("radar_sistemi", "app", "services")
SERVICES_PACKAGE = "radar_sistemi.app.services"

ACTOR_PARAM_NAMES = {"actor_username", "username", "actor"}
READ_ONLY_PREFIXES = ("get_", "list_", "has_", "is_", "count_", "find_", "verify_")

# Every entry here was individually verified against the actual method body
# and its current callers — this is NOT a blanket "trust me" list. Format:
# (ClassName, method_name): "justification".
_JUSTIFIED_EXEMPTIONS = {
    ("AuditService", "log"):
        "Foundational audit-logging primitive called by every other service, "
        "INCLUDING to log permission-DENIAL events themselves. Gating it "
        "behind a permission check would be circular (you would need a "
        "permission check to log the fact that a permission check failed) "
        "and could suppress security-relevant log entries. Authorization "
        "for what gets logged belongs to the CALLER, not to the sink.",

    ("AuthorizationService", "check_permission"):
        "This method IS the permission-enforcement primitive itself — it "
        "answers 'does this actor have this permission', it does not mutate "
        "any privileged state. Every DECORATED and MANUAL-CHECK method in "
        "this codebase ultimately calls into this one.",

    ("AuthenticationService", "login"):
        "The authentication entry point itself. By definition this runs "
        "BEFORE any session or permission exists — requiring a permission "
        "check to log in would be circular.",

    ("AuthenticationService", "send_otp_challenge"):
        "Part of the SMS/Email OTP flow, which this codebase's own "
        "docstring explicitly documents as an illustrative, NOT-yet-wired-"
        "to-session-issuance alternate channel (verified: `login()` uses "
        "TOTP via `verify_totp`, not this method or its `verify_` "
        "counterpart; grep confirms no code path consumes "
        "`verify_otp_challenge`'s return value to grant a session). "
        "RECOMMENDATION (tracked, not yet done): bind this to the caller's "
        "identity once it is actually wired into a real login flow, since "
        "at that point it becomes pre-session and the same reasoning as "
        "`login` applies — but rate-limiting/anti-enumeration would also "
        "need review at that time.",

    ("IAGService", "start_pam_session"):
        "Self-directed only: creates a PAM session row for the CALLER's own "
        "privileged work session (no separate target-account parameter, no "
        "privilege granted/revoked for anyone). Equivalent in risk profile "
        "to a shift clock-in, not to a grant/revoke operation.",

    ("IAGService", "end_pam_session"):
        "Same reasoning as start_pam_session — self-directed, no target "
        "account, no privilege change.",

    ("OperationsCommandService", "start_shift"):
        "Self-directed shift clock-in: no target-account parameter, no "
        "privilege granted or revoked for any account other than recording "
        "that the caller is now on shift.",

    ("OperationsCommandService", "end_shift"):
        "Same reasoning as start_shift — self-directed clock-out.",
}


def _iter_actor_shaped_methods():
    """AST-walk every service module and yield (ClassName, method_name,
    FunctionDef node) for every method shaped like `def foo(self, <actor
    param>, ...)`, excluding private methods and read-only-prefixed ones."""
    for fname in sorted(os.listdir(SERVICES_DIR)):
        if not fname.endswith(".py"):
            continue
        path = os.path.join(SERVICES_DIR, fname)
        src = open(path, encoding="utf-8").read()
        tree = ast.parse(src, filename=fname)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for item in node.body:
                if not isinstance(item, ast.FunctionDef):
                    continue
                if item.name.startswith("_"):
                    continue
                if item.name.startswith(READ_ONLY_PREFIXES):
                    continue
                args = item.args.args
                if len(args) < 2 or args[0].arg != "self":
                    continue
                if args[1].arg not in ACTOR_PARAM_NAMES:
                    continue
                yield fname, node.name, item.name, item


def _is_manually_permission_checked(func_node: ast.FunctionDef) -> bool:
    """True if the method BODY (not its own `def ...` signature line, which
    would trivially self-match for a method literally named
    `check_permission`) contains a call to `check_permission(`."""
    body_src = "\n".join(ast.unparse(stmt) for stmt in func_node.body)
    return "check_permission(" in body_src


def _is_decorated_with_require_permission(cls: type, method_name: str) -> bool:
    method = getattr(cls, method_name, None)
    if method is None:
        return False
    return hasattr(method, "required_permission")


def _classify_all():
    """Returns list of (fname, cls_name, method_name, bucket) for every
    candidate method, where bucket in {"decorated", "manual-check",
    "allow-listed", "UNGUARDED"}."""
    results = []
    for fname, cls_name, method_name, func_node in _iter_actor_shaped_methods():
        module_stem = fname[:-3]
        module = importlib.import_module(f"{SERVICES_PACKAGE}.{module_stem}")
        cls = getattr(module, cls_name)

        if _is_decorated_with_require_permission(cls, method_name):
            bucket = "decorated"
        elif _is_manually_permission_checked(func_node):
            bucket = "manual-check"
        elif (cls_name, method_name) in _JUSTIFIED_EXEMPTIONS:
            bucket = "allow-listed"
        else:
            bucket = "UNGUARDED"
        results.append((fname, cls_name, method_name, bucket))
    return results


def test_no_unguarded_actor_shaped_service_methods():
    """THE regression guard. Fails with a precise, actionable message if any
    service method that looks like a privileged, actor-driven state change
    has no permission protection and no reviewed exemption."""
    results = _classify_all()
    unguarded = [(f, c, m) for f, c, m, bucket in results if bucket == "UNGUARDED"]
    assert not unguarded, (
        "\n\nThe following service method(s) accept an actor-shaped first "
        "argument (actor_username/username/actor) but have NEITHER a "
        "@require_permission decorator, NOR a manual check_permission(...) "
        "call in their body, NOR a reviewed entry in "
        "_JUSTIFIED_EXEMPTIONS in this test file:\n\n"
        + "\n".join(f"  - {c}.{m}  (in {f})" for f, c, m in unguarded)
        + "\n\nFix this by either:\n"
        "  1. Adding @require_permission(\"CAN_...\") above the method "
        "(preferred for anything that isn't self-service), or\n"
        "  2. Adding an explicit, individually-justified entry to "
        "_JUSTIFIED_EXEMPTIONS in this file — a one-line 'seems fine' is "
        "NOT sufficient justification; explain why this specific method "
        "does not need gating, the way every existing entry does.\n"
    )


def test_justified_exemptions_list_has_no_stale_entries():
    """Guards the guard: if a method is removed, renamed, or becomes
    decorated, its exemption entry should be removed too — otherwise the
    exemption list quietly accumulates entries that no longer correspond to
    anything, hiding the fact that the codebase changed under it."""
    results = _classify_all()
    still_relevant = {
        (c, m) for f, c, m, bucket in results if bucket in ("allow-listed",)
    }
    stale = set(_JUSTIFIED_EXEMPTIONS.keys()) - still_relevant
    assert not stale, (
        f"\n\nStale entries in _JUSTIFIED_EXEMPTIONS no longer correspond to "
        f"an unguarded candidate method (they may have been decorated, "
        f"renamed, or removed) — please delete them: {sorted(stale)}\n"
    )


def test_create_admin_is_manually_permission_checked_not_allowlisted():
    """Phase 2, STEP 1 (Option 1) resolution check: `create_admin` must be
    classified as MANUAL-CHECK (a real, reviewed `check_permission(...)` call
    reachable in its body), NOT as an ALLOW-LISTED/UNGUARDED exemption. If a
    future change makes this fall back to being unguarded or silently
    allow-listed, this test — together with
    `test_no_unguarded_actor_shaped_service_methods` — will catch it."""
    results = _classify_all()
    matches = [b for f, c, m, b in results if c == "AuthenticationService" and m == "create_admin"]
    assert matches == ["manual-check"], (
        f"create_admin's classification changed to {matches!r} — expected "
        f"['manual-check']. A textual check_permission(...) match is NOT, by "
        f"itself, proof the check is genuinely reachable and bootstrap-only — "
        f"see test_create_admin_bootstrap_is_genuinely_bootstrap_only for the "
        f"live behavioral proof of that."
    )


def test_create_admin_bootstrap_is_genuinely_bootstrap_only(request):
    """LIVE behavioral proof (not just AST/textual inspection) that
    create_admin's bootstrap exception is narrowly scoped to the TRUE
    first-run condition, per Phase 2 STEP 1 requirement #6: 'The guard must
    verify that the exception is genuinely bootstrap-only.' A textual
    check_permission(...) match in the source (see the MANUAL-CHECK bucket)
    cannot, by itself, prove the check is reachable and correctly gated —
    only running the real code against a real (fresh, isolated :memory:)
    container can. This test would fail if a future change widened the
    bootstrap condition (e.g. 'first N admins' instead of 'zero admins') or
    made it apply after the first admin already exists."""
    from radar_sistemi.app.composition_root import build_container
    from radar_sistemi.app.exceptions import PermissionDeniedException

    # 1) Fresh container: HEÇ bir admin yoxdur -> bootstrap actor=None ilə İŞLƏMƏLİDİR.
    fresh = build_container()
    request.addfinalizer(fresh.db.close)
    fresh.authorization_service.seed_defaults()
    assert fresh.admin_repository.count() == 0
    fresh.authentication_service.create_admin(None, "bootstrap.one", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    assert fresh.admin_repository.count() == 1

    # 2) EYNİ konteynerdə, İKİNCİ bir hesab artıq HEÇ bir aktyor olmadan
    #    yaradıla BİLMƏMƏLİDİR — bootstrap pəncərəsi bağlanıb, elə bircə
    #    hesab yarandıqdan DƏRHAL sonra (kiçik/gecikmə şərti YOXDUR).
    with pytest.raises(PermissionDeniedException):
        fresh.authentication_service.create_admin(None, "second.one", "Str0ng!Passw0rd#2026")
    assert fresh.admin_repository.count() == 1  # dəyişməz qaldı

    # 3) Bootstrap-dan sonra HEÇ bir rol (SuperAdmin daxil) actor=None ilə
    #    yaradıla BİLMƏZ — bootstrap sadəcə "ilk admin ROLE=None olanda"
    #    işləyən dar bir hal DEYİL, ÜMUMİYYƏTLƏ count()==0 şərtinə bağlıdır.
    with pytest.raises(PermissionDeniedException):
        fresh.authentication_service.create_admin(None, "third.one", "Str0ng!Passw0rd#2026", role="ReadOnly")

    # 4) Fərqli, TAMAMİLƏ TƏZƏ bir konteynerdə (əvvəlkindən TƏCRİD OLUNMUŞ)
    #    bootstrap YENİDƏN mümkün olmalıdır — bu, "count()==0" şərtinin
    #    qlobal/statik bir bayraq DEYİL, HƏR konteynerin ÖZ DB vəziyyətinə
    #    əsaslandığını sübut edir (məs. testlər arasında sızma yoxdur).
    other = build_container()
    request.addfinalizer(other.db.close)
    other.authorization_service.seed_defaults()
    assert other.admin_repository.count() == 0
    other.authentication_service.create_admin(None, "bootstrap.two", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    assert other.admin_repository.count() == 1


@pytest.mark.parametrize(
    "cls_name,method_name",
    sorted(_JUSTIFIED_EXEMPTIONS.keys()),
)
def test_every_exemption_has_a_real_justification(cls_name, method_name):
    """No empty or placeholder justifications allowed."""
    justification = _JUSTIFIED_EXEMPTIONS[(cls_name, method_name)]
    assert len(justification) >= 40, (
        f"Justification for {cls_name}.{method_name} is too short to be a "
        f"real justification — this list is not meant to be a rubber stamp."
    )
