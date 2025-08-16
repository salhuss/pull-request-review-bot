# AI PR Review Bot

GitHub Action that auto-reviews PRs: runs static checks (ruff, bandit, radon) and posts a single concise comment with **risks**, **complexity & readability scores**, and **concrete fixes**. Optionally augments with LLM feedback.

## Setup
1. Add workflow: `.github/workflows/pr-review.yml` (see repo).
2. Add repo secret: `OPENAI_API_KEY` (optional to enable LLM).
3. Create PR — the bot will comment automatically.

## What it does (MVP)
- Lints and summarizes with ruff
- Security hints with bandit
- Cyclomatic complexity summary with radon
- Merges results + (optional) LLM feedback into one actionable PR comment

## Permissions
The workflow uses `pull-requests: write` to post a review comment.

## Notes
- Python-focused MVP (files ending in `.py`)
- Keeps comments short and useful; does not spam per-file threads
