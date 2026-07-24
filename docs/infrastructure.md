# Infrastructure Recommendations — Intelligent National Traffic Enforcement Platform

> This document replaces the infrastructure recommendations that were previously
> given as a comment block at the end of the single-file prototype. The figures
> are ESTIMATES/ILLUSTRATIVE and should not be treated as final without real
> load testing.

## 1. Sizing Assumptions
- ~1,200+ radar sites, deployed across national highways and urban roads
- 5,000–20,000 vehicle passes per radar per day on average (depending on road type)
- 1 photo per pass (approximately 1–3 MB, compressed JPEG) plus a metadata record
- 3-month (90-day) retention policy for violation/photo records

## 2. Edge Devices — at Each Radar Site
- Industrial-grade ANPR camera (with IR/night-vision support)
- A small AI accelerator for local inference (e.g., an NVIDIA Jetson Orin-class
  device or equivalent NPU) — plate recognition and preliminary flag detection
  (lane violation/seatbelt/phone use, etc.) should be performed AS MUCH AS
  POSSIBLE AT THE EDGE, so that only results (metadata + compressed image) are
  sent to the central system rather than raw video. This sharply reduces both
  latency and network load.
- Local SSD buffer (24–48 hours) — to prevent data loss during network outages
- 4G/5G or fiber-optic connectivity (with a backup channel)

## 3. Central Application Servers (api_gateway, speed_engine, fine_engine, audit_service)
- 2× servers with load balancing (active-active), each with:
  - 2× CPUs (AMD EPYC or Intel Xeon class, ≥32 cores/socket)
  - 128–256 GB RAM
  - 2× NVMe SSD (RAID1), for OS + application
- Containerization (Docker/Kubernetes) for horizontal scaling. Kubernetes
  manifests have already been WRITTEN (`k8s/` — Deployment/Service/HPA/PDB/
  NetworkPolicy/PVC), BUT ONLY YAML syntax has been validated — they have NOT
  been APPLIED to a real cluster. See `k8s/README.md` (including the
  documented RWX-storage and evidence-storage adapter limitations).

## 4. Database (PostgreSQL Cluster)
- The prototype uses SQLite (see README.md); PostgreSQL is recommended for
  production (high write throughput, many concurrent connections, replication).
  The `core/database_postgres.py: PostgresDatabase` adapter,
  a mechanically converted `schema_postgres.sql`, and the composition-root
  wiring (`RADAR_DB_BACKEND=postgres`) have already been WRITTEN/WIRED (see
  `docs/postgres-migration.md`). The PostgreSQL backend has since been
  VALIDATED against a real, dockerized PostgreSQL 16.14 server via
  `docker-compose.postgres.yml` — schema bootstrap, CRUD, transactions,
  nested SAVEPOINT rollback, 20-thread concurrent writes, and duplicate-event
  idempotency were all directly exercised (non-mocked), with 9/9 live
  integration tests passing. The concurrency defect found under load testing
  on the SQLite backend has been RESOLVED (see
  `docs/security.md`, "Known Gaps"). These sizing figures (RAM/CPU/replication)
  should nonetheless still not be treated as final without dedicated load
  testing at production scale.
- Primary + at least 1 sync replica (for failover) + 1 async replica (for
  reporting/analytics queries, to avoid loading the primary system)
- Per node:
  - 2× CPUs (≥32 cores/socket)
  - 512 GB – 1 TB ECC RAM ("hot" tables such as LawArticle/Radar/RoadSegment
    can be cached almost entirely in RAM; a large buffer pool is needed for
    VehiclePass/Violation)
  - NVMe SSD, RAID10, ≥8 TB (for I/O capacity — photos are NOT stored here,
    only metadata and paths)
- Table partitioning: the VehiclePass and Violation tables should be
  partitioned monthly by `occurred_at` — this turns the 90-day purge
  (`purge_expired_records`) into a single `DROP PARTITION` operation (far
  faster and far less I/O-intensive than a `DELETE ... WHERE` query)

## 5. Photo / Evidence Storage (Object Storage)
- Photos should be stored NOT in the database but in separate object storage
  (S3-compatible: MinIO, Ceph RGW, or a cloud provider's S3 service);
  `Violation.photo_path` stores only a reference (key)
- Capacity estimate: 1,200 radars × 10,000 passes/day (average) × 2 MB × 90 days
  ≈ 2.2 PB — a cost-efficient "warm" storage class (with erasure coding) is
  therefore appropriate; expensive all-flash storage is not required
- Automatic deletion via a 90-day lifecycle rule (kept in sync with
  `retention_service.py`)

## 6. GPU / AI Inference (Central)
- For cases not handled at the edge, or that require secondary review (e.g.,
  appeal processing, model refinement, quality audits), central GPU nodes:
  - 2–4× servers, each with 4–8× NVIDIA data-center-class GPUs (e.g., L40S/A100
    class) — for model training/retraining and batch reprocessing
- Note: since real-time ANPR/flag detection is performed AT THE EDGE (see
  Section 2), the load on central GPUs is relatively low — they are used
  mainly for model development and auditing, NOT for processing every
  radar's live traffic

## 7. Network
- From edge devices to the central system: a minimum of 10–20 Mbps per radar
  (metadata + compressed photo only; raw video is not transmitted)
- Internal data center network: 100 Gbps core switching, with ≥25 Gbps
  between the application and database tiers
- Kafka (or a similar message queue) for buffering between plate_reader/
  speed_engine — so that if connectivity between an edge device and the
  central system is interrupted, events can still be processed later without
  loss

## 8. Backup and Disaster Recovery (DR)
- Database: daily full backups plus continuous WAL archiving, to at least one
  geographically separate DR site
- Object storage: cross-region/cross-site replication
- Targets such as RPO ≤ 15 minutes and RTO ≤ 4 hours (exact figures should be
  confirmed against legal/regulatory requirements)

## 9. Security
- TLS on all channels (edge↔central, application↔database, application↔object
  storage)
- Encryption at rest in object storage (photos constitute citizens' personal
  data)
- `auth_service.py` provides minimal admin authentication
  (PBKDF2-HMAC-SHA256, single-factor) — `amend_law_article()` and
  `add_whitelist_plate()` can ONLY be invoked by an authenticated admin, and
  the real admin's name is recorded in AuditLog.
- `Role`/`Permission`/`RolePermission`/`UserRole`
  tables and `rbac.py` (`has_permission()`, `assign_role()`) have been added —
  initial roles such as SuperAdmin/Operator/Auditor/Support/Police/ReadOnly
  are seeded. Admin accounts are now temporarily locked after consecutive
  failed login attempts (`failed_attempts`/`lock_until`, with every attempt
  tracked in `LoginHistory`), and passwords have an expiration policy. MFA
  columns (`mfa_secret`/`mfa_enabled`) are READY in the schema. However, this
  is NOT YET a FULL RBAC IMPLEMENTATION — `amend_law_article()` and other
  sensitive functions STILL rely on a single-level `require_admin()` check
  (differentiated permissions per role, TOTP-based 2FA verification, and
  two-step approval (four-eyes) still need to be added for production — see
  below).
- LawArticle changes (`amend_law_article`) can now ONLY be made by an
  authenticated admin, BUT two-step approval (the four-eyes
  principle — e.g., requiring a second admin's confirmation before a change
  takes effect) is NOT YET implemented at the application level

## 10. Scaling Notes
- speed_engine/fine_engine are designed to be stateless (all state is kept in
  the database) — horizontal scaling simply requires adding more servers
- PendingCrossingCache has a high read/write frequency — migrating it to
  Redis in production (offloading stale-entry cleanup from the database to a
  background process) would reduce load on the primary database
