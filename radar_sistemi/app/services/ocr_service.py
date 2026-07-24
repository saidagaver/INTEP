"""
app/services/ocr_service.py — v5 (Phase 2 §10): OCR Engine, as a separate module.

**Confidence**: `evaluate()` checks whether the OCR result's (`raw_text`,
`confidence`) confidence passes the configured threshold (`OCR_THRESHOLD`).

**Plate Correction / Character Replacement**: raw OCR text may ALWAYS fail
to match a valid plate format (confusion between visually similar
characters such as O/0, B/8, S/5). `generate_candidates()` tries these
substitution pairs (combinatorial, BUT bounded to a practical size since
real plates usually have only 1-2 ambiguous characters) to produce
validly-formatted CANDIDATES.

**Multiple OCR** (§10): `resolve_best_candidate()` selects the most
frequently repeated candidate (majority vote) among several (e.g. from 3
different OCR engines/frames).
"""
import itertools
from typing import Dict, List, Optional

from ..config import get_settings
from ..exceptions import LowConfidenceOCRException
from ..validators.plate import InvalidPlateError, normalize_plate

# Visually confusable character pairs (tried in both directions)
_CONFUSION_PAIRS = [("O", "0"), ("B", "8"), ("S", "5"), ("I", "1"), ("Z", "2"), ("G", "6")]


class OCRService:
    def __init__(self, ocr_version: str = "ocr-v3.0"):
        self.ocr_version = ocr_version

    def evaluate_confidence(self, confidence: float) -> None:
        threshold = get_settings().ocr_confidence_threshold
        if confidence < threshold:
            raise LowConfidenceOCRException(confidence, threshold)

    def generate_candidates(self, raw_text: str, max_candidates: int = 8) -> List[str]:
        """Starting from `raw_text`, tries the confusion pairs and returns
        ONLY the candidates that pass `normalize_plate()` (i.e. are in a
        valid FORMAT) — including itself, up to `max_candidates`."""
        candidates = {raw_text}
        chars = list(raw_text.upper())
        confusable_positions = [i for i, c in enumerate(chars) if any(c in pair for pair in _CONFUSION_PAIRS)]

        # Try the possible substitutions for each confusable position
        # (combinatorial, BUT real plates usually have 1-3 confusable
        # positions — bounded by 2^3=8).
        for positions_subset in itertools.chain.from_iterable(
            itertools.combinations(confusable_positions, r) for r in range(0, min(4, len(confusable_positions) + 1))
        ):
            variant = chars[:]
            for pos in positions_subset:
                for a, b in _CONFUSION_PAIRS:
                    if variant[pos] == a:
                        variant[pos] = b
                        break
                    elif variant[pos] == b:
                        variant[pos] = a
                        break
            candidates.add("".join(variant))

        valid = []
        for cand in candidates:
            try:
                valid.append(normalize_plate(cand))
            except InvalidPlateError:
                continue
            if len(valid) >= max_candidates:
                break
        # Type-safety hardening pass: this used to `return valid or None`,
        # secretly returning `None` on an empty result despite the
        # declared `-> List[str]` return type. The sole caller
        # (`workers/image_processing_worker.py`) already does `if
        # candidates:` before use, which treats `[]` exactly like `None`
        # — so a plain empty list is both the accurate type AND behaves
        # identically for every real call site.
        return valid

    def resolve_best_candidate(self, candidates: List[str]) -> Optional[str]:
        """Selects the MOST FREQUENTLY REPEATED result among several OCR
        results (e.g. from consecutive frames) (majority vote)."""
        if not candidates:
            return None
        counts: Dict[str, int] = {}
        for c in candidates:
            counts[c] = counts.get(c, 0) + 1
        return max(counts.items(), key=lambda kv: kv[1])[0]
