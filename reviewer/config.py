from __future__ import annotations
from typing import Any, Dict
import os, json

def load_config() -> Dict[str, Any]:
    path = "prbot.toml"
    if not os.path.exists(path):
        # sane defaults
        return {
            "tools": {"ruff": True, "bandit": True, "radon": True, "pip_audit": True, "coverage": True, "llm": True},
            "gates": {"max_bandit_severity": "HIGH", "max_ruff_violations": 100, "min_coverage": 0},
            "review": {"max_inline_comments": 5, "inline_from": "ruff,bandit", "truncate_patch_chars": 12000},
        }
    try:
        if hasattr(__import__("sys"), "version_info") and __import__("sys").version_info >= (3,11):
            import tomllib as tomli
        else:
            import tomli
        with open(path, "rb") as f:
            return tomli.load(f)
    except Exception as e:
        return {
            "tools": {"ruff": True, "bandit": True, "radon": True, "pip_audit": True, "coverage": True, "llm": True},
            "gates": {"max_bandit_severity": "HIGH", "max_ruff_violations": 100, "min_coverage": 0},
            "review": {"max_inline_comments": 5, "inline_from": "ruff,bandit", "truncate_patch_chars": 12000},
            "config_error": str(e),
        }

def sev_rank(s: str) -> int:
    order = {"NONE":0, "LOW":1, "MEDIUM":2, "HIGH":3}
    return order.get((s or "NONE").upper(), 0)
