"""tests/integration/national_platform/test_operations_command.py — NOCCP:
Incident Lifecycle / Alert Correlation / Shift / Operational Command."""
import pytest

from radar_sistemi.app.exceptions import AppException
from radar_sistemi.app.services.operations_command_service import SelfApprovalNotAllowedException


@pytest.fixture
def ops_ready(admin_container):
    admin_container.authentication_service.create_admin("test.superadmin", "monitor1", "Str0ng!Passw0rd#2026",
                                                          role="Monitoring Operator")
    admin_container.authentication_service.create_admin("test.superadmin", "sup1", "Str0ng!Passw0rd#2026",
                                                          role="Supervisor")
    return admin_container


def test_incident_full_lifecycle(ops_ready):
    incident_id = ops_ready.operations_command_service.report_incident(
        "RADAR-01 rabitə itkisi", "DEVICE", "P2", source_component="RADAR-01"
    )
    assert ops_ready.operations_repository.get_incident(incident_id).status == "DETECTED"

    ops_ready.operations_command_service.classify("monitor1", incident_id, "NETWORK", "P2")
    ops_ready.operations_command_service.assign("monitor1", incident_id, "monitor1")
    ops_ready.operations_command_service.start_response("monitor1", incident_id)
    ops_ready.operations_command_service.resolve("monitor1", incident_id, "port dəyişdirildi")
    ops_ready.operations_command_service.review("monitor1", incident_id)

    incident = ops_ready.operations_repository.get_incident(incident_id)
    assert incident.status == "REVIEWED"
    assert incident.root_cause == "port dəyişdirildi"


def test_open_incidents_excludes_resolved(ops_ready):
    id1 = ops_ready.operations_command_service.report_incident("A", "DEVICE", "P3")
    id2 = ops_ready.operations_command_service.report_incident("B", "DEVICE", "P3")
    ops_ready.operations_command_service.resolve("monitor1", id2, "fixed")
    open_ids = [i.id for i in ops_ready.operations_command_service.list_open_incidents()]
    assert id1 in open_ids
    assert id2 not in open_ids


def test_alert_correlation_groups_related_incidents(ops_ready):
    for i in range(3):
        ops_ready.operations_command_service.report_incident(f"flap {i}", "DEVICE", "P4",
                                                                source_component="RADAR-02")
    group_id = ops_ready.operations_command_service.correlate_recent_incidents("RADAR-02", window_minutes=15)
    assert group_id is not None
    grouped = ops_ready.operations_command_service.get_correlation_group(group_id)
    assert len(grouped) == 3


def test_no_correlation_for_single_incident(ops_ready):
    ops_ready.operations_command_service.report_incident("solo", "DEVICE", "P4", source_component="RADAR-03")
    group_id = ops_ready.operations_command_service.correlate_recent_incidents("RADAR-03", window_minutes=15)
    assert group_id is None


def test_shift_lifecycle(ops_ready):
    assert ops_ready.operations_command_service.is_on_shift("monitor1") is False
    shift_id = ops_ready.operations_command_service.start_shift("monitor1", region="Baki")
    assert ops_ready.operations_command_service.is_on_shift("monitor1") is True
    ops_ready.operations_command_service.end_shift("monitor1", shift_id)
    assert ops_ready.operations_command_service.is_on_shift("monitor1") is False


def test_command_maker_checker_flow(ops_ready):
    cmd_id = ops_ready.operations_command_service.request_command("monitor1", "RESTART_DEVICE", "RADAR-01")
    assert ops_ready.operations_repository.get_command(cmd_id).status == "REQUESTED"

    ops_ready.operations_command_service.approve_command("sup1", cmd_id)
    assert ops_ready.operations_repository.get_command(cmd_id).status == "APPROVED"

    result = ops_ready.operations_command_service.execute_command("monitor1", cmd_id)
    assert result == "OK (simulyasiya)"
    assert ops_ready.operations_repository.get_command(cmd_id).status == "EXECUTED"


def test_command_self_approval_blocked(ops_ready):
    ops_ready.role_repository.grant("Monitoring Operator", "CAN_APPROVE_OPERATIONAL_COMMAND")
    cmd_id = ops_ready.operations_command_service.request_command("monitor1", "RESTART_DEVICE", "RADAR-01")
    with pytest.raises(SelfApprovalNotAllowedException):
        ops_ready.operations_command_service.approve_command("monitor1", cmd_id)


def test_command_execution_requires_approval_first(ops_ready):
    cmd_id = ops_ready.operations_command_service.request_command("monitor1", "RESTART_DEVICE", "RADAR-01")
    with pytest.raises(AppException, match="COMMAND_NOT_APPROVED"):
        ops_ready.operations_command_service.execute_command("monitor1", cmd_id)
