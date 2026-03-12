#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import update_memory

CODEX_CMD_ENV = "MYSKILL_CODEX_CMD"
WRAPPER_ACTIVE_ENV = "MYSKILL_WRAPPER_ACTIVE"
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_MEMORY_FILE = SKILL_DIR / "references" / "memory.md"
DEFAULT_PENDING_SKILLS_FILE = SKILL_DIR / "references" / "pending_learned_skills.md"
DEFAULT_REJECTED_SKILLS_FILE = SKILL_DIR / "references" / "rejected_learned_skills.md"
DEFAULT_STATE_FILE = SKILL_DIR / "references" / "auto_archive_state.json"
UPDATE_MEMORY_SCRIPT = SCRIPT_DIR / "update_memory.py"
SESSION_MEMORY_SCRIPT = SKILL_DIR.parent / "session-memory" / "scripts" / "session_memory.py"
SESSION_ROOT = Path.home() / ".codex" / "sessions"
STATE_VERSION = 1
MAX_TURNS = 12
MAX_USER_CHARS = 1200
MAX_ASSISTANT_CHARS = 2600
MAX_TRANSCRIPT_CHARS = 28000
INTERACTIVE_SUBCOMMANDS = {"resume", "fork"}
NONINTERACTIVE_SUBCOMMANDS = {
    "app-server",
    "apply",
    "cloud",
    "completion",
    "debug",
    "exec",
    "features",
    "help",
    "login",
    "logout",
    "mcp",
    "mcp-server",
    "review",
    "sandbox",
}
OPTIONS_WITH_VALUE = {
    "-a",
    "-C",
    "-c",
    "-i",
    "-m",
    "-o",
    "-p",
    "-s",
    "--add-dir",
    "--ask-for-approval",
    "--cd",
    "--color",
    "--config",
    "--disable",
    "--enable",
    "--image",
    "--local-provider",
    "--model",
    "--output-last-message",
    "--output-schema",
    "--profile",
    "--sandbox",
}


@dataclass
class SessionDelta:
    session_path: Path
    session_id: str
    cwd: Path
    turns: list[dict[str, str]]
    processed_line_count: int


@dataclass
class RejectedHistoryLookup:
    counts_by_name: dict[str, int]
    latest_by_name: dict[str, update_memory.LearnedSkillEntry]
    counts_by_signature: dict[str, int]
    latest_by_signature: dict[str, update_memory.LearnedSkillEntry]


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        description="Wrap Codex interactive sessions and auto-archive durable memory plus learned skills into myskill.",
    )
    parser.add_argument(
        "--myskill-archive-session",
        dest="archive_session",
        help="Archive a specific session file without launching Codex.",
    )
    parser.add_argument(
        "--myskill-state-file",
        dest="state_file",
        default=str(DEFAULT_STATE_FILE),
        help="Override the archive state file path.",
    )
    parser.add_argument(
        "--myskill-memory-file",
        dest="memory_file",
        default=str(DEFAULT_MEMORY_FILE),
        help="Override the myskill memory file path.",
    )
    parser.add_argument(
        "--myskill-pending-skills-file",
        dest="pending_skills_file",
        default=str(DEFAULT_PENDING_SKILLS_FILE),
        help="Override the myskill pending learned skills file path.",
    )
    parser.add_argument(
        "--myskill-rejected-skills-file",
        dest="rejected_skills_file",
        default=str(DEFAULT_REJECTED_SKILLS_FILE),
        help="Override the myskill rejected learned skills file path.",
    )
    parser.add_argument(
        "--myskill-no-archive",
        dest="no_archive",
        action="store_true",
        help="Launch Codex but skip automatic archival.",
    )
    parser.add_argument(
        "--myskill-debug",
        dest="debug",
        action="store_true",
        help="Print extra debug details.",
    )
    return parser.parse_known_args(argv)


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": STATE_VERSION, "sessions": {}}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"version": STATE_VERSION, "sessions": {}}

    sessions = data.get("sessions")
    if not isinstance(sessions, dict):
        sessions = {}
    return {"version": STATE_VERSION, "sessions": sessions}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def snapshot_sessions() -> dict[str, int]:
    if not SESSION_ROOT.exists():
        return {}

    snapshot: dict[str, int] = {}
    for session_path in SESSION_ROOT.rglob("*.jsonl"):
        try:
            snapshot[str(session_path.resolve())] = session_path.stat().st_mtime_ns
        except OSError:
            continue
    return snapshot


def touched_sessions(before: dict[str, int], start_ns: int) -> list[Path]:
    after = snapshot_sessions()
    candidates: list[tuple[int, Path]] = []
    for raw_path, mtime_ns in after.items():
        if mtime_ns >= start_ns or before.get(raw_path) != mtime_ns:
            candidates.append((mtime_ns, Path(raw_path)))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in candidates]


def detect_subcommand(args: list[str]) -> str | None:
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in {"-h", "--help", "-V", "--version"}:
            return "help"
        if arg == "--":
            return None
        if arg in OPTIONS_WITH_VALUE:
            index += 2
            continue
        if arg.startswith("--") and "=" in arg:
            index += 1
            continue
        if arg.startswith("-"):
            index += 1
            continue
        if arg in INTERACTIVE_SUBCOMMANDS or arg in NONINTERACTIVE_SUBCOMMANDS:
            return arg
        return None
    return None


def should_archive_invocation(args: list[str]) -> bool:
    if not args:
        return True
    if any(arg in {"-h", "--help", "-V", "--version"} for arg in args):
        return False
    subcommand = detect_subcommand(args)
    if subcommand in NONINTERACTIVE_SUBCOMMANDS:
        return False
    return True


def run_codex(args: list[str]) -> int:
    completed = subprocess.run([resolve_codex_cmd(), *args], cwd=str(Path.cwd()), env=child_env())
    return completed.returncode


def resolve_codex_cmd() -> str:
    override = os.environ.get(CODEX_CMD_ENV, "").strip()
    candidates = [
        override,
        shutil.which("codex-raw"),
        shutil.which("codex-raw.cmd"),
        shutil.which("codex"),
        shutil.which("codex.cmd"),
    ]
    for candidate in candidates:
        if candidate:
            resolved = Path(candidate).resolve()
            if resolved == Path(__file__).resolve():
                raise RuntimeError(
                    "Resolved Codex command points to codex_auto_archive.py itself. "
                    f"Set {CODEX_CMD_ENV} to the real Codex CLI or use codex-raw."
                )
            return candidate
    raise RuntimeError(
        f"Could not resolve the Codex CLI. Set {CODEX_CMD_ENV} or ensure codex/codex-raw is on PATH."
    )


def child_env() -> dict[str, str]:
    env = dict(os.environ)
    env[WRAPPER_ACTIVE_ENV] = "1"
    return env


def normalize_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().split())


def clip_text(value: str, limit: int) -> str:
    cleaned = value.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "..."


def session_key(path: Path) -> str:
    return str(path.resolve())


def extract_delta(path: Path, state: dict[str, Any]) -> SessionDelta | None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    previous = state["sessions"].get(session_key(path), {})
    processed_line_count = int(previous.get("processed_line_count", 0) or 0)
    if processed_line_count < 0 or processed_line_count > len(lines):
        processed_line_count = 0

    session_id = ""
    session_cwd = Path.cwd()
    if lines:
        try:
            first = json.loads(lines[0])
            if first.get("type") == "session_meta":
                payload = first.get("payload", {})
                session_id = normalize_text(payload.get("id"))
                cwd_text = normalize_text(payload.get("cwd"))
                if cwd_text:
                    session_cwd = Path(cwd_text)
        except json.JSONDecodeError:
            pass

    turns: list[dict[str, str]] = []
    current_user = ""
    last_completed_line = processed_line_count

    for line_number in range(processed_line_count, len(lines)):
        try:
            record = json.loads(lines[line_number])
        except json.JSONDecodeError:
            continue

        if record.get("type") != "event_msg":
            continue

        payload = record.get("payload", {})
        event_type = payload.get("type")
        if event_type == "user_message":
            current_user = normalize_text(payload.get("message"))
            continue
        if event_type != "task_complete":
            continue

        assistant_message = normalize_text(payload.get("last_agent_message"))
        if not current_user and not assistant_message:
            continue
        turns.append({"user": current_user, "assistant": assistant_message})
        current_user = ""
        last_completed_line = line_number + 1

    return SessionDelta(
        session_path=path,
        session_id=session_id,
        cwd=session_cwd,
        turns=turns,
        processed_line_count=last_completed_line,
    )


def format_transcript(turns: list[dict[str, str]]) -> str:
    selected = turns[-MAX_TURNS:]
    blocks: list[str] = []
    for index, turn in enumerate(selected, start=1):
        user_text = clip_text(turn.get("user", ""), MAX_USER_CHARS) or "(empty)"
        assistant_text = clip_text(turn.get("assistant", ""), MAX_ASSISTANT_CHARS) or "(empty)"
        blocks.append(
            "\n".join(
                [
                    f"Turn {index}",
                    f"User: {user_text}",
                    f"Final assistant answer: {assistant_text}",
                ]
            )
        )

    transcript = "\n\n".join(blocks)
    if len(transcript) <= MAX_TRANSCRIPT_CHARS:
        return transcript
    return transcript[-MAX_TRANSCRIPT_CHARS:]


def archive_schema() -> dict[str, Any]:
    learned_skill_schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "triggers": {"type": "array", "items": {"type": "string"}},
            "applies_to": {"type": "array", "items": {"type": "string"}},
            "workflow": {"type": "array", "items": {"type": "string"}},
            "checks": {"type": "array", "items": {"type": "string"}},
            "avoid": {"type": "array", "items": {"type": "string"}},
            "commands": {"type": "array", "items": {"type": "string"}},
            "references": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "integer", "minimum": 1, "maximum": 5},
            "evidence": {"type": "string"},
        },
        "required": [
            "name",
            "triggers",
            "applies_to",
            "workflow",
            "checks",
            "avoid",
            "commands",
            "references",
            "confidence",
            "evidence",
        ],
        "additionalProperties": False,
    }
    workspace_memory_schema = {
        "type": "object",
        "properties": {
            "overview": {"type": "string"},
            "focus": {"type": "string"},
            "notes": {"type": "string"},
            "completed": {"type": "array", "items": {"type": "string"}},
            "next_steps": {"type": "array", "items": {"type": "string"}},
            "blockers": {"type": "array", "items": {"type": "string"}},
            "references": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "overview",
            "focus",
            "notes",
            "completed",
            "next_steps",
            "blockers",
            "references",
        ],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "should_save": {"type": "boolean"},
            "title": {"type": "string"},
            "stable_preferences": {"type": "array", "items": {"type": "string"}},
            "durable_context": {"type": "array", "items": {"type": "string"}},
            "key_paths": {"type": "array", "items": {"type": "string"}},
            "useful_commands": {"type": "array", "items": {"type": "string"}},
            "key_decisions": {"type": "array", "items": {"type": "string"}},
            "open_follow_ups": {"type": "array", "items": {"type": "string"}},
            "summary_points": {"type": "array", "items": {"type": "string"}},
            "references": {"type": "array", "items": {"type": "string"}},
            "learned_skills": {"type": "array", "items": learned_skill_schema},
            "workspace_memory": workspace_memory_schema,
        },
        "required": [
            "should_save",
            "title",
            "stable_preferences",
            "durable_context",
            "key_paths",
            "useful_commands",
            "key_decisions",
            "open_follow_ups",
            "summary_points",
            "references",
            "learned_skills",
            "workspace_memory",
        ],
        "additionalProperties": False,
    }


def build_archive_prompt(delta: SessionDelta) -> str:
    transcript = format_transcript(delta.turns)
    session_id = delta.session_id or delta.session_path.stem
    return (
        "You are summarizing a Codex session into durable memory and reusable learned skills for later reuse.\n"
        "Extract only information that is still useful in future sessions.\n"
        "If the session contains no durable value and no reusable workflow, set should_save to false and keep every array empty.\n"
        "Write every string value in Chinese.\n"
        "Never include secrets, tokens, passwords, private keys, or large raw logs.\n"
        "Prefer concise items with no duplicates.\n"
        "For key_paths, keep only file or directory paths.\n"
        "For useful_commands, keep commands that are worth rerunning verbatim.\n"
        "For key_decisions, keep decisions or conclusions that future sessions should know.\n"
        "For open_follow_ups, keep only still-open next steps.\n"
        "For summary_points, keep reusable outcomes from this session.\n"
        "Do not put project-specific status, temporary implementation state, or task progress into the myskill memory fields.\n"
        "Put project/workspace status into workspace_memory instead.\n"
        "workspace_memory should describe the current working directory session for session-memory capture.\n"
        "For learned_skills, only include repeatable methods that another future Codex session could follow.\n"
        "A learned skill is not a generic fact; it is a stable workflow, editing principle, debugging recipe, or task playbook.\n"
        "Each learned skill should stay short and operational, and usually there should be at most three per session.\n"
        "For each learned skill, set confidence to an integer from 1 to 5.\n"
        "For each learned skill, write evidence as one short Chinese sentence explaining why it is reusable.\n"
        "The title should be a short Chinese phrase, ideally under 16 characters.\n\n"
        f"Session id: {session_id}\n"
        f"Session cwd: {delta.cwd}\n"
        f"Completed turns in scope: {len(delta.turns)}\n\n"
        "Conversation transcript:\n"
        f"{transcript}\n"
    )


def unique_strings(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    deduped: list[str] = []
    for value in values:
        item = normalize_text(value)
        if item and item not in deduped:
            deduped.append(item)
    return deduped


def normalize_skill_name(value: str) -> str:
    return normalize_text(value).lower()


def learned_skill_signature_from_mapping(raw: dict[str, Any]) -> str:
    return update_memory.learned_skill_signature_fields(
        unique_strings(raw.get("triggers")),
        unique_strings(raw.get("applies_to")),
        unique_strings(raw.get("workflow")),
    )


def normalize_learned_skill(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None

    name = normalize_text(raw.get("name"))
    if not name:
        return None

    entry = {
        "name": name,
        "triggers": unique_strings(raw.get("triggers")),
        "applies_to": unique_strings(raw.get("applies_to")),
        "workflow": unique_strings(raw.get("workflow")),
        "checks": unique_strings(raw.get("checks")),
        "avoid": unique_strings(raw.get("avoid")),
        "commands": unique_strings(raw.get("commands")),
        "references": unique_strings(raw.get("references")),
        "confidence": update_memory.parse_confidence_value(raw.get("confidence")),
        "evidence": normalize_text(raw.get("evidence")),
    }
    if not any(
        [
            entry["triggers"],
            entry["applies_to"],
            entry["workflow"],
            entry["checks"],
            entry["avoid"],
            entry["commands"],
            entry["references"],
        ]
    ):
        return None
    return entry


def _unique_learned_skills_legacy(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []

    merged: list[dict[str, Any]] = []
    index_by_name: dict[str, int] = {}
    for value in values:
        entry = normalize_learned_skill(value)
        if not entry:
            continue
        key = normalize_skill_name(entry["name"])
        if key not in index_by_name:
            index_by_name[key] = len(merged)
            merged.append(entry)
            continue
        current = merged[index_by_name[key]]
        for field in ["triggers", "applies_to", "workflow", "checks", "avoid", "commands", "references"]:
            current[field] = unique_strings(current[field] + entry[field])
        current["confidence"] = max(current["confidence"], entry["confidence"])
        if entry["evidence"] and entry["evidence"] != current["evidence"]:
            if current["evidence"]:
                current["evidence"] = f"{current['evidence']}；{entry['evidence']}"
            else:
                current["evidence"] = entry["evidence"]
    return merged


def unique_learned_skills(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []

    merged: list[dict[str, Any]] = []
    index_by_name: dict[str, int] = {}
    for value in values:
        entry = normalize_learned_skill(value)
        if not entry:
            continue
        key = normalize_skill_name(entry["name"])
        if key not in index_by_name:
            index_by_name[key] = len(merged)
            merged.append(entry)
            continue
        current = merged[index_by_name[key]]
        for field in ["triggers", "applies_to", "workflow", "checks", "avoid", "commands", "references"]:
            current[field] = unique_strings(current[field] + entry[field])
        current["confidence"] = max(current["confidence"], entry["confidence"])
        if entry["evidence"] and entry["evidence"] != current["evidence"]:
            if current["evidence"]:
                current["evidence"] = f"{current['evidence']}；{entry['evidence']}"
            else:
                current["evidence"] = entry["evidence"]
    return merged


def normalize_workspace_memory(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {
            "overview": "",
            "focus": "",
            "notes": "",
            "completed": [],
            "next_steps": [],
            "blockers": [],
            "references": [],
        }
    return {
        "overview": normalize_text(raw.get("overview")),
        "focus": normalize_text(raw.get("focus")),
        "notes": normalize_text(raw.get("notes")),
        "completed": unique_strings(raw.get("completed")),
        "next_steps": unique_strings(raw.get("next_steps")),
        "blockers": unique_strings(raw.get("blockers")),
        "references": unique_strings(raw.get("references")),
    }


def has_workspace_memory(value: dict[str, Any]) -> bool:
    return any(
        [
            value.get("overview"),
            value.get("focus"),
            value.get("notes"),
            value.get("completed"),
            value.get("next_steps"),
            value.get("blockers"),
            value.get("references"),
        ]
    )


def attach_skill_metadata(
    skills: list[dict[str, Any]],
    session_id: str,
    source_title: str,
    archived_at: str,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for skill in skills:
        entry = dict(skill)
        entry["source_session_id"] = session_id
        entry["source_title"] = source_title
        entry["archived_at"] = archived_at
        entry["review_status"] = "pending"
        result.append(entry)
    return result


def load_rejected_skill_entries(path: Path) -> list[update_memory.LearnedSkillEntry]:
    if not path.exists():
        return []
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return []
    _, _, entries = update_memory.parse_learned_skills(content)
    return entries


def rejected_history_index(
    entries: list[update_memory.LearnedSkillEntry],
) -> RejectedHistoryLookup:
    counts_by_name: dict[str, int] = {}
    latest_by_name: dict[str, update_memory.LearnedSkillEntry] = {}
    counts_by_signature: dict[str, int] = {}
    latest_by_signature: dict[str, update_memory.LearnedSkillEntry] = {}
    for entry in entries:
        key = normalize_skill_name(entry.name)
        if not key:
            key = ""
        next_key = (entry.reviewed_at, entry.archived_at)
        if key:
            counts_by_name[key] = counts_by_name.get(key, 0) + 1
            current = latest_by_name.get(key)
            current_key = (
                current.reviewed_at if current else "",
                current.archived_at if current else "",
            )
            if current is None or next_key > current_key:
                latest_by_name[key] = entry

        signature = update_memory.learned_skill_signature(entry)
        if not signature:
            continue
        counts_by_signature[signature] = counts_by_signature.get(signature, 0) + 1
        current = latest_by_signature.get(signature)
        current_key = (
            current.reviewed_at if current else "",
            current.archived_at if current else "",
        )
        next_key = (entry.reviewed_at, entry.archived_at)
        if current is None or next_key > current_key:
            latest_by_signature[signature] = entry
    return RejectedHistoryLookup(
        counts_by_name=counts_by_name,
        latest_by_name=latest_by_name,
        counts_by_signature=counts_by_signature,
        latest_by_signature=latest_by_signature,
    )


def match_rejected_history(
    skill: dict[str, Any],
    lookup: RejectedHistoryLookup,
) -> tuple[int, update_memory.LearnedSkillEntry | None, str]:
    key = normalize_skill_name(skill.get("name", ""))
    if key and key in lookup.counts_by_name:
        return lookup.counts_by_name[key], lookup.latest_by_name.get(key), "name"

    signature = learned_skill_signature_from_mapping(skill)
    if signature and signature in lookup.counts_by_signature:
        return lookup.counts_by_signature[signature], lookup.latest_by_signature.get(signature), "signature"

    return 0, None, ""


def apply_rejected_history(
    learned_skills: list[dict[str, Any]],
    rejected_entries: list[update_memory.LearnedSkillEntry],
) -> list[dict[str, Any]]:
    lookup = rejected_history_index(rejected_entries)
    adjusted: list[dict[str, Any]] = []
    for skill in learned_skills:
        entry = dict(skill)
        rejected_count, rejected_entry, match_type = match_rejected_history(entry, lookup)
        if not rejected_entry:
            adjusted.append(entry)
            continue

        confidence = update_memory.parse_confidence_value(entry.get("confidence"))
        entry["confidence"] = max(1, confidence - 1) if confidence else 1

        history_label = f"命中过往拒绝历史 {rejected_count} 次"
        if match_type == "signature":
            history_label += "（相似内容签名）"
        history_parts = [history_label]
        if rejected_entry.reviewed_at:
            history_parts.append(f"最近拒绝时间 {rejected_entry.reviewed_at}")
        if rejected_entry.review_note:
            history_parts.append(f"最近拒绝备注 {rejected_entry.review_note}")
        history_note = "；".join(history_parts) + "；需人工复审。"

        evidence = normalize_text(entry.get("evidence"))
        if history_note not in evidence:
            entry["evidence"] = f"{evidence}；{history_note}" if evidence else history_note
        adjusted.append(entry)
    return adjusted


def fallback_title(delta: SessionDelta) -> str:
    if not delta.turns:
        return "Codex session"
    first_user = delta.turns[0].get("user", "").replace("\n", " ").strip()
    if not first_user:
        return "Codex session"
    return clip_text(first_user, 16)


def summarize_delta(delta: SessionDelta, debug: bool) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="myskill-archive-") as temp_dir:
        temp_path = Path(temp_dir)
        schema_path = temp_path / "schema.json"
        output_path = temp_path / "summary.json"
        schema_path.write_text(json.dumps(archive_schema(), ensure_ascii=False), encoding="utf-8")

        completed = subprocess.run(
            [
                str(resolve_codex_cmd()),
                "exec",
                "--skip-git-repo-check",
                "--ephemeral",
                "--output-schema",
                str(schema_path),
                "-o",
                str(output_path),
                "-",
            ],
            input=build_archive_prompt(delta),
            text=True,
            encoding="utf-8",
            capture_output=True,
            cwd=str(delta.cwd if delta.cwd.exists() else Path.cwd()),
            env=child_env(),
        )
        if completed.returncode != 0:
            if debug:
                sys.stderr.write(completed.stdout)
                sys.stderr.write(completed.stderr)
            raise RuntimeError("codex exec failed while summarizing the session")
        if not output_path.exists():
            raise RuntimeError("codex exec did not write the structured summary output")
        raw = json.loads(output_path.read_text(encoding="utf-8"))

    archived_at = datetime.now().isoformat(timespec="seconds")
    title = normalize_text(raw.get("title")) or fallback_title(delta)
    learned_skills = attach_skill_metadata(
        unique_learned_skills(raw.get("learned_skills")),
        delta.session_id or delta.session_path.stem,
        title,
        archived_at,
    )
    has_any_content = any(
        [
            unique_strings(raw.get("stable_preferences")),
            unique_strings(raw.get("durable_context")),
            unique_strings(raw.get("key_paths")),
            unique_strings(raw.get("useful_commands")),
            unique_strings(raw.get("key_decisions")),
            unique_strings(raw.get("open_follow_ups")),
            unique_strings(raw.get("summary_points")),
            unique_strings(raw.get("references")),
            learned_skills,
        ]
    )

    return {
        "should_save": bool(raw.get("should_save")) or has_any_content,
        "title": title,
        "stable_preferences": unique_strings(raw.get("stable_preferences")),
        "durable_context": unique_strings(raw.get("durable_context")),
        "key_paths": unique_strings(raw.get("key_paths")),
        "useful_commands": unique_strings(raw.get("useful_commands")),
        "key_decisions": unique_strings(raw.get("key_decisions")),
        "open_follow_ups": unique_strings(raw.get("open_follow_ups")),
        "summary_points": unique_strings(raw.get("summary_points")),
        "references": unique_strings(raw.get("references")),
        "learned_skills": learned_skills,
        "workspace_memory": normalize_workspace_memory(raw.get("workspace_memory")),
    }


def persist_summary(
    summary: dict[str, Any],
    memory_file: Path,
    pending_skills_file: Path,
    workspace_root: Path,
    date_text: str,
    debug: bool,
) -> None:
    command = [
        sys.executable,
        str(UPDATE_MEMORY_SCRIPT),
        "--memory-file",
        str(memory_file),
        "--skills-file",
        str(pending_skills_file),
        "--skills-template",
        "pending",
        "--compact",
        "--date",
        date_text,
    ]

    for item in summary["stable_preferences"]:
        command.extend(["--preference", item])
    for item in summary["durable_context"]:
        command.extend(["--context", item])
    for item in summary["key_paths"]:
        command.extend(["--path", item])
    for item in summary["useful_commands"]:
        command.extend(["--command", item])

    has_memory_entry = any(
        [
            summary["summary_points"],
            summary["key_decisions"],
            summary["open_follow_ups"],
            summary["references"],
        ]
    )
    if has_memory_entry:
        command.extend(["--title", summary["title"]])

    for item in summary["summary_points"]:
        command.extend(["--summary", item])
    for item in summary["key_decisions"]:
        command.extend(["--decision", item])
    for item in summary["open_follow_ups"]:
        command.extend(["--next-step", item])
    for item in summary["references"]:
        command.extend(["--reference", item])
    for item in summary["learned_skills"]:
        command.extend(["--learned-skill-json", json.dumps(item, ensure_ascii=False)])

    completed = subprocess.run(command, text=True, capture_output=True, cwd=str(Path.cwd()))
    if completed.returncode != 0:
        if debug:
            sys.stderr.write(completed.stdout)
            sys.stderr.write(completed.stderr)
        raise RuntimeError("update_memory.py failed while writing myskill data")
    persist_workspace_memory(
        workspace_root,
        normalize_workspace_memory(summary.get("workspace_memory")),
        debug,
    )


def persist_workspace_memory(workspace_root: Path, workspace_memory: dict[str, Any], debug: bool) -> None:
    if not has_workspace_memory(workspace_memory):
        return
    if not workspace_root.exists():
        return
    if not SESSION_MEMORY_SCRIPT.exists():
        if debug:
            sys.stderr.write(
                f"[myskill] session-memory not found, skipping workspace capture: {SESSION_MEMORY_SCRIPT}\n"
            )
        return

    command = [
        sys.executable,
        str(SESSION_MEMORY_SCRIPT),
        "capture",
        "--root",
        str(workspace_root),
    ]
    if workspace_memory["overview"]:
        command.extend(["--overview", workspace_memory["overview"]])
    if workspace_memory["focus"]:
        command.extend(["--focus", workspace_memory["focus"]])
    if workspace_memory["notes"]:
        command.extend(["--notes", workspace_memory["notes"]])
    for item in workspace_memory["completed"]:
        command.extend(["--completed", item])
    for item in workspace_memory["next_steps"]:
        command.extend(["--next-step", item])
    for item in workspace_memory["blockers"]:
        command.extend(["--blocker", item])
    for item in workspace_memory["references"]:
        command.extend(["--reference", item])

    completed = subprocess.run(command, text=True, capture_output=True, cwd=str(workspace_root))
    if completed.returncode != 0:
        if debug:
            sys.stderr.write(completed.stdout)
            sys.stderr.write(completed.stderr)
        raise RuntimeError("session_memory.py failed while writing workspace memory")


def archive_session_file(
    session_path: Path,
    state_path: Path,
    memory_file: Path,
    pending_skills_file: Path,
    rejected_skills_file: Path,
    debug: bool,
) -> bool:
    state = load_state(state_path)
    delta = extract_delta(session_path, state)
    if not delta:
        return False

    previous_line_count = int(
        state["sessions"].get(session_key(session_path), {}).get("processed_line_count", 0) or 0
    )
    if delta.processed_line_count <= previous_line_count:
        return False

    summary = summarize_delta(delta, debug)
    summary["learned_skills"] = apply_rejected_history(
        summary.get("learned_skills", []),
        load_rejected_skill_entries(rejected_skills_file),
    )
    if summary["should_save"]:
        persist_summary(
            summary,
            memory_file,
            pending_skills_file,
            delta.cwd,
            datetime.now().strftime("%Y-%m-%d"),
            debug,
        )
        print(f"[myskill] archived {session_path.name} -> memory.md, pending_learned_skills.md")
    else:
        print(f"[myskill] no durable memory found in {session_path.name}")

    state["sessions"][session_key(session_path)] = {
        "processed_line_count": delta.processed_line_count,
        "session_id": delta.session_id,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    save_state(state_path, state)
    return True


def main(argv: list[str]) -> int:
    if os.environ.get(WRAPPER_ACTIVE_ENV) == "1":
        raise SystemExit(
            f"[myskill] detected recursive wrapper invocation. "
            f"Set {CODEX_CMD_ENV} to the real Codex CLI or use codex-raw."
        )

    args, codex_args = parse_args(argv)
    state_path = Path(args.state_file).resolve()
    memory_file = Path(args.memory_file).resolve()
    pending_skills_file = Path(args.pending_skills_file).resolve()
    rejected_skills_file = Path(args.rejected_skills_file).resolve()

    if args.archive_session:
        archive_session_file(
            Path(args.archive_session),
            state_path,
            memory_file,
            pending_skills_file,
            rejected_skills_file,
            args.debug,
        )
        return 0

    if args.no_archive or not should_archive_invocation(codex_args):
        return run_codex(codex_args)

    before = snapshot_sessions()
    start_ns = int(datetime.now().timestamp() * 1_000_000_000)
    exit_code = run_codex(codex_args)

    for session_path in touched_sessions(before, start_ns):
        try:
            archive_session_file(
                session_path,
                state_path,
                memory_file,
                pending_skills_file,
                rejected_skills_file,
                args.debug,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[myskill] auto-archive failed for {session_path.name}: {exc}", file=sys.stderr)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
