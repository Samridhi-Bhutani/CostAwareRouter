"""Baseline definitions and their capabilities (used to explain comparisons fairly)."""
from __future__ import annotations

from typing import Dict

BASELINE_INFO: Dict[str, Dict[str, object]] = {
    "fixed_small": {"label": "Fixed Small Qwen", "family": "model-only", "tools": False, "retrieval": False,
                    "tiering": False, "escalation": False,
                    "note": "Every valid query goes to Small Qwen. Cannot ground answers or compute exactly."},
    "fixed_large": {"label": "Fixed Large Qwen", "family": "model-only", "tools": False, "retrieval": False,
                    "tiering": False, "escalation": False,
                    "note": "Every valid query goes to Large Qwen. No fallback if the model is missing."},
    "threshold": {"label": "Threshold-based routing", "family": "model-only", "tools": False, "retrieval": False,
                  "tiering": True, "escalation": False,
                  "note": "Complexity score vs θ selects Small or Large Qwen."},
    "tools_rag_rules": {"label": "Tools + RAG (fixed rule order)", "family": "tool- and retrieval-enabled",
                        "tools": True, "retrieval": True, "tiering": False, "escalation": False,
                        "note": "Tool if calculation, else RAG if any chunk passes the floor, else Small Qwen."},
    "full": {"label": "Full cost-aware router", "family": "tool- and retrieval-enabled", "tools": True,
             "retrieval": True, "tiering": True, "escalation": True,
             "note": "Guardrails, tools, retrieval with evidence thresholds, external sources, θ, validation and "
                     "one bounded escalation."},
}

FAIRNESS_NOTE = (
    "All baselines share the same guardrails (refusal of invalid, unsafe and out-of-scope queries), the same "
    "query set, hardware, model tags and decoding settings. Model-only baselines cannot call tools or retrieve "
    "evidence, so their routing accuracy on tool and retrieval queries is low by construction; compare them on "
    "answer quality, numerical correctness and resource use, not on routing accuracy alone."
)
