---
name: session-memory
description: Persist project rules, handoff notes, and TODO state across terminal sessions by managing AGENTS.md, HANDOFF.md, TODO.md, and .session-memory/state.json. Use when the user wants the AI to remember preferences, save progress before closing the terminal, initialize project memory files, or restore context in a later session.
---

# Session Memory

## Overview

This skill externalizes "memory" into project files instead of relying on chat history. It keeps a small backing store in `.session-memory/state.json` and syncs managed blocks inside `AGENTS.md`, `HANDOFF.md`, and `TODO.md`.

## When to use

- The user says "remember this", "save this for next time", or asks why memory disappears after the terminal closes.
- A project needs a repeatable handoff workflow across sessions.
- You want to initialize or repair `AGENTS.md`, `HANDOFF.md`, and `TODO.md`.
- You want to summarize the current project state before starting new work.

## Workflow

1. Pick the project root.
- Default to the current working directory unless the user names a different folder.

2. Initialize the memory files once.
```powershell
python scripts/session_memory.py init --root <project-root>
```
- This creates `.session-memory/state.json`.
- If `AGENTS.md`, `HANDOFF.md`, or `TODO.md` already exist, the script preserves user content outside the managed `session-memory` blocks.

3. Capture stable preferences when the user wants lasting defaults.
```powershell
python scripts/session_memory.py capture --root <project-root> `
  --preference "Reply in Chinese" `
  --preference "Keep code comments concise"
```

4. Save a handoff before ending work.
```powershell
python scripts/session_memory.py capture --root <project-root> `
  --overview "Building the reporting pipeline" `
  --focus "Fix the retry logic in the API client" `
  --completed "Added timeout handling" `
  --next-step "Run integration tests" `
  --todo-now "Verify staging credentials" `
  --reference "src/api/client.py"
```

5. Restore context at the start of the next session.
```powershell
python scripts/session_memory.py restore --root <project-root>
```
- Read the output first, then continue the task.

6. Validate after writes.
```powershell
python scripts/session_memory.py validate --root <project-root>
```

## Commands

### `init`

Creates the backing store and ensures the three markdown files contain managed blocks. Use this at the beginning of a project or when repairing the memory scaffold.

Supported fields:
- `--project-name`
- `--overview`
- `--preference` (repeatable)

### `capture`

Updates the stored state and rewrites the managed sections in the markdown files.

Supported fields:
- `--project-name`
- `--overview`
- `--focus`
- `--notes`
- `--preference`
- `--completed`
- `--next-step`
- `--blocker`
- `--reference`
- `--todo-now`
- `--todo-later`
- `--done-recently`
- `--clear <field>` to reset stale data without overwriting the whole file

Use `capture` when the user asks to persist new progress, preferences, blockers, or next steps.

### `restore`

Prints the current state from `.session-memory/state.json`.

Options:
- default output: concise markdown summary for the next session
- `--format json`: machine-readable state dump

### `validate`

Checks that:
- `.session-memory/state.json` exists
- each managed markdown block exists
- the managed blocks match the current stored state

## Files managed

- `AGENTS.md`
  Stable preferences and working rules that should survive across sessions.
- `HANDOFF.md`
  Latest snapshot of focus, completed work, blockers, references, and notes.
- `TODO.md`
  Immediate and later action items, plus recently completed items.
- `.session-memory/state.json`
  Structured backing store used to render the managed markdown blocks.

## Guardrails

- Do not overwrite user-authored content outside the `session-memory` managed blocks.
- Keep the saved state concise and action-oriented.
- Validate after modifying the memory files.
- If the user wants fully automatic save-on-exit behavior, explain that this skill does not install shell hooks by itself; it standardizes the files and commands.
