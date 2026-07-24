"""tests/integration/national_platform/test_abac.py — Attribute-Based Access Control."""
import pytest

from radar_sistemi.app.security.abac import AccessContext, ABACDeniedException, evaluate


def test_matching_region_allowed():
    evaluate(AccessContext(username="u1", region="Baki", resource_region="Baki"))


def test_mismatched_region_denied():
    with pytest.raises(ABACDeniedException):
        evaluate(AccessContext(username="u1", region="Baki", resource_region="Gəncə"))


def test_off_shift_denied():
    with pytest.raises(ABACDeniedException):
        evaluate(AccessContext(username="u1", on_shift=False))


def test_untrusted_device_denied():
    with pytest.raises(ABACDeniedException):
        evaluate(AccessContext(username="u1", device_trusted=False))


def test_lockdown_blocks_non_security_admin():
    with pytest.raises(ABACDeniedException):
        evaluate(AccessContext(username="u1", role="Operator", security_posture="LOCKDOWN"))


def test_lockdown_allows_security_admin():
    evaluate(AccessContext(username="u1", role="Security Administrator", security_posture="LOCKDOWN"))
