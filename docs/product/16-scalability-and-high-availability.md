# 16. Scalability and High Availability

## Horizontal Scaling — Implemented, Validated (PostgreSQL backend)

With `RADAR_DB_BACKEND=postgres`, multiple API and worker instances can
run concurrently against the same database, since the SQLite-specific
single-host constraint (see below) does not apply. This is the
configuration used by the `k8s/` manifests
(`HorizontalPodAutoscaler` included). Concurrent write correctness at
this backend has been validated at 20 concurrent writer threads with
zero errors (see [15-testing-and-validation.md](15-testing-and-validation.md)).

## Single-Host Constraint of the SQLite Backend — Documented Limitation

The default SQLite backend is explicitly single-host: `app` and `worker`
processes share one SQLite file over a local disk volume, which depends
on POSIX file locking working correctly — this is reliable on local
disk, but is **not** reliable over a network filesystem (NFS, etc.),
and therefore SQLite must not be used as the backend for a multi-host
or multi-instance deployment. This constraint is by design, not an
oversight — SQLite is offered for its operational simplicity in
single-host scenarios, and PostgreSQL is the supported path to
horizontal scale.

## Background Worker Scaling — Implemented, Validated

The background job queue is durable and database-backed (not in-memory),
so multiple worker replicas can safely claim jobs from the same queue
without double-processing a job — verified by the worker-claim logic and
its concurrency tests (`tests/concurrency/test_base_worker*.py`). This
is what makes `k8s/deployment-worker.yaml`'s multi-replica configuration
safe.

## High Availability — Partially Implemented / Customer-Provided

| Component | HA Status |
|---|---|
| API process | Stateless — horizontally replicable behind a load balancer (Kubernetes Service/Ingress or an external load balancer). **Implemented** (statelessness is a property of the code); the load balancer itself is **Customer-Provided**. |
| Worker process | Horizontally replicable with safe job claiming. **Implemented, Validated.** |
| Database (PostgreSQL) | The application connects to a single PostgreSQL DSN. PostgreSQL-level high availability (streaming replication, automatic failover, a managed database service) is **Customer-Provided** infrastructure — the application does not implement database replication or failover orchestration itself. |
| Kubernetes control plane / cluster HA | **Customer-Provided** — the `k8s/` manifests assume a functioning, appropriately-sized cluster. |

## Capacity Planning

See [`docs/infrastructure.md`](../infrastructure.md) for CPU/memory/
storage sizing guidance by expected event volume, and
[15-testing-and-validation.md](15-testing-and-validation.md) for the
load-testing scenarios exercised against the platform to date.
