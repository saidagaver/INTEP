"""tests/integration/services/test_ocr_service.py — Plate Correction/Confidence/Multiple OCR (§10)."""
import pytest

from radar_sistemi.app.exceptions import LowConfidenceOCRException


def test_generate_candidates_corrects_confusable_chars(container):
    candidates = container.ocr_service.generate_candidates("77XY7O7")  # O -> 0
    assert "77 XY 707" in candidates


def test_resolve_best_candidate_majority_vote(container):
    best = container.ocr_service.resolve_best_candidate(["77 XY 777", "77 XY 777", "77 XY 717"])
    assert best == "77 XY 777"


def test_resolve_best_candidate_empty_returns_none(container):
    assert container.ocr_service.resolve_best_candidate([]) is None


def test_evaluate_confidence_raises_below_threshold(container):
    with pytest.raises(LowConfidenceOCRException):
        container.ocr_service.evaluate_confidence(10.0)


def test_evaluate_confidence_passes_above_threshold(container):
    container.ocr_service.evaluate_confidence(95.0)  # xəta qaldırmamalıdır
