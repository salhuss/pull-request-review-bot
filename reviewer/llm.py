from __future__ import annotations
from typing import Dict
import os

PROMPT_SYS = (
    "You are a strict, concise code reviewer. "
    "You produce actionable feedback with examples, and rate complexity/readability from 1-10."
)

PROMPT_USER = """Review this PR patch and static analysis:

--- PATCH (truncated if big) ---
{patch}

--- RUFF ---
{ruff}

--- BANDIT ---
{bandit}

--- RADON (complexity) ---
{radon}

Write ONE comment with:
1) **Top risks/bugs** (bullets, max 6)
2) **Complexity**: X/10 and **Readability**: Y/10, with 1–2 reasons each
3) **Concrete fixes**: short code suggestions or commands (ruff, bandit suppressions only if warranted)
4) **Nice-to-haves** (optional)

Be terse but helpful. If patch is minor, say 'LGTM with nits'.
"""

def review_with_llm(patch: str, static_summary: Dict[str, str]) -> str:
    api = os.getenv("OPENAI_API_KEY")
    if not api:
        return ("(No OPENAI_API_KEY) Static checks only:\n"
                f"RUFF:\n{static_summary.get('ruff','')}\n\n"
                f"BANDIT:\n{static_summary.get('bandit','')}\n\n"
                f"RADON:\n{static_summary.get('radon','')}\n")

    from openai import OpenAI
    client = OpenAI(api_key=api)
    content = PROMPT_USER.format(
        patch=patch[:12000],
        ruff=(static_summary.get("ruff") or "")[:4000],
        bandit=(static_summary.get("bandit") or "")[:4000],
        radon=(static_summary.get("radon") or "")[:4000],
    )
    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[{"role":"system","content":PROMPT_SYS},
                  {"role":"user","content":content}],
        temperature=0.2,
    )
    return resp.choices[0].message.content.strip()
