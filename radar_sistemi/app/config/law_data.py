"""
# v5: Ported one-to-one from Phase 1's `radar_sistemi/law_data.py`, only
# relocated under `app/config/` (§17: "no more hardcoded data" — this
# does not apply solely to the move from a Python constant to DB/env, it
# also applies to pointless FRAGMENTATION (data scattered across code
# files); this file remains the central, SINGLE source of data).
law_data.py — DATA ONLY (contains no logic/functions).

This file keeps ALL traffic-law articles, fine amounts, speed-excess
thresholds, and AI-flag→law mappings in ONE place. When the law changes
(new article, fine amount change, new speed threshold) ONLY THIS FILE
should be edited — the logic files (law_articles.py, speed_engine.py)
do NOT need to be touched.

NOTE (IMPORTANT): All article numbers, descriptions, and amounts below
are ILLUSTRATIVE. Before going to production, all of these must be
re-verified against an official source via e-qanun.az / dyp.gov.az.
"""

# --- Base (initial) versions: (code, article_no, description, fine_amount, penalty_points) ---
SEED_LAW_ARTICLES = [
    ("IXM-328.1",     "328.1", "Exceeding the speed limit by 1-20 km/h",           30.0,  0),
    ("IXM-328.2",     "328.2", "Exceeding the speed limit by 20-40 km/h",          50.0,  2),
    ("IXM-328.3",     "328.3", "Exceeding the speed limit by 40-60 km/h",         100.0,  3),
    ("IXM-328.4",     "328.4", "Exceeding the speed limit by more than 60 km/h",  200.0,  4),
    ("IXM-LANE",      "128",   "Violation of lane discipline rules",               40.0,  1),
    ("IXM-SEATBELT",  "138",   "Failure to wear a seatbelt",                       40.0,  0),
    ("IXM-PHONE",     "139",   "Use of a mobile phone while driving",              60.0,  1),
    ("IXM-WRONGWAY",  "129",   "Driving in the wrong direction",                  100.0,  5),
    ("IXM-REDLIGHT",  "130",   "Running a red light",                              50.0,  3),
    ("IXM-BUSLANE",   "128.1", "Unauthorized driving in a bus lane",               40.0,  1),
    ("IXM-HELMET",    "131",   "Riding a motorcycle without a helmet",             30.0,  1),
    ("IXM-PLATEHIDE", "132",   "Concealed or illegible license plate",            100.0, 2),
]

# --- Speed excess (km/h) -> which IXM-328.x article applies ---
# Checked in order: the FIRST row where excess <= upper_bound is selected.
# The SAME table is used for both instantaneous-speed and average-speed fines.
SPEED_EXCESS_BRACKETS = [
    (20.0, "IXM-328.1"),
    (40.0, "IXM-328.2"),
    (60.0, "IXM-328.3"),
    (float("inf"), "IXM-328.4"),
]

# --- Non-speed AI flags -> (violation_type, law_code) ---
# These are recorded INDEPENDENTLY by speed_engine.process_pass() on each
# detection — the "one fine per event" rule applies ONLY to speed.
AI_FLAG_TO_LAW = {
    "lane_violation":            ("lane",            "IXM-LANE"),
    "seatbelt_violation":        ("seatbelt",         "IXM-SEATBELT"),
    "phone_violation":           ("phone",            "IXM-PHONE"),
    "wrong_way_violation":       ("wrong_way",        "IXM-WRONGWAY"),
    "red_light_violation":       ("red_light",        "IXM-REDLIGHT"),
    "bus_lane_violation":        ("bus_lane",         "IXM-BUSLANE"),
    "no_helmet_violation":       ("no_helmet",        "IXM-HELMET"),
    "plate_concealed_violation": ("plate_concealed",  "IXM-PLATEHIDE"),
}
