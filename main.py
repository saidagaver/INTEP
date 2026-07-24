"""
main.py — REFERENCE USAGE / DEMO for the Intelligent National Traffic
Enforcement Platform (CV/AI Pipeline, National Platform Layers).

Run from the project root:
    python3 main.py

This demo exercises the software-relevant portions of the platform's
national governance capability set: camera management, a Computer
Vision + Human Review pipeline (AI Decision Policy — no CV detection
reaches a legal outcome automatically), an AI Model Registry (with
Separation of Duties), certificate-based device identity, Identity &
Access Governance (ABAC/JIT/Break-Glass/Access Certification), Data
Governance (automated data dictionary), a National Operations Command
capability (incident lifecycle/alert correlation/shift management/
maker-checker commands), and Enterprise Integration (adapter pattern +
Canonical Data Model), on top of the core traffic-violation processing
engine (average-speed and instant-speed calculation, law versioning,
whitelist handling).

Physical infrastructure (data centers, real network equipment, real CV
models) is NOT included here — see `docs/national-platform.md` for the
full scope map of what is implemented in software.

Scenario 10 demonstrates the national-platform governance capabilities;
Scenarios 0-9 demonstrate the core enforcement, security, and identity
capabilities. See `docs/product/demo/README.md` for a guided walkthrough
of this script mapped to the end-to-end enforcement workflow.
"""
import os
from datetime import timedelta

from radar_sistemi import build_container
from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES
from radar_sistemi.app.exceptions import (
    AccountLockedException,
    InvalidCredentialsException,
    PermissionDeniedException,
    RateLimitExceededException,
)
from radar_sistemi.app.integrations.device_adapter import get_adapter
from radar_sistemi.app.integrations.integration_hub import IntegrationHub
from radar_sistemi.app.schemas.dto import (
    LawAmendmentDTO,
    PassEventDTO,
    RadarRegistrationDTO,
    VehicleRegistrationDTO,
)
from radar_sistemi.app.security.abac import AccessContext, ABACDeniedException, evaluate as evaluate_abac
from radar_sistemi.app.security.mfa import generate_totp
from radar_sistemi.app.utils.datetime_utils import now_azt
from radar_sistemi.app.validators.plate import InvalidPlateError, is_motorcycle_plate, normalize_plate
from radar_sistemi.app.workers import NotificationJob


def main() -> None:
    if os.path.exists("radar_sistemi.db"):
        os.remove("radar_sistemi.db")

    c = build_container()  # DI container: wires all repositories/services and applies pending migrations

    c.authorization_service.seed_defaults()
    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        c.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")
    # Additional law articles for CV/AI event types (illustrative)
    for code, article_no, desc, fine, points in [
        ("IXM-SEATBELT", "400", "Failure to wear a seatbelt", 40.0, 0),
        ("IXM-PHONE", "401", "Use of a mobile phone while driving", 60.0, 1),
        ("IXM-WRONGWAY", "402", "Driving against the direction of traffic", 200.0, 4),
        ("IXM-DISTRACTION", "403", "Driver distraction", 50.0, 1),
        ("IXM-FAKEPLATE", "404", "Fake or concealed license plate", 500.0, 6),
    ]:
        c.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")

    # =========================================================================
    # Scenario 0: administrator authentication
    # =========================================================================
    print("--- Scenario 0: creating an admin account and logging in ---")
    c.authentication_service.create_admin(None, "j.smith", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    login = c.authentication_service.login("j.smith", "Str0ng!Passw0rd#2026",
                                            ip="10.0.0.5", browser="Chrome/126", device="Linux Desktop")
    print(f"  -> login successful, session: {login.session_id}")

    print("--- Scenario 0a: RBAC ENFORCEMENT — an Operator cannot amend a law article -> DENIED ---")
    c.authentication_service.create_admin("j.smith", "a.novak", "Op3rat0r!2026Pass", role="Operator")
    try:
        c.law_service.amend("a.novak", LawAmendmentDTO(
            code="IXM-328.1", article_no="328.1", description="test", fine_amount=999.0,
            penalty_points=0, effective_from="2099-01-01T00:00:00+04:00",
        ))
        print("  -> ERROR: this should NOT have been reached!")
    except PermissionDeniedException as e:
        print(f"  -> denied as expected: {e}")

    print("--- Scenario 0b: malformed license plate -> DENIED ---")
    try:
        PassEventDTO(plate="ABCDEFG", radar_code="RADAR-01", instant_speed=100)
        print("  -> ERROR: this should NOT have been reached!")
    except InvalidPlateError as e:
        print(f"  -> denied as expected: {e}")

    print("--- Scenario 0c: the same plate written differently normalizes identically ---")
    print(f"  '77xy777'    -> '{normalize_plate('77xy777')}'")
    print(f"  '77 XY 777'  -> '{normalize_plate('77 XY 777')}'")

    # =========================================================================
    # Road and radar network
    # =========================================================================
    road_id = c.road_service.add_road("j.smith", "Northern Corridor Highway")
    c.radar_service.register("j.smith", RadarRegistrationDTO(
        radar_code="RADAR-01", road_id=road_id, sequence_no=1, speed_limit=90, lat=40.40, lon=49.86,
        camera_model="Sony-IMX-900", serial_number="SN-0001", gps_accuracy=1.5, direction=270,
        installed_at="2024-01-15T00:00:00+04:00",
    ))
    for code, seq, limit, lat, lon, serial in [
        ("RADAR-02", 2, 70, 40.35, 49.60, "SN-0002"), ("RADAR-03", 3, 90, 40.28, 49.40, "SN-0003"),
        ("RADAR-04", 4, 70, 40.20, 49.15, "SN-0004"), ("RADAR-05", 5, 90, 40.10, 48.90, "SN-0005"),
    ]:
        c.radar_service.register("j.smith", RadarRegistrationDTO(
            radar_code=code, road_id=road_id, sequence_no=seq, speed_limit=limit, lat=lat, lon=lon,
            serial_number=serial,
        ))

    c.road_service.add_segment("j.smith", "RADAR-01", "RADAR-02", parts=[(5, 30), (7, 60)])
    c.road_service.add_segment("j.smith", "RADAR-02", "RADAR-03", parts=[(10, 70)])
    c.road_service.add_segment("j.smith", "RADAR-03", "RADAR-04", parts=[(8, 90)])
    c.road_service.add_segment("j.smith", "RADAR-04", "RADAR-05", parts=[(10, 70)])
    c.road_service.add_segment("j.smith", "RADAR-01", "RADAR-05", parts=[(40, 90)])

    c.whitelist_service.add("j.smith", "10 AA 001", reason="Government agency service vehicle")

    # Phase 1 audit finding: these scenarios previously used FIXED dates in
    # 2026 (e.g. "2026-08-15") — once real time passed that date (and since
    # `PassEventDTO` now REJECTS a future-dated timestamp skew, see
    # `validators/timestamp.py`), the demo would break after one day. All
    # scenario timestamps are now computed RELATIVE to `now_azt()` (always
    # remaining in the past) — the relative structure (day/minute offsets)
    # is unchanged.
    demo_epoch = now_azt() - timedelta(days=90)
    t0 = demo_epoch
    t_6min = t0 + timedelta(minutes=6)
    t_24min = t0 + timedelta(minutes=24)

    print("\n--- Scenario 1: average-speed violation (single segment, mixed limits) ---")
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="77 XY 777", radar_code="RADAR-01", instant_speed=85, timestamp=t0,
        photo_path="/photos/r01_7777.jpg"))
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="77 XY 777", radar_code="RADAR-02", instant_speed=65, timestamp=t_6min,
        photo_path="/photos/r02_7777.jpg"))

    print("--- Scenario 2: n(=4)-segment route vs. the direct alternative ---")
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="55 CD 555", radar_code="RADAR-01", instant_speed=80, timestamp=t0))
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="55 CD 555", radar_code="RADAR-05", instant_speed=75, timestamp=t_24min))

    print("--- Scenario 3: instant speed exceeds average speed -> fine on instant speed ONLY ---")
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="33 EF 111", radar_code="RADAR-01", instant_speed=80, phone_violation=True, timestamp=t0))
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="33 EF 111", radar_code="RADAR-05", instant_speed=140, timestamp=t_24min))

    print("--- Scenario 4: average speed exceeds instant speed -> fine on average speed ONLY ---")
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="44 KL 444", radar_code="RADAR-01", instant_speed=80, timestamp=t0))
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="44 KL 444", radar_code="RADAR-05", instant_speed=95, timestamp=t_24min))

    print("--- Scenario 5: exempt (whitelisted) plate — violation recorded, fine is 0 ---")
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="10 AA 001", radar_code="RADAR-01", instant_speed=130, red_light_violation=True, timestamp=t0))

    law_effective_from = t0 + timedelta(days=25)
    law_old_event_ts = t0 + timedelta(days=13, hours=1)
    law_new_event_ts = t0 + timedelta(days=39, hours=1)
    print(f"--- Scenario 6: law article versioning (30 AZN -> 50 AZN, effective {law_effective_from.date()}) ---")
    c.law_service.amend("j.smith", LawAmendmentDTO(
        code="IXM-328.1", article_no="328.1", description="Exceeding the speed limit by 1-20 km/h",
        fine_amount=50.0, penalty_points=0, effective_from=law_effective_from.isoformat(),
        approved_by="Ministry of Internal Affairs", approved_date=(t0 + timedelta(days=18)).date().isoformat(),
        gazette_number="2026/145",
        source_document="law_328_v3.pdf", change_reason="Inflation adjustment",
    ))
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="12 GH 222", radar_code="RADAR-01", instant_speed=105,
        timestamp=law_old_event_ts))  # OLD fine amount
    c.traffic_processing_service.process_pass(PassEventDTO(
        plate="13 IJ 333", radar_code="RADAR-02", instant_speed=88,
        timestamp=law_new_event_ts))  # NEW fine amount

    print("--- Scenario 7: motorcycle-format plate is accepted ---")
    moto_event = PassEventDTO(plate="10 ab 12", radar_code="RADAR-03", instant_speed=115, timestamp=t0)
    print(f"  -> normalized: '{moto_event.plate}', motorcycle-type: {is_motorcycle_plate(moto_event.plate)}")
    c.traffic_processing_service.process_pass(moto_event)

    # =========================================================================
    # Scenario 8: account security and operational capabilities
    # =========================================================================
    print("\n--- Scenario 8a: MFA (TOTP) — enrollment and verification ---")
    otp_uri = c.authentication_service.enable_mfa("j.smith", "j.smith")
    print(f"  -> otpauth URI generated: {otp_uri[:50]}...")
    admin_entity = c.admin_repository.get_by_username("j.smith")
    code = generate_totp(admin_entity.mfa_secret)
    mfa_login = c.authentication_service.login("j.smith", "Str0ng!Passw0rd#2026", mfa_code=code)
    print(f"  -> MFA login successful, new session: {mfa_login.session_id}")

    print("--- Scenario 8b: password policy + history ---")
    try:
        c.authentication_service.change_password("j.smith", "j.smith", "weak")
        print("  -> ERROR: this should NOT have been reached!")
    except Exception as e:
        print(f"  -> weak password rejected: {e}")
    c.authentication_service.change_password("j.smith", "j.smith", "Ever3nNewer!Pass#26")
    try:
        c.authentication_service.change_password("j.smith", "j.smith", "Ever3nNewer!Pass#26")
        print("  -> ERROR: this should NOT have been reached!")
    except Exception as e:
        print(f"  -> password reuse rejected: {e}")

    print("--- Scenario 8c: login lockout ---")
    c.authentication_service.create_admin("j.smith", "test.lockout", "Correct#Passw0rd1")
    for attempt in range(1, 7):
        try:
            c.authentication_service.login("test.lockout", "wrong-password", ip="203.0.113.9")
        except AccountLockedException as e:
            print(f"  attempt {attempt}: LOCKED -> {e}")
            break
        except InvalidCredentialsException:
            print(f"  attempt {attempt}: rejected (wrong password)")

    print("--- Scenario 8d: OCR engine — ambiguous-character correction (multiple OCR candidates) ---")
    candidates = c.ocr_service.generate_candidates("77XY7O7")
    best = c.ocr_service.resolve_best_candidate(candidates + ["77 XY 707", "77 XY 707"])
    print(f"  -> candidates: {candidates}, best: {best}")

    print("--- Scenario 8e: evidence chain integrity check ---")
    ok, bad_id = c.evidence_service.verify_chain("Violation")
    print(f"  -> chain is intact: {ok}")

    print("--- Scenario 8f: RadarHealth + RoadClosure (route recalculation) ---")
    c.radar_service.log_heartbeat("RADAR-02", temperature_c=71.0, cpu_percent=95, ram_percent=90,
                                   disk_percent=88, camera_status="DEGRADED", network_status="ONLINE")
    unhealthy = [dict(row) for row in c.radar_service.list_unhealthy()]
    print(f"  -> radars requiring attention: {unhealthy}")

    before = c.route_service.find_route("RADAR-01", "RADAR-05")
    print(f"  -> BEFORE closure: {before.path} ({before.distance_km} km)")
    c.road_service.add_closure("j.smith", road_id, "Road maintenance",
                                radar_from="RADAR-01", radar_to="RADAR-05")
    after = c.route_service.find_route("RADAR-01", "RADAR-05")
    print(f"  -> AFTER closure: {after.path} ({after.distance_km} km)")

    print("--- Scenario 8g: Vehicle/VehicleOwner registry ---")
    vehicle_id = c.vehicle_service.register("j.smith", VehicleRegistrationDTO(
        vin="VF1AAAAA000123456", current_plate="77 XY 777", make="Renault", model="Logan",
        manufacture_year=2019, color="White", category="SEDAN",
    ))
    c.vehicle_service.register_owner("j.smith", vehicle_id, "V. Aliyev",
                                      contact_phone="+994501234567")
    print(f"  -> vehicle: {c.vehicle_service.get_by_vin('j.smith', 'VF1AAAAA000123456')}")

    print("--- Scenario 8h: background worker (notification, async) ---")
    c.notification_worker.start()
    c.notification_worker.enqueue(NotificationJob(channel="SMS", recipient="+994501112233",
                                                     message="Worker test message"))
    c.notification_worker.drain(timeout=2)
    c.notification_worker.stop()
    print("  -> worker processed the queued job asynchronously (see the [STUB SMS] log line above)")

    print("--- Scenario 8i: retention service ---")
    print(f"  -> purge result: {c.retention_service.trigger_purge_as('j.smith')}")

    # =========================================================================
    # Scenario 9: security architecture
    # =========================================================================
    print("\n--- Scenario 9a: IP-based brute-force protection (rate limiting) ---")
    print(f"  (limit: {c.settings.login_rate_limit_per_ip} attempts / {c.settings.login_rate_limit_window_minutes} min)")
    for i in range(c.settings.login_rate_limit_per_ip + 3):
        try:
            c.authentication_service.login(f"unknown.{i}", "wrong-password", ip="198.51.100.7")
        except InvalidCredentialsException:
            pass
        except RateLimitExceededException as e:
            print(f"  -> IP blocked on attempt {i + 1}: {e}")
            break

    print("--- Scenario 9b: concurrent session limit (oldest session is auto-revoked) ---")
    c.authentication_service.create_admin("j.smith", "a.novak.2", "Op3rat0r!2026Pass", role="Operator")
    for _ in range(5):
        c.authentication_service.login("a.novak.2", "Op3rat0r!2026Pass")
    active = c.authentication_service.list_active_sessions("a.novak.2")
    print(f"  -> 5 logins performed, limit={c.settings.max_concurrent_sessions}, "
          f"currently active sessions: {len(active)}")

    print("--- Scenario 9c: an admin can revoke any session (RBAC-protected) ---")
    c.authentication_service.revoke_session_as_admin("j.smith", active[0].session_id)
    print(f"  -> session {active[0].session_id} revoked by admin")

    print("--- Scenario 9d: SMS/Email OTP (one-time code, only the hash is stored) ---")
    c.authentication_service.send_otp_challenge("j.smith", "SMS", "+994501112233")
    otp_row = c.db.execute(
        "SELECT code_hash FROM OtpChallenge WHERE username = 'j.smith' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    print(f"  -> OTP sent (the code itself is NOT stored in the database, only its hash: {otp_row['code_hash'][:16]}...)")

    print("--- Scenario 9e: PII field encryption (email/phone/national ID) ---")
    vehicle_id_2 = c.vehicle_service.register("j.smith", VehicleRegistrationDTO(
        vin="WBA12345678901234", current_plate="90 MN 456", make="BMW", model="320i",
    ))
    c.vehicle_service.register_owner("j.smith", vehicle_id_2, "N. Huseynova",
                                      owner_id_number="7654321", contact_phone="+994557654321",
                                      contact_email="owner@example.com")
    raw_row = c.db.execute(
        "SELECT contact_phone, contact_email FROM VehicleOwner WHERE vehicle_id = ?", (vehicle_id_2,)
    ).fetchone()
    decrypted = c.vehicle_service.get_current_owner("j.smith", vehicle_id_2)
    print(f"  -> stored in database (encrypted): {raw_row['contact_phone'][:20]}...")
    print(f"  -> read via service (decrypted): {decrypted.contact_phone}")

    print("--- Scenario 9f: chain of custody (who viewed the evidence, and when) ---")
    c.evidence_service.verify_chain_as("j.smith", "Violation")
    custody = c.evidence_service.get_custody_log_as("j.smith", "Violation", 0)
    print(f"  -> most recent 'VIEWED' events: {[dict(r) for r in custody][-2:]}")

    print("--- Scenario 9g: audit trail — immutability + hash-chain verification ---")
    import sqlite3 as _sqlite3
    try:
        c.db.execute("UPDATE AuditLog SET actor = 'hacked' WHERE id = 1")
        print("  -> ERROR: this should NOT have been reached!")
    except _sqlite3.IntegrityError as e:
        print(f"  -> database-level protection worked: {e}")
    ok, bad_id = c.audit_service.verify_integrity()
    print(f"  -> audit hash chain is intact: {ok}")

    print("--- Scenario 9h: report export (CAN_EXPORT_REPORT) ---")
    csv_text = c.report_service.export_violations_csv("j.smith", plate="77 XY 777")
    print(f"  -> CSV ({len(csv_text.splitlines())} lines):\n{csv_text[:200]}...")

    print("--- Scenario 9i: security monitoring dashboard ---")
    dashboard = c.security_monitoring_service.get_dashboard("j.smith")
    print(f"  -> disk usage: {dashboard.disk_used_percent}% | "
          f"unhealthy radars: {len(dashboard.unhealthy_radars)} | "
          f"locked accounts: {dashboard.locked_accounts} | "
          f"SECURITY events in the last hour: {dashboard.security_events_last_hour}")

    # =========================================================================
    # Scenario 10: CV/AI pipeline, national platform layers
    # =========================================================================
    print("\n--- Scenario 10a: new roles (AI Administrator/Security Administrator/Supervisor) ---")
    c.authentication_service.create_admin("j.smith", "a.karimova", "Str0ng!Passw0rd#2026", role="AI Administrator")
    c.authentication_service.create_admin("j.smith", "k.hasanli", "Str0ng!Passw0rd#2026", role="Security Administrator")
    c.authentication_service.create_admin("j.smith", "l.abbasova", "Str0ng!Passw0rd#2026", role="Supervisor")
    c.authentication_service.create_admin("j.smith", "t.rzayev", "Str0ng!Passw0rd#2026", role="Monitoring Operator")
    c.authentication_service.create_admin("j.smith", "o.gasimov", "Str0ng!Passw0rd#2026", role="Traffic Authority Operator")
    print("  -> 5 new admin accounts created")

    print("--- Scenario 10b: camera registration (parallel to radar) ---")
    c.camera_service.register("j.smith", "CAM-01", road_id=road_id, radar_code="RADAR-01", purpose="ANPR")
    c.camera_service.log_heartbeat("CAM-01", temperature_c=39.0, stream_status="OK", network_status="ONLINE")
    print(f"  -> camera: {c.camera_repository.get_by_code('CAM-01')}")

    print("--- Scenario 10c: AI model registry — separation of duties (maker != checker) ---")
    model_id = c.ai_model_service.register("a.karimova", "SeatbeltDetector", "1.0", "SEATBELT")
    c.ai_model_service.mark_tested("a.karimova", model_id)
    c.ai_model_service.mark_evaluated("a.karimova", model_id)
    try:
        c.ai_model_service.approve("a.karimova", model_id)
        print("  -> ERROR: this should NOT have been reached!")
    except PermissionDeniedException as e:
        print(f"  -> the AI Administrator cannot approve their own registration (role-level enforcement): {e}")
    c.ai_model_service.approve("j.smith", model_id)
    c.ai_model_service.deploy_to_production("j.smith", model_id)
    print(f"  -> model is in production: {c.ai_model_repository.get_by_id(model_id).status}")

    print("--- Scenario 10d: computer vision + human review (AI decision policy) ---")
    event_id = c.computer_vision_service.submit_detection("CAM-01", "SEATBELT", 93.5,
                                                             plate_candidate="77 XY 777", ai_model_id=model_id)
    print(f"  -> CV event created (status={c.cv_repository.get_by_id(event_id).status}, "
          f"NO Violation exists yet)")
    c.human_review_service.record_operator_decision("o.gasimov", event_id, "APPROVED", "clearly visible")
    event = c.cv_repository.get_by_id(event_id)
    print(f"  -> after operator approval: status={event.status}, violation_id={event.violation_id}")

    print("--- Scenario 10e: critical event — four-eyes (operator + supervisor) required ---")
    event_id2 = c.computer_vision_service.submit_detection("CAM-01", "FAKE_PLATE_SUSPECTED", 87.0,
                                                              plate_candidate="99 ZZ 999")
    c.human_review_service.record_operator_decision("o.gasimov", event_id2, "APPROVED", "suspicious plate")
    print(f"  -> after operator approval: violation_id={c.cv_repository.get_by_id(event_id2).violation_id} "
          f"(expected: None — supervisor approval required)")
    try:
        c.human_review_service.supervisor_approve("o.gasimov", event_id2)
        print("  -> ERROR: this should NOT have been reached!")
    except PermissionDeniedException as e:
        print(f"  -> the operator cannot approve as their own supervisor: {e}")
    c.human_review_service.supervisor_approve("l.abbasova", event_id2, "confirmed")
    print(f"  -> after supervisor approval: violation_id={c.cv_repository.get_by_id(event_id2).violation_id}")

    print("--- Scenario 10f: rejected event -> AI feedback (for retraining) ---")
    event_id3 = c.computer_vision_service.submit_detection("CAM-01", "PHONE_USE", 42.0)
    c.human_review_service.record_operator_decision("o.gasimov", event_id3, "REJECTED", "hand was on the wheel")
    feedback = c.db.execute(
        "SELECT original_prediction, reviewer FROM AIFeedbackRecord WHERE cv_detection_event_id = ?", (event_id3,)
    ).fetchone()
    print(f"  -> AI feedback record: {dict(feedback)}")

    print("--- Scenario 10g: device identity (certificate) + API client ---")
    serial = c.device_identity_service.issue_certificate("k.hasanli", "RADAR", "RADAR-01", validity_days=365)
    print(f"  -> certificate issued: {serial}, trusted: {c.device_identity_service.is_device_trusted('RADAR', 'RADAR-01')}")
    client_id, client_secret = c.device_identity_service.register_api_client(
        "k.hasanli", "External Authority Integration", ["read:violations", "read:vehicles"])
    print(f"  -> API client registered: {client_id} (the secret is shown only now; it is not stored in the database)")

    print("--- Scenario 10h: IAG — JIT access, break-glass, access certification ---")
    grant_id = c.iag_service.grant_jit_access("k.hasanli", "t.rzayev", "CAN_EDIT_LAW",
                                                "urgent law article correction", ttl_minutes=30)
    print(f"  -> JIT access granted: t.rzayev now effectively has CAN_EDIT_LAW="
          f"{c.iag_service.has_effective_permission('t.rzayev', 'CAN_EDIT_LAW')}")
    c.iag_service.revoke_jit_grant("k.hasanli", grant_id)

    bg_id = c.iag_service.activate_break_glass("k.hasanli", "emergency database access during a critical incident")
    print("  -> break-glass access activated (an automatic SECURITY audit entry was created)")
    c.iag_service.review_break_glass_usage("k.hasanli", bg_id, "usage justified, no concerns")

    campaign_id = c.iag_service.start_certification_campaign("k.hasanli", "2026 Q3 Access Review")
    item_id = c.iag_service.add_certification_item("k.hasanli", campaign_id, "t.rzayev", "Monitoring Operator")
    c.iag_service.decide_certification_item("k.hasanli", item_id, "CERTIFIED")
    print(f"  -> access certification campaign: {len(c.iag_service.list_campaign_items(campaign_id))} item(s) reviewed")

    print("--- Scenario 10i: ABAC — region mismatch / LOCKDOWN mode ---")
    try:
        evaluate_abac(AccessContext(username="t.rzayev", role="Monitoring Operator",
                                     region="Baku", resource_region="Ganja"))
        print("  -> ERROR: this should NOT have been reached!")
    except ABACDeniedException as e:
        print(f"  -> ABAC blocked the region mismatch: {e}")
    evaluate_abac(AccessContext(username="k.hasanli", role="Security Administrator", security_posture="LOCKDOWN"))
    print("  -> a Security Administrator may continue operating in LOCKDOWN mode")

    print("--- Scenario 10j: data governance — automated data dictionary + quality checks ---")
    data_dict = c.data_governance_service.generate_data_dictionary_markdown()
    print(f"  -> data dictionary generated automatically: {len(data_dict)} characters, "
          f"{data_dict.count('## ')} table(s) documented")
    quality_issues = c.data_governance_service.run_quality_checks()
    print(f"  -> data quality check: {len(quality_issues)} issue(s) found")

    print("--- Scenario 10k: national operations command — incident + alert correlation + command ---")
    for i in range(3):
        c.operations_command_service.report_incident(f"RADAR-02 connectivity flap #{i}", "NETWORK", "P3",
                                                        source_component="RADAR-02")
    group_id = c.operations_command_service.correlate_recent_incidents("RADAR-02", window_minutes=15)
    print(f"  -> 3 similar incidents merged into a SINGLE root-cause group (group_id={group_id})")

    cmd_id = c.operations_command_service.request_command("t.rzayev", "RESTART_DEVICE", "RADAR-02")
    try:
        c.operations_command_service.approve_command("t.rzayev", cmd_id)
        print("  -> ERROR: this should NOT have been reached!")
    except PermissionDeniedException as e:
        print(f"  -> a Monitoring Operator cannot approve their own command (role separation): {e}")
    c.operations_command_service.approve_command("l.abbasova", cmd_id)
    result = c.operations_command_service.execute_command("t.rzayev", cmd_id)
    print(f"  -> command executed: {result}")

    print("--- Scenario 10l: enterprise integration — adapter pattern (Canonical Data Model) ---")
    bosch_raw = {"unitId": "RADAR-77", "plateRead": "10AB999", "kmh": 112, "ts_epoch": 1752600000, "ocrScore": 0.88}
    canonical_event = get_adapter("BOSCH").parse_event(bosch_raw)
    print(f"  -> vendor-specific raw format -> CDM: plate={canonical_event.plate_text} speed={canonical_event.speed_kmh}")

    hub = IntegrationHub(max_attempts=2)
    ok = hub.dispatch({"info": "external system call"}, lambda p: (_ for _ in ()).throw(RuntimeError("simulated failure")))
    print(f"  -> integration hub retry+DLQ: success={ok}, dead-letter count={len(hub.list_dead_letters())}")

    print("--- Scenario 10m: shift management ---")
    shift_id = c.operations_command_service.start_shift("t.rzayev", region="Baku", responsibility_area="North")
    print(f"  -> t.rzayev is on shift: {c.operations_command_service.is_on_shift('t.rzayev')}")
    c.operations_command_service.end_shift("t.rzayev", shift_id)
    print(f"  -> after the shift ends: {c.operations_command_service.is_on_shift('t.rzayev')}")

    # =========================================================================
    # Results
    # =========================================================================
    print("\n=== VIOLATION ===")
    for v in c.violation_repository.list_all():
        print(v.plate, v.violation_type, v.measured_speed, v.limit_used, v.law_code,
              v.fine_amount, v.penalty_points, v.status, v.is_exempt, v.occurred_at)

    print("\n=== LAW ARTICLE (IXM-328.1 version chain) ===")
    for a in c.law_service.get_version_chain("IXM-328.1"):
        print(a.article_no, a.fine_amount, a.effective_from, a.effective_to, a.gazette_number)

    print("\n=== AUDIT (RBAC/appeal/review/lockout-related) ===")
    for row in c.audit_repository.list_by_action([
        "amend_law_article", "add_whitelist_plate", "register_radar", "PASSWORD_CHANGED",
    ]):
        print(row["ts"], row["actor"], row["action"], row["details"])


if __name__ == "__main__":
    main()
