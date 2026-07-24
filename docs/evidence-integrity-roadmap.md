# Evidence Integrity — Production Roadmap

**Intelligent National Traffic Enforcement Platform.** **Status:**
reference document. The HMAC placeholder
described in the original version of this document has been replaced
with real asymmetric (RSA-PSS+SHA256) signing — see §1/§2 below for what
changed and what still didn't. Key rotation, previously only *logged*,
is now genuinely real — see the §1 table and §2.2/§4 below.

**Scope:** the exact boundary between what this codebase implements today, what a live legal/evidentiary deployment would additionally require, and which pieces depend on infrastructure this repository deliberately does not (and should not try to) simulate.

This document exists because the project's own engineering culture (see `docs/security.md`, `docs/architecture.md`) is unusually honest about what is illustrative versus production-grade — this roadmap continues that practice specifically for evidence signing, rather than letting a single disclaimer sentence carry the whole weight of that distinction.

---

## 1. What exists today (implemented, tested, correctly scoped)

| Capability | Implementation | File |
|---|---|---|
| Content hashing | SHA-256 over evidence content | `services/evidence_service.py: compute_hash()` |
| Evidence chaining | Each record references the previous record's hash (append-only, tamper-evident) | `services/evidence_service.py: record_evidence()/verify_chain()` |
| **Evidence "signature"** | **RSA-2048 + PSS padding + SHA256 — real asymmetric digital signature**, via a vendor-neutral `SigningAdapter` interface | `security/kms_adapter.py: RSASigningAdapter`, called from `services/evidence_service.py: sign()/verify_signature()` |
| Chain-of-custody logging | CREATED/VIEWED/EXPORTED events, RBAC-gated | `services/evidence_service.py`, `repositories/evidence_repository.py` |
| Audit-log immutability | DB-level triggers reject UPDATE/DELETE on `AuditLog` | `migrations/0003_security_hardening.sql` |
| Audit hash-chaining | Each audit row references the previous row's hash | `services/audit_service.py` |
| Backup integrity | SHA-256 + HMAC signature over each backup file | `scripts/backup.py` (unchanged — see §5, this is a separate mechanism with a different threat model) |
| **Key rotation (real, not just logged)** | `RotatingSigningKeyRegistry.rotate()` generates a genuinely new RSA key pair, makes it the current signing key, and keeps every previous key retrievable by `key_id` — signatures are stored as `"{key_id}:{hex_signature}"`, so evidence signed under a retired key remains verifiable after rotation without any DB schema change. `record_key_rotation()` still logs the event (old/new fingerprints) for audit purposes on top of this. | `security/kms_adapter.py: RotatingSigningKeyRegistry`, `services/data_governance_service.py: rotate_signing_key()`, `migrations/0004_national_platform.sql` |

**This is genuinely solid work for what it is**: the chaining and chain-of-custody logic is correct, tested, and carried over unchanged when the signing primitive underneath it was swapped. The rest of this document explains exactly what changed, what "asymmetric" actually buys you over HMAC, and what is *still* missing before this could be called production-grade evidence signing.

---

## 2. What changed: HMAC → RSA-PSS, and the precise boundary that remains

### 2.1 What the RSA-PSS signature now gives you (that HMAC did not)

- **Non-repudiation at the algorithm level.** `RSASigningAdapter.sign()` uses the private key; `verify()` uses only the *public* key (`public_key_pem()`). A third party (a court, an external auditor) can verify a signature using only the public key — they cannot forge one. This is a categorical improvement over HMAC, where the verification key and the signing key were the same shared secret. This property is proven directly: `tests/security/test_kms_adapter.py::test_public_key_alone_can_verify_but_cannot_forge_a_new_signature` demonstrates that a `public_key` object loaded from `public_key_pem()` has no `.sign()` method at all — forging a signature with only the public key is not just impractical, it's structurally impossible.
- **Independent verifiability.** Handing out the public key (via `public_key_pem()`) to an external party no longer hands them the ability to forge evidence, unlike sharing `token_signing_key` would have.
- **Rotation without invalidating history.** `RotatingSigningKeyRegistry` (wraps one or more `RSASigningAdapter` instances, keyed by `key_id`) lets the current signing key be rotated on demand (`rotate_signing_key()`, RBAC-gated `CAN_MANAGE_DATA_GOVERNANCE`) while every previously-issued signature remains verifiable — `verify()` reads the `key_id` prefix embedded in the stored signature (`"{key_id}:{hex_signature}"`) and looks up the correct historical public key automatically. Tested: `tests/security/test_kms_adapter.py::TestRotatingSigningKeyRegistry` (7 cases, including "old evidence stays verifiable after rotation" and "tampered key-id reference fails closed").

### 2.2 What it still does NOT give you (the part that still requires real infrastructure)

- **Private key custody.** `RSASigningAdapter`/`RotatingSigningKeyRegistry` hold private keys in the application process's memory (loaded from `RADAR_EVIDENCE_SIGNING_KEY_PEM`, or — development/testing only — generated ephemerally; production requires the env var, see `config/settings.py: _build_settings()`). This is **not** HSM custody: the key is still readable by the application process, a compromised host, or anyone with access to the environment variable. A real HSM/KMS never lets the private key leave the module — signing requests go *to* the HSM; the key never comes *out*. Rotation itself doesn't change this — a rotated-in key is *still* generated and held in-process, not inside an HSM.
- **Certificate chain / PKI.** The public key is not yet bound to an identity via a certificate issued by a trusted CA. Without that, an external verifier has no way to confirm *whose* public key they're looking at — this applies per-`key_id` now, not just once.
- **Key rotation with continuity — DONE, differently than originally planned.** The original version of this document proposed a `signing_key_id` column on `EvidenceChain`. The actual implementation instead embeds the key identifier directly in the stored signature string (`"{key_id}:{hex_signature}"`) — functionally equivalent (verification can always find the right historical key) without a schema/migration change. What's still missing: automatic, policy-driven rotation (current rotation is a manual, RBAC-gated operator action, not e.g. a scheduled 90-day rotation), and old keys are never purged/archived-and-removed from the in-process registry (acceptable for now — an HSM-backed implementation would need its own retention policy for retired key material).
- **Independent, append-only audit storage.** Unchanged from the original assessment: the DB-level triggers prevent the *application* from altering audit rows, but someone with direct file-system access to the SQLite file could still drop the triggers. A WORM/object-lock backend is still not implemented (see §4).

None of this is a reason to leave the current implementation unlabeled — quite the opposite, which is the point of this document.

---

## 3. Why full production-readiness still can't be "fixed" inside this repository alone

The remaining gap is no longer "the code takes an insecure shortcut" — the code-level primitive (RSA-PSS via the `cryptography` library, already a project dependency) is now correct. What remains is, as before, infrastructure and process:

- **Private key custody** requires an HSM or cloud KMS with hardware-backed keys (AWS KMS/CloudHSM, Azure Key Vault Managed HSM, Google Cloud KMS/HSM) where the private key is generated *inside* the module and never leaves it.
- **Certificate chain / PKI** requires a CA and a root of trust established through an out-of-band process (physical ceremony, government PKI) — an organizational/legal process, not a code artifact.
- **Key rotation with continuity** requires a `signing_key_id`/`key_era` column and keeping historical public keys/certificates available indefinitely.
- **Independent append-only audit storage** requires shipping records to storage the application cannot retroactively edit even with full DB access (e.g., S3 Object Lock in compliance mode).

---

## 4. Concrete integration points (updated status)

| Future capability | Where it plugs in | Status after this pass |
|---|---|---|
| Asymmetric signing (RSA/ECDSA via HSM/KMS) | `security/kms_adapter.py: SigningAdapter` | **Done at the algorithm level** (`RSASigningAdapter`). Swapping in real HSM/KMS custody means writing a new `SigningAdapter` implementation (e.g. `AWSKMSSigningAdapter`) that calls the KMS's sign API instead of holding a local private key — `EvidenceService` needs no changes, it already depends only on the `SigningAdapter` interface. |
| Key rotation (real) | `security/kms_adapter.py: RotatingSigningKeyRegistry` + `data_governance_service.rotate_signing_key()` | **Done.** Old evidence stays verifiable via the embedded `key_id` prefix (§2.2) — no schema change needed. Still manual/on-demand, not policy-scheduled; still in-process key material, not HSM-backed. |
| Certificate chains / PKI | New: a `signing_certificates` reference table or external certificate store | **Not yet done.** `verify_signature()` would validate the signer's certificate chain up to a trusted root, in addition to the cryptographic signature itself. The existing `DeviceCertificate` table (camera/device identity) is a template for how certificate metadata is modeled in this codebase. |
| External KMS/HSM | `security/kms_adapter.py: SigningAdapter` (interface already exists) | **Interface done, HSM-backed implementation not done.** `EvidenceService` depends on the adapter interface, not a specific vendor SDK — swapping in AWS KMS/Azure Key Vault is an adapter-level change, consistent with this project's existing Adapter Pattern use for camera vendors (`integrations/device_adapter.py`) and object storage (`core/object_storage.py`). |
| Independent append-only storage (WORM/object-lock) | A new export step, e.g. a scheduled worker job | **Not yet done.** This is *additive* — it does not replace the DB triggers, it adds a second, independent guarantee. |

---

## 5. Why `scripts/backup.py`'s HMAC signature was deliberately left unchanged

This pass replaced HMAC specifically in `EvidenceService` (evidence records — the thing that can end up in front of a court). `scripts/backup.py`'s HMAC-signed backup integrity check serves a different, narrower purpose: verifying that a `.db` backup file wasn't corrupted or tampered with between backup and restore, on the *same* system, by the *same* operator. That threat model — "did this specific file I'm about to restore match what I backed up" — is legitimately served by a shared-secret HMAC; it does not need non-repudiation against a third party the way evidentiary signatures do. Widening the scope of this pass to also replace backup signing was considered out of scope; if backup files are ever shipped to a third party for independent verification, this reasoning should be revisited.

---

## 6. What this means for a procurement/compliance reviewer

- The **chaining, chain-of-custody, and audit-immutability logic is production-quality already** and did not need to be rebuilt when the signing primitive changed — that decoupling worked as designed.
- The **signing algorithm is now genuinely asymmetric (RSA-PSS)** — verification no longer implies the ability to forge. This is a real, meaningful upgrade from the HMAC placeholder.
- The **absence of a real HSM/KMS integration is still not a code defect** — it is an infrastructure and procurement decision (which vendor, which certification level, which jurisdiction's PKI) that is outside what an application codebase can or should decide unilaterally.
- Any claim that this system currently provides **complete legal non-repudiation** would still be **inaccurate** — non-repudiation requires the private key to never have been accessible to anyone who could be compelled to misuse it, and today it lives in application memory/an environment variable, not an HSM. This document should be the reference point for correcting that claim.

---

## 7. Summary boundary statement

> **Current implementation:** SHA-256 content hashing + append-only hash-chaining + **RSA-2048/PSS/SHA256 asymmetric digital signature with real key rotation** (`security/kms_adapter.py: RotatingSigningKeyRegistry`, wrapping `RSASigningAdapter`) + DB-trigger-enforced audit immutability. The signing algorithm is correct and genuinely asymmetric; rotation is real and preserves verifiability of historical evidence. The private key custody, certificate chain, and independent WORM storage pieces around it are still infrastructure work, not code.
>
> **Production hardening requirement:** swap `RotatingSigningKeyRegistry`'s local-key storage for a real HSM/KMS-backed `SigningAdapter` implementation per key (private key never leaves the HSM); move rotation from a manual operator action to a scheduled policy; add certificate-chain validation for third-party (non-agency) verification.
>
> **Future infrastructure integration:** provisioning an actual HSM/KMS (AWS/Azure/GCP or on-premises), establishing a PKI root of trust, and standing up independent WORM/object-lock storage for evidence/audit export — all organizational and procurement decisions that this codebase can architecturally support (see §4's integration points) but cannot itself provide.
