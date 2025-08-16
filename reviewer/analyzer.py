from __future__ import annotations
from typing import Dict, List
import subprocess
import json
import pathlib

def run_cmd(cmd: List[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout.strip()

def ruff_report(paths: List[str]) -> str:
    # Lint + format as text summary
    return run_cmd(["ruff", "check", "--quiet", *paths])

def bandit_report(paths: List[str]) -> str:
    out = run_cmd(["bandit", "-q", "-r", *paths, "-f", "json"])
    try:
        data = json.loads(out or "{}")
        issues = data.get("results", [])
        brief = []
        for i in issues[:50]:
            brief.append(f"{i.get('filename')}:{i.get('line_number')} [{i.get('test_id')}] {i.get('issue_text')}")
        return "\n".join(brief)
    except Exception:
        return out[:4000]

def radon_cc(paths: List[str]) -> str:
    # Cyclomatic complexity summary
    return run_cmd(["radon", "cc", "-s", "-a", *paths])

def collect_changed_paths(diff_files: List[str]) -> List[str]:
    # Filter to code files we care about (py for MVP)
    exts = {".py"}
    return [p for p in diff_files if pathlib.Path(p).suffix in exts]

def summarize_static(paths: List[str]) -> Dict[str, str]:
    if not paths:
        return {"ruff": "", "bandit": "", "radon": ""}
    return {
        "ruff": ruff_report(paths),
        "bandit": bandit_report(paths),
        "radon": radon_cc(paths),
    }
