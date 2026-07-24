-- 0005_password_hash_upgrade.sql — Phase 2F: strategy for the SAFE UPGRADE
-- of the password hash work factor.
--
-- CONTEXT (Phase 1 audit, §4/§17 P1-3): `security/hashing.py` used 100,000
-- iterations for PBKDF2-HMAC-SHA256 — below the current OWASP
-- recommendation (≥600,000). Simply raising the constant is DANGEROUS:
-- existing accounts' hashes were created with the OLD iteration count, and
-- verifying them with the NEW constant would fail (NO user could log in
-- with their OLD password). This column REMEMBERS the iteration count
-- USED AT THE TIME each account was CREATED, so `verify_password` can
-- know the CORRECT count, AND a "lazy rehash" (a silent, background
-- RE-hash with the NEW, stronger constant) becomes possible on successful
-- login — the user notices nothing, there is NO forced reset.
--
-- Existing rows get DEFAULT 100000 (the ACTUAL constant at their real
-- creation time) — NOT "made up out of thin air", it is the actual historical value.

ALTER TABLE Admin ADD COLUMN hash_iterations INTEGER NOT NULL DEFAULT 100000;

-- EVERY row in PasswordHistory must also remember the iteration count from
-- its OWN creation time — otherwise, after a "lazy rehash" has occurred,
-- the password-reuse check would give a WRONG result for OLD historical
-- rows (`verify_password`, if called with the wrong count, ALWAYS returns False).
ALTER TABLE PasswordHistory ADD COLUMN hash_iterations INTEGER NOT NULL DEFAULT 100000;
