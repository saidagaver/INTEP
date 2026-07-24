"""app/repositories/role_repository.py — Role / Permission / RolePermission / UserRole (§6)."""
from typing import List

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class RoleRepository(BaseRepository):
    # PostgreSQL integration validation pass: `INSERT OR IGNORE` is
    # SPECIFIC TO SQLite (see the SAME family in `docs/postgres-
    # migration.md` §3.1, as with `INSERT OR REPLACE`). `INSERT ... ON
    # CONFLICT (...) DO NOTHING` is supported with the SAME syntax on
    # BOTH backends (SQLite >= 3.24, PostgreSQL) — no migration is
    # NEEDED, and the semantics are EXACTLY THE SAME (IGNORE = DO
    # NOTHING, both simply SKIP the conflict, unlike REPLACE there is no
    # EXECUTION/change).
    def seed_role(self, role_name: str, description: str) -> None:
        self.db.execute(
            "INSERT INTO Role (role_name, description) VALUES (?, ?) ON CONFLICT (role_name) DO NOTHING",
            (role_name, description))

    def seed_permission(self, permission_name: str, description: str) -> None:
        self.db.execute(
            "INSERT INTO Permission (permission_name, description) VALUES (?, ?) "
            "ON CONFLICT (permission_name) DO NOTHING",
            (permission_name, description))

    def grant(self, role_name: str, permission_name: str) -> None:
        self.db.execute(
            "INSERT INTO RolePermission (role_name, permission_name) VALUES (?, ?) "
            "ON CONFLICT (role_name, permission_name) DO NOTHING",
            (role_name, permission_name),
        )

    def assign_role_to_user(self, username: str, role_name: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO UserRole (username, role_name, assigned_at) VALUES (?, ?, ?) "
                "ON CONFLICT (username, role_name) DO NOTHING",
                (username, role_name, now_azt().isoformat()),
            )
            conn.execute("UPDATE Admin SET primary_role_name = ? WHERE username = ?", (role_name, username))

    def get_roles_for_user(self, username: str) -> List[str]:
        rows = self.db.execute(
            "SELECT role_name FROM UserRole WHERE username = ? ORDER BY role_name", (username,)
        ).fetchall()
        return [r["role_name"] for r in rows]

    def has_permission(self, username: str, permission_name: str) -> bool:
        row = self.db.execute(
            """SELECT 1 FROM UserRole ur
               JOIN RolePermission rp ON rp.role_name = ur.role_name
               WHERE ur.username = ? AND rp.permission_name = ? LIMIT 1""",
            (username, permission_name),
        ).fetchone()
        return row is not None

    def list_permissions_for_role(self, role_name: str) -> List[str]:
        rows = self.db.execute(
            "SELECT permission_name FROM RolePermission WHERE role_name = ? ORDER BY permission_name",
            (role_name,),
        ).fetchall()
        return [r["permission_name"] for r in rows]
