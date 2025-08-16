from __future__ import annotations
import os, requests
from typing import List
from .analyzers import collect_changed_paths, summarize_static
from .llm import review_with_llm

GH_API = "https://api.github.com"

def gh_headers():
    return {"Authorization": f"token {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json"}

def get_files(repo: str, pr_number: int) -> List[str]:
    url = f"{GH_API}/repos/{repo}/pulls/{pr_number}/files?per_page=100"
    r = requests.get(url, headers=gh_headers())
    r.raise_for_status()
    return [f["filename"] for f in r.json()]

def get_patch(repo: str, pr_number: int) -> str:
    # Concatenate patches for changed files (truncated)
    url = f"{GH_API}/repos/{repo}/pulls/{pr_number}/files?per_page=100"
    r = requests.get(url, headers=gh_headers())
    r.raise_for_status()
    patches = []
    for f in r.json():
        p = f.get("patch") or ""
        if p:
            patches.append(f"--- {f['filename']} ---\n{p}")
    return "\n\n".join(patches)

def post_comment(repo: str, pr_number: int, body: str):
    url = f"{GH_API}/repos/{repo}/issues/{pr_number}/comments"
    r = requests.post(url, headers=gh_headers(), json={"body": body[:65000]})
    r.raise_for_status()

def main():
    repo = os.environ["GITHUB_REPOSITORY"]     # e.g. user/repo
    pr_number = int(os.environ["PR_NUMBER"])
    print(f"Reviewing PR #{pr_number} in {repo}")

    files = get_files(repo, pr_number)
    code_paths = collect_changed_paths(files)
    static_summary = summarize_static(code_paths)

    patch = get_patch(repo, pr_number)
    review = review_with_llm(patch, static_summary)

    # Add a small header footer
    body = (
        "### 🤖 AI PR Review Bot\n"
        + review
        + "\n\n---\n_This is an automated review (MVP). Set `OPENAI_API_KEY` secret to enable LLM._"
    )
    post_comment(repo, pr_number, body)
    print("Posted PR review comment.")

if __name__ == "__main__":
    main()
