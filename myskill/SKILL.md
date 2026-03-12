---
name: myskill
description: Persist durable information and reusable workflows learned from conversations inside the skill itself. Use when Codex needs to remember stable preferences, project context, decisions, paths, commands, follow-ups, conversation summaries, or when a chat produces a repeatable method, editing principle, debugging recipe, or task workflow that should become part of `myskill` for future sessions.
---

# MySkill

## Overview

Persist reusable conversation outcomes inside the skill itself.
Read existing files first, then update only the parts that will still matter in later sessions.

MySkill stores two different things:

- `references/memory.md`
  Skill-internal durable memory: preferences, skill operation context, commands, decisions, follow-ups, and dated summaries.
- `references/learned_skills.md`
  Approved reusable workflows learned from conversations: editing principles, troubleshooting playbooks, task recipes, and other repeatable methods.
- `references/pending_learned_skills.md`
  Auto-extracted candidate workflows that still require manual review before promotion.
- `references/rejected_learned_skills.md`
  Rejected candidate workflows kept for audit, comparison, and future re-review.

## Workflow

1. Filter the conversation.
- Keep stable preferences, recurring conventions, key paths, commands worth reusing, decisions, blockers, and next steps.
- Keep reusable skills only when the conversation produced a repeatable method that another future session could apply without needing the original chat.
- Keep project-specific status, implementation progress, and workspace notes out of `references/memory.md`; route them to session-memory files in the session working directory.
- Skip transient logs, one-off chatter, large raw outputs, and any secret or credential.

2. Read the target files.
- Open `references/memory.md` before writing memory.
- Open `references/learned_skills.md` before writing reusable workflows.
- Open `references/pending_learned_skills.md` when reviewing or promoting auto-extracted candidate workflows.
- For project/workspace state, use the sibling `session-memory` skill and its managed files outside this skill directory when that skill is installed.
- Avoid duplicating points that are already captured.

3. Update the right place.
- For long-lived preferences or evergreen context, update `## Stable Preferences`, `## Durable Context`, `## Key Paths`, `## Useful Commands`, `## Key Decisions`, or `## Open Follow-ups`.
- For task-specific outcomes, append a dated entry under `## Conversation Summaries`.
- For manually confirmed reusable methods, update `references/learned_skills.md` with a concise skill card that includes trigger phrases, scope, workflow, checks, pitfalls, commands, and references when useful.
- For auto-extracted candidate methods, write them to `references/pending_learned_skills.md` first and approve them only after review.
- Pending skill cards should keep source metadata such as `source_session_id`, `source_title`, `archived_at`, and `review_status`, plus review aids such as `confidence` and `evidence`, so review stays traceable.
- When a candidate is rejected, move it out of pending and archive it in `references/rejected_learned_skills.md` with rejection time and review note when available.
- For project/workspace state, let `session_memory.py capture --root <session-cwd>` maintain `AGENTS.md`, `HANDOFF.md`, `TODO.md`, and `.session-memory/state.json` in that workspace when the script exists; otherwise skip workspace capture instead of blocking the skill.
- Prefer using the helper script so categorization, deduplication, and formatting stay consistent:

```powershell
$skill = @{
  name = "论文修改原则"
  triggers = @("润色论文", "按意见改论文")
  applies_to = @("中文工科论文")
  workflow = @("先锁定原意和边界", "先修结构再润色表达")
  checks = @("术语统一")
  avoid = @("无依据扩写")
  commands = @()
  references = @()
} | ConvertTo-Json -Compress
$skill | Set-Content learned-skill.json -Encoding utf8

python scripts/update_memory.py `
  --title "Short task title" `
  --preference "Stable preference if any" `
  --context "Durable context if any" `
  --path "Important path" `
  --command "Reusable command" `
  --tag "workspace" `
  --summary "Useful reusable outcome" `
  --decision "Important decision if any" `
  --next-step "Follow-up action if any" `
  --reference "Path, command, or file worth revisiting" `
  --learned-skill-file learned-skill.json

python scripts/review_learned_skills.py --list
python scripts/review_learned_skills.py --approve "论文修改原则"
```

4. Verify the write.
- Re-open files after updating them.
- Keep entries concise, deduplicated, and written with absolute dates.

5. Compact when the history gets long.
- `update_memory.py` automatically compacts when the summary count exceeds the limit.
- Use `--compact` or lower `--max-summaries` when you want to force cleanup.

6. Recall learned skills when relevant.
- If the current task resembles a previously learned workflow, read only the matching entries from `references/learned_skills.md` and apply them.
- Prefer reading the smallest relevant subset instead of loading the full file when it grows.

7. Use the wrapper when PowerShell needs near-automatic save-on-exit behavior.
- `scripts/codex_auto_archive.py` launches interactive Codex, detects the touched session file, extracts only newly completed turns, summarizes them with `codex exec --ephemeral`, then writes:
  - skill-internal memory to `references/memory.md`
  - candidate workflows to `references/pending_learned_skills.md`
  - project/workspace state to session-memory files under the session working directory
- If an auto-extracted candidate skill name matches `references/rejected_learned_skills.md`, `scripts/codex_auto_archive.py` should lower its confidence and append a manual re-review hint before saving it to pending.
- `scripts/codex_auto_archive.py` resolves the Codex CLI in this order: `MYSKILL_CODEX_CMD`, `codex-raw`, `codex`. If none are available, stop with an actionable error instead of relying on a machine-specific fallback path.
- Review pending entries with `scripts/review_learned_skills.py` before merging them into `references/learned_skills.md`.
- Use `scripts/review_learned_skills.py --list --verbose` when you need the full pending card details before approval.
- Use the rejected archive as review context; if a pending card name has prior rejections, inspect why before approving.
- If a pending card name has prior rejections, require `--approve-note` to explain what changed before approving it again.
- Approval should be blocked when a pending card lacks source metadata, trigger/workflow content, confidence, or evidence.
- `scripts/review_learned_skills.py` should append an audit summary to `references/memory.md` when entries are approved or rejected.
- Keep `codex-raw` as the bypass command when you need the original CLI without archival side effects.

## Memory Layout

- `references/memory.md`
  - `## Stable Preferences`: user preferences that should persist.
  - `## Durable Context`: reusable skill-operation context, not project status.
  - `## Key Paths`: important file or directory paths.
  - `## Useful Commands`: reusable commands worth keeping.
  - `## Key Decisions`: lasting decisions that future sessions should know.
  - `## Open Follow-ups`: active next steps that have not been closed out.
  - `## Archived Insights`: deduplicated takeaways from older compacted summaries.
  - `## Conversation Summaries`: recent dated entries for completed conversations.
- `references/learned_skills.md`
  - `## Skill Entries`: approved reusable skill cards learned from conversations.
  - Read from here during task execution.
- `references/pending_learned_skills.md`
  - `## Skill Entries`: auto-extracted candidate skill cards awaiting review.
  - Promote or reject them before relying on them.
  - Keep source metadata, extraction confidence, and extraction evidence here; strip them when promoting to approved skills.
  - Each entry should stay short and operational.
- `references/rejected_learned_skills.md`
  - `## Skill Entries`: rejected candidate skill cards.
  - Keep source metadata, rejection time, review note, confidence, and evidence here for later comparison.
  - Do not use entries from here directly during task execution without a fresh re-review.
- Session-memory files in the session working directory
  - `AGENTS.md`, `HANDOFF.md`, `TODO.md`, `.session-memory/state.json`
  - Store project/workspace-specific progress outside this skill.
- `references/auto_archive_state.json`
  - Runtime state that tracks how many lines of each Codex session file have already been archived.

## Guardrails

- Do not save secrets, tokens, passwords, or private keys.
- Do not paste large command outputs or logs unless a distilled conclusion is insufficient.
- Do not write a summary when the conversation produced no reusable value.
- Do not save a learned skill unless it is reusable across future sessions.
- Do not pretend the model gained new weights or native capabilities; store explicit workflows, heuristics, and task recipes instead.
- Prefer updating existing bullets over adding near-duplicates.

## Resources

- `scripts/update_memory.py`
  Update categorized memory, merge learned skill cards, and compact old summaries.
- `scripts/codex_auto_archive.py`
  Wrap interactive Codex sessions and auto-archive newly completed turns into `memory.md` and `pending_learned_skills.md`.
- `scripts/review_learned_skills.py`
  Review pending skill cards and promote approved entries into `learned_skills.md`.
- `../session-memory/scripts/session_memory.py`
  Optional sibling dependency used to persist workspace-specific state outside this skill folder.
- `references/memory.md`
  Store only the durable memory of the skill itself.
- `references/learned_skills.md`
  Store approved reusable methods learned from conversations.
- `references/pending_learned_skills.md`
  Store auto-extracted candidate methods until they are reviewed.
- `references/rejected_learned_skills.md`
  Store rejected candidate methods together with rejection history.
- `references/auto_archive_state.json`
  Runtime state created on first wrapper run.
