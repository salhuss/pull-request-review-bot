from __future__ import annotations
from typing import Dict
import os

PROMPT_SYS = (
    "You are a strict, concise code reviewer. "
    "Output is terse, actionable, and prioritized. Rate complexity/readability 1–10."
)

PROMPT_USER = """Review this PR with context:

--- PATCH (truncated) ---
{patch}

--- STATIC SUMMARY ---
RUFF:
{ruff}

BANDIT:
{bandit}

RADON:
{radon}

PIP-AUDIT:
{pip_audit}

Write ONE comment with:
1) **Top risks/bugs** (bullets, max 6)
2) **Complexity**: X/10 and **Readability**: Y/10 (1–2 reasons each)
3) **Concrete fixes** (short code suggestions or exact commands)
4) **Nice-to-haves** (optional)
5) **Overall risk score** 0–100 where 100 = very risky, justify in one line.

Keep it under ~350 words. If patch is tiny or trivial, say 'LGTM with nits'.
"""

def review_with_llm(patch: str, static_summary: Dict[str, str], truncate_chars: int = 12000, llm_enabled: bool = True) -> str:
    content = PROMPT_USER.format(
        patch=(patch or "")[:truncate_chars],
        ruff=(static_summary.get("ruff") or "")[:3000],
        bandit=(static_summary.get("bandit") or "")[:2000],
        radon=(static_summary.get("radon") or "")[:1500],
        pip_audit=(static_summary.get("pip_audit") or "")[:1500],
    )
    if not llm_enabled or not os.getenv("OPENAI_API_KEY"):
        return ("(LLM disabled) Static checks summary:\n"
                f"RUFF:\n{static_summary.get('ruff','')}\n\n"
                f"BANDIT:\n{static_summary.get('bandit','')}\n\n"
                f"RADON:\n{static_summary.get('radon','')}\n\n"
                f"PIP-AUDIT:\n{static_summary.get('pip_audit','')}")

    from openai import OpenAI
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[{"role":"system","content":PROMPT_SYS},
                  {"role":"user","content":content}],
        temperature=0.2,
    )
    return resp.choices[0].message.content.strip()
