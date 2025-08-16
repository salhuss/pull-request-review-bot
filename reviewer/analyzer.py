from __future__ import annotations
from typing import Dict, List, Tuple, Optional
import subprocess, json, pathlib, re

def run_cmd(cmd: List[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return (p.stdout or "").strip()

def ruff_report(paths: List[str]) -> Tuple[str, List[Tuple[str,int,str]]]:
    """
    Returns raw text and parsed issues [(path, line, msg)] for inline comments.
    """
    out = run_cmd(["ruff", "check", "--quiet", *paths])
    issues: List[Tuple[str,int,str]] = []
    # Ruff default output lines like: file.py:12:5 F401 [message...]
    for line in out.splitlines():
        m = re.match(r"(.+?):(\d+):\d+\s+([A-Z]\d{3})\s+(.*)", line)
        if m:
            issues.append((m.group(1), int(m.group(2)), f"{m.group(3)} {m.group(4)}"))
    return out, issues

def bandit_report(paths: List[str]) -> Tuple[str, List[Tuple[str,int,str,str]]]:
    out = run_cmd(["bandit", "-q", "-r", *paths, "-f", "json"])
    issues: List[Tuple[str,int,str,str]] = []
    try:
        data = json.loads(out or "{}")
        for i in data.get("results", [])[:200]:
            issues.append((i.get("filename"), int(i.get("line_number") or 1),
                           i.get("issue_severity","LOW"), f"[{i.get('test_id')}] {i.get('issue_text')}"))
    except Exception:
        pass
    # Build brief
    brief = []
    try:
        for (f, ln, sev, msg) in issues:
            brief.append(f"{f}:{ln} ({sev}) {msg}")
    except Exception:
        brief = [out[:4000]]
    return "\n".join(brief), issues

def radon_cc(paths: List[str]) -> str:
    return run_cmd(["radon", "cc", "-s", "-a", *paths])

def pip_audit() -> Tuple[str, int]:
    """
    Returns (text_report, vuln_count). Non-zero vuln_count means issues found.
    """
    out = run_cmd(["pip-audit", "-f", "json"])
    try:
        data = json.loads(out or "[]")
        if isinstance(data, dict) and "dependencies" in data:
            vulns = sum(len(dep.get("vulns", [])) for dep in data.get("dependencies", []))
        elif isinstance(data, list):
            vulns = sum(len(dep.get("vulns", [])) for dep in data)
        else:
            vulns = 0
        return out[:8000], int(vulns)
    except Exception:
        return out[:2000], 0

def parse_coverage_xml(path: str = "coverage.xml") -> Optional[float]:
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(path)
        root = tree.getroot()
        # Cobertura schema: root.attrib['line-rate'] (0..1)
        rate = root.attrib.get("line-rate")
        if rate is not None:
            return float(rate) * 100.0
        # Coverage.py schema: find 'lines-valid' & 'lines-covered'
        lv = root.attrib.get("lines-valid"); lc = root.attrib.get("lines-covered")
        if lv and lc:
            lv, lc = float(lv), float(lc)
            if lv > 0:
                return (lc / lv) * 100.0
    except Exception:
        return None
    return None

def collect_changed_paths(diff_files: List[str]) -> List[str]:
    exts = {".py"}
    return [p for p in diff_files if pathlib.Path(p).suffix in exts]

def summarize_static(paths: List[str], use_ruff=True, use_bandit=True, use_radon=True, use_pip_audit=True) -> Dict[str, str]:
    summary: Dict[str,str] = {}
    if paths and use_ruff:
        ruff_txt, _ = ruff_report(paths)
        summary["ruff"] = ruff_txt
    if paths and use_bandit:
        bandit_txt, _ = bandit_report(paths)
        summary["bandit"] = bandit_txt
    if paths and use_radon:
        summary["radon"] = radon_cc(paths)
    if use_pip_audit:
        pa_txt, vulns = pip_audit()
        summary["pip_audit"] = f"Vulnerabilities: {vulns}\n{pa_txt}"
    return summary

def inline_candidates(paths: List[str], max_n: int, from_sources: str) -> List[Dict]:
    """
    Produce up to max_n inline comments candidates with (path, line, body).
    """
    sources = {s.strip() for s in (from_sources or "").split(",") if s.strip()}
    comments: List[Dict] = []
    if paths:
        if "ruff" in sources:
            _, issues = ruff_report(paths)
            for p, ln, msg in issues[:max_n]:
                comments.append({"path": p, "line": ln, "body": f"Ruff: {msg}\n\n```suggestion\n# Consider running: ruff check --fix {p}\n```\n"})
                if len(comments) >= max_n: return comments
        if "bandit" in sources:
            _, issues = bandit_report(paths)
            for p, ln, sev, msg in issues[:max_n]:
                comments.append({"path": p, "line": ln, "body": f"Bandit ({sev}): {msg}\n\n_If justified, add a `# nosec` with rationale, or refactor to a safe pattern._"})
                if len(comments) >= max_n: return comments
    return comments
