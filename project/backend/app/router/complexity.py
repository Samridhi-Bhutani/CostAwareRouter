"""Single feature-based complexity score s(q) in [0, 100], used on every path.

s(q) = base
     + min(word_cap,         per_word × words)
     + min(sub_question_cap, per_sub_question × (sub_questions − 1))
     + min(reasoning_cap,    per_reasoning_cue × distinct analysis cues)
     + analysis_opening_bonus  if the query opens with an analysis verb (analyse, evaluate, why, how would …)
     + multi_source            if more than one document is attached or the query asks to compare sources
     + numbers                 if the query contains figures
clamped to [0, 100]. Weights live in config (ComplexityWeights) and are reported with each decision.
A definition-style query has its reasoning and opening terms set to zero.
"""
from __future__ import annotations

import re
from typing import Dict

from ..config import get_settings
from .features import QueryFeatures


def complexity_score(f: QueryFeatures, threshold: float | None = None) -> Dict[str, object]:
    s = get_settings()
    w = s.complexity_weights
    th = s.complexity_threshold if threshold is None else float(threshold)

    word_pts = min(w.word_cap, w.per_word * f.word_count)
    subq_pts = min(w.sub_question_cap, w.per_sub_question * max(0, f.sub_questions - 1))
    cues = 0 if f.is_definition else len(set(f.analysis_cues))
    reason_pts = min(w.reasoning_cap, w.per_reasoning_cue * cues)
    open_pts = w.analysis_opening_bonus if (f.opens_with_analysis and not f.is_definition) else 0.0
    multi = f.attached_docs > 1 or bool(re.search(r"\b(?:across|between)\s+(?:the\s+)?(?:documents|reports|sources)\b|"
                                                  r"\bcompare\s+(?:the\s+)?(?:reports|documents|releases)\b",
                                                  f.text.lower()))
    multi_pts = w.multi_source if multi else 0.0
    num_pts = w.numbers if f.has_numbers else 0.0
    raw = w.base + word_pts + subq_pts + reason_pts + open_pts + multi_pts + num_pts
    score = round(max(0.0, min(100.0, raw)), 1)
    return {
        "score": score,
        "threshold": th,
        "is_complex": score >= th,
        "breakdown": {
            "base": w.base, "words": f.word_count, "word_points": round(word_pts, 1),
            "sub_questions": f.sub_questions, "sub_question_points": round(subq_pts, 1),
            "analysis_cues": sorted(set(f.analysis_cues)) if not f.is_definition else [],
            "reasoning_points": round(reason_pts, 1), "analysis_opening_points": open_pts,
            "multi_source": multi, "multi_source_points": multi_pts, "numbers_points": num_pts,
        },
        "weights": w.model_dump(),
    }
