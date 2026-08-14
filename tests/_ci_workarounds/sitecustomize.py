"""
Interpreter-startup workaround for a PyO3 / coverage.py interaction bug that
affects `pytest --cov=...` on Python 3.9-3.11 (upstream, not ours — see
pyca/cryptography#12080 and pyca/cryptography#9016, still open).

`cryptography`'s Rust extension (`cryptography.hazmat.bindings._rust`, a
PyO3 module) raises `ImportError: PyO3 modules compiled for CPython 3.8 or
older may only be initialized once per interpreter process` the FIRST time
it is imported while a legacy `sys.settrace`-based tracer is active.
`pytest-cov` starts `coverage.py`'s tracer as early as physically possible
(inside a `pytest_load_initial_conftests` hookwrapper, ahead of every
regular hook — including `tryfirst` ones — so it can also measure
`conftest.py` itself), so by the time this project's own `tests/conftest.py`
first imports `cryptography` (transitively, via
`radar_sistemi.app.config.settings`), tracing is already active and the
import fails. Python 3.12+ is unaffected because coverage.py switches to
the `sys.monitoring` core (PEP 669) there, which never engages
`sys.settrace`.

`sitecustomize` is a standard CPython hook: the `site` module imports it
automatically at interpreter startup if a module by that name is
discoverable on `sys.path` — before pytest, coverage, or anything else
project code runs. Importing `cryptography` here forces its one-time Rust
init to happen before any tracer is installed; the module is then cached in
`sys.modules`, so the real import later on is a harmless cache hit.

Only active when this directory is placed on `PYTHONPATH` (see
`.github/workflows/ci.yml`'s "Run tests with coverage" step) — it is not on
`sys.path` for normal `python`/production runs.
"""

import cryptography.hazmat.bindings._rust  # noqa: F401
