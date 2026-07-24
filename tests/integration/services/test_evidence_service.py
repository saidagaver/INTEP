"""tests/integration/services/test_evidence_service.py — Hash/Signature/Evidence Chain (§11)."""
def test_hash_is_deterministic(container):
    h1 = container.evidence_service.compute_hash("a", "b", 1)
    h2 = container.evidence_service.compute_hash("a", "b", 1)
    assert h1 == h2


def test_signature_roundtrip(container):
    h = container.evidence_service.compute_hash("content")
    sig = container.evidence_service.sign(h)
    assert container.evidence_service.verify_signature(h, sig)
    assert not container.evidence_service.verify_signature(h, "tampered" + sig[8:])


def test_evidence_chain_links_and_verifies(container):
    h1 = container.evidence_service.compute_hash("violation-1")
    container.evidence_service.record_evidence("Violation", 1, h1)
    h2 = container.evidence_service.compute_hash("violation-2")
    container.evidence_service.record_evidence("Violation", 2, h2)

    ok, bad_id = container.evidence_service.verify_chain("Violation")
    assert ok is True
    assert bad_id is None


def test_evidence_chain_detects_tampering(container):
    h1 = container.evidence_service.compute_hash("violation-1")
    container.evidence_service.record_evidence("Violation", 1, h1)
    h2 = container.evidence_service.compute_hash("violation-2")
    container.evidence_service.record_evidence("Violation", 2, h2)

    # sinsi manipulyasiya: zəncirin ortasındakı content_hash-i birbaşa dəyişirik
    container.db.execute("UPDATE EvidenceChain SET content_hash = 'tampered' WHERE entity_id = 1")

    ok, bad_id = container.evidence_service.verify_chain("Violation")
    assert ok is False
    assert bad_id is not None
