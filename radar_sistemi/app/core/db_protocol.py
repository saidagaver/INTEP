"""app/core/db_protocol.py — production-hardening pass: structural type
for "anything with `Database`'s public interface" (`get_connection`/
`transaction`/`execute`/`close`).

Repositories/services were typed against the concrete `Database` (SQLite)
class before `PostgresDatabase` was wired into `composition_root.py` as an
alternative backend — mypy correctly flagged every repository constructor
call site as a type error once `PostgresDatabase` could legitimately flow
into them (`db_backend=postgres`). Rather than union every call site with
`Union[Database, PostgresDatabase]` (verbose, and still wrong the next time
a third backend is added), this `Protocol` describes the shared contract
structurally — both `Database` and `PostgresDatabase` satisfy it without
needing to inherit from a common base class (matches this codebase's
existing Adapter Pattern usage elsewhere, e.g. `ObjectStorage`/
`SigningAdapter`)."""
from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class DatabaseLike(Protocol):
    def get_connection(self, timeout: float = ...) -> AbstractContextManager[Any]: ...

    def transaction(self, timeout: float = ...) -> AbstractContextManager[Any]: ...

    def execute(self, sql: str, params: tuple = ...) -> Any: ...

    def close(self) -> None: ...


@runtime_checkable
class RowLike(Protocol):
    """Type-safety hardening pass: the minimal shape shared by SQLite's
    `sqlite3.Row` and psycopg2's `RealDictRow` (via `PostgresDatabase`'s
    `cursor_factory=RealDictCursor`) — string-keyed column access. This is
    ALL repository/service code actually uses on a fetched row (never
    positional `row[0]`, which would silently break moving between the two
    backends' row shapes anyway) — use this instead of `Any`/`object`/a
    hardcoded `sqlite3.Row` for any repository method's return type that
    is reachable through the backend-agnostic `DatabaseLike` interface."""
    def __getitem__(self, key: str) -> Any: ...
