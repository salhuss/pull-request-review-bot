from __future__ import annotations
import os, requests, sys, re
from typing import List, Dict, Any, Optional

from .config import load_config, sev_rank
from .analyzers import (
    collect_changed_paths,
    summarize_static,
    inline_candidates,
    bandit_report,
    ruff_report,
    parse_coverage_xml,
)
from .llm import review_with_llm

GH_API = "https://api.github.com"

def gh_headers():
    return {"Authorization": f"token {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json"}

def get_pr(repo: str, pr_number: int) -> Dict[str, Any]:
    url = f"{GH_API}/repos/{repo}/pulls/{pr_number}"
    r = requests.get(url, headers=gh_headers()); r.raise_for_status()
    return r.json()

def get_files(repo: str, pr_number: int) -> List[Dict[str, Any]]:
    url = f"{GH_API}/repos/{repo}/pulls/{pr_number}/files?per_page=100"
    r = requests.get(url, headers=gh_headers()); r.raise_for_status()
    return r.json()

def head_sha(pr_obj: Dict[str, Any]) -> str:
    return pr_obj.get("head", {}).get("sha")

def get_patch(files: List[Dict[str, Any]]) -> str:
    patches = []
    for f in files:
        p = f.get("patch") or ""
        if p:
            patches.append(f"--- {f['filename']} ---\n{p}")
    return "\n\n".join(patches)

def post_comment(repo: str, pr_number: int, body: str):
    url = f"{GH_API}/repos/{repo}/issues/{pr_number}/comments"
    r = requests.post(url, headers=gh_headers(), json={"body": body[:65000]})
    r.raise_for_status()

def post_inline_review(repo: str, pr_number: int, commit_id: str, comments: List[Dict[str, Any]]):
    """
    Post a single review with multiple inline comments.
    Each item: {path, line, body}
    """
    if not comments:
        return
    url = f"{GH_API}/repos/{repo}/pulls/{pr_number}/reviews"
    payload = {
        "commit_id": commit_id,
        "event": "COMMENT",
        "comments": [{"path": c["path"], "side": "RIGHT", "line": int(c["line"]), "body": c["body"][:6000]} for c in comments],
    }
    r = requests.post(url, headers=gh_headers(), json=payload)
    # If inline fails (e.g., path/line mismatch), swallow and continue
    if r.status_code >= 300:
        try:
            post_comment(repo, pr_number, "Inline review failed; posting summary only.\n\n" + r.text[:2000])
        except Exception:
            pass

def gate_results(cfg: Dict[str, Any], bandit_issues: List, ruff_txt: str, coverage_pct: Optional[float]) -> Optional[str]:
    # bandit severity gate
    max_sev_allowed = (cfg.get("gates", {}) or {}).get("max_bandit_severity", "HIGH")
    if bandit_issues:
        worst = max((sev_rank(sev) for (_, _, sev, _) in bandit_issues), default=0)
        if worst > sev_rank(max_sev_allowed):
            return f"Gate failed: Bandit severity exceeds {max_sev_allowed}."
    # ruff count gate
    max_ruff = (cfg.get("gates", {}) or {}).get("max_ruff_violations", 100)
    ruff_count = len([1 for _ in (ruff_txt or "").splitlines() if _])
    if ruff_count > int(max_ruff):
        return f"Gate failed: Ruff violations {ruff_count} > {max_ruff}."
    # coverage gate
    min_cov = float((cfg.get("gates", {}) or {}).get("min_coverage", 0))
    if min_cov > 0 and (coverage_pct or 0) < min_cov:
        return f"Gate failed: coverage {coverage_pct:.1f}% < {min_cov:.1f}%."
    return None

def main():
    cfg = load_config()
    repo = os.environ["GITHUB_REPOSITORY"]
    pr_number = int(os.environ["PR_NUMBER"])
    pr = get_pr(repo, pr_number)
    files = get_files(repo, pr_number)
    changed_paths = collect_changed_paths([f["filename"] for f in files])
    head = head_sha(pr)

    # Static analysis
    static_summary = summarize_static(
        changed_paths,
        use_ruff=cfg["tools"].get("ruff", True),
        use_bandit=cfg["tools"].get("bandit", True),
        use_radon=cfg["tools"].get("radon", True),
        use_pip_audit=cfg["tools"].get("pip_audit", True),
    )

    # For gates & numbers
    _, bandit_issues = ([], [])
    if cfg["tools"].get("bandit", True) and changed_paths:
        _, bandit_issues = bandit_report(changed_paths)
    ruff_txt, _ = ("", [])
    if cfg["tools"].get("ruff", True) and changed_paths:
        ruff_txt, _ = ruff_report(changed_paths)

    coverage_pct = None
    if cfg["tools"].get("coverage", True):
        coverage_pct = parse_coverage_xml()

    # Inline review (best-effort)
    inlines = inline_candidates(
        changed_paths,
        max_n=int(cfg["review"].get("max_inline_comments", 5)),
        from_sources=str(cfg["review"].get("inline_from", "ruff,bandit")),
    )
    try:
        post_inline_review(repo, pr_number, head, inlines)
    except Exception:
        pass

    # Main LLM (or static) comment
    patch = get_patch(files)
    body = review_with_llm(
        patch=patch,
        static_summary=static_summary,
        truncate_chars=int(cfg["review"].get("truncate_patch_chars", 12000)),
        llm_enabled=bool(cfg["tools"].get("llm", True)),
    )

    # Nice header with quick facts
    header = []
    header.append("### 🤖 AI PR Review Bot")
    header.append(f"- Changed files: **{len(files)}** | Python files: **{len(changed_paths)}**")
    if coverage_pct is not None:
        header.append(f"- Coverage (from coverage.xml): **{coverage_pct:.1f}%**")
    if "pip_audit" in static_summary:
        # Extract vuln count
        m = re.search(r"Vulnerabilities:\s*(\d+)", static_summary["pip_audit"])
        if m:
            header.append(f"- Dependency vulns: **{m.group(1)}**")
    header.append("")
    full_body = "\n".join(header) + body + "\n\n---\n_Configure gates & tools in `prbot.toml`_"

    # Post
    try:
        post_comment(repo, pr_number, full_body)
    except Exception as e:
        # last resort
        print("Failed to post main comment:", e, file=sys.stderr)

    # Gates → fail job?
    gate_msg = gate_results(cfg, bandit_issues, ruff_txt, coverage_pct)
    if gate_msg:
        print(gate_msg, file=sys.stderr)
        sys.exit(1)  # fail the Action
    print("Posted PR review comment.")

if __name__ == "__main__":
    main()
