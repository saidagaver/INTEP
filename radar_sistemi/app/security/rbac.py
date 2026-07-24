"""
app/security/rbac.py — v5 (Phase 2 §6): Authorization / Permission Engine.

In v4 (Phase 1), `rbac.has_permission()` EXISTED, BUT was NOT WIRED UP to
sensitive functions like `amend_law_article()` (this was explicitly noted
in the README). This module CLOSES THAT GAP: the `@require_permission
("CAN_EDIT_LAW")` decorator can now be added to ANY service method, and
the ROLE/PERMISSION is checked in the DB BEFORE the call — if there is no
permission, `PermissionDeniedException` (corresponding to HTTP 403) is
raised, and the function's BODY does NOT EVEN RUN.

USAGE RULE: the decorated method's SIGNATURE must be `(self,
actor_username, ...)`, AND `self.authorization_service` (an
`AuthorizationService` instance) must exist (provided via composition
root DI — see `app/composition_root.py`).
"""
from functools import wraps
from typing import Any, Callable, Protocol, TypeVar, cast

F = TypeVar("F", bound=Callable[..., Any])


class _PermissionGuarded(Protocol):
    """`tests/security/test_authorization_coverage.py` (the RBAC coverage
    regression guard) detects decoration via `hasattr(method,
    "required_permission")` — this Protocol makes that real runtime
    contract visible to mypy instead of leaving the decorated function
    typed as a bare `Callable` with no such attribute."""
    required_permission: str

    def __call__(self, *args: Any, **kwargs: Any) -> Any: ...


def require_permission(permission_name: str) -> Callable[[F], _PermissionGuarded]:
    def decorator(func: F) -> _PermissionGuarded:
        @wraps(func)
        def wrapper(self: Any, actor_username: str, *args: Any, **kwargs: Any) -> Any:
            authz = getattr(self, "authorization_service", None)
            if authz is None:
                raise RuntimeError(
                    f"{self.__class__.__name__}.authorization_service verilməyib — "
                    f"@require_permission istifadə edən servis DI vasitəsilə "
                    f"AuthorizationService almalıdır"
                )
            authz.check_permission(actor_username, permission_name)
            return func(self, actor_username, *args, **kwargs)
        # `wrapper` is a plain function at runtime; the cast tells mypy about
        # the `required_permission` attribute this line then genuinely
        # attaches — the cast does not assert anything the code below it
        # doesn't immediately make true.
        guarded = cast(_PermissionGuarded, wrapper)
        guarded.required_permission = permission_name
        return guarded
    return decorator
