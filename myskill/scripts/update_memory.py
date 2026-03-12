#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DEFAULT_TITLE = "# MySkill Memory"
DEFAULT_INTRO = "只保留对未来还有复用价值的信息，避免把这里写成原始聊天记录。"
MEMORY_SECTION_ORDER = [
    "Stable Preferences",
    "Durable Context",
    "Key Paths",
    "Useful Commands",
    "Key Decisions",
    "Open Follow-ups",
    "Archived Insights",
    "Conversation Summaries",
]
MEMORY_LABEL_PREFIXES = {
    "标签": "tags",
    "摘要": "summaries",
    "决策": "decisions",
    "后续": "next_steps",
    "参考": "references",
}

DEFAULT_SKILLS_TITLE = "# MySkill Learned Skills"
DEFAULT_SKILLS_INTRO = "只保留可跨会话复用的工作流、修改原则、排错方法与触发条件，避免记录一次性操作。"
DEFAULT_PENDING_SKILLS_TITLE = "# MySkill Pending Learned Skills"
DEFAULT_PENDING_SKILLS_INTRO = "自动抽取的候选技能先进入这里，人工审核通过后再并入 learned_skills.md。"
DEFAULT_REJECTED_SKILLS_TITLE = "# MySkill Rejected Learned Skills"
DEFAULT_REJECTED_SKILLS_INTRO = "保留已拒绝的候选技能卡，记录拒绝时间与备注，避免重复审阅同样的低质量条目。"
SKILL_SECTION_NAME = "Skill Entries"
SKILL_LIST_LABEL_PREFIXES = {
    "触发": "triggers",
    "适用": "applies_to",
    "步骤": "workflow",
    "检查": "checks",
    "避免": "avoid",
    "命令": "commands",
    "参考": "references",
}
SKILL_SCALAR_LABEL_PREFIXES = {
    "来源会话": "source_session_id",
    "来源标题": "source_title",
    "归档时间": "archived_at",
    "审核状态": "review_status",
    "审核时间": "reviewed_at",
    "审核备注": "review_note",
    "抽取置信度": "confidence",
    "抽取依据": "evidence",
}


@dataclass
class SummaryEntry:
    date: str
    title: str
    tags: list[str] = field(default_factory=list)
    summaries: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    extras: list[str] = field(default_factory=list)


@dataclass
class LearnedSkillEntry:
    name: str
    triggers: list[str] = field(default_factory=list)
    applies_to: list[str] = field(default_factory=list)
    workflow: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    avoid: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    source_session_id: str = ""
    source_title: str = ""
    archived_at: str = ""
    review_status: str = ""
    reviewed_at: str = ""
    review_note: str = ""
    confidence: int = 0
    evidence: str = ""
    extras: list[str] = field(default_factory=list)


def normalize_text(value: str) -> str:
    return " ".join(value.strip().split())


def unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = normalize_text(item)
        if value and value not in seen:
            result.append(value)
            seen.add(value)
    return result


def normalize_name(value: str) -> str:
    return normalize_text(value).lower()


def signature_list(items: list[str], *, sort_items: bool) -> list[str]:
    normalized = unique(items)
    if sort_items:
        return sorted(normalized)
    return normalized


def learned_skill_signature_fields(
    triggers: list[str],
    applies_to: list[str],
    workflow: list[str],
) -> str:
    trigger_part = " | ".join(signature_list(triggers, sort_items=True))
    applies_part = " | ".join(signature_list(applies_to, sort_items=True))
    workflow_part = " | ".join(signature_list(workflow, sort_items=False))
    if not any([trigger_part, applies_part, workflow_part]):
        return ""
    return f"triggers={trigger_part};applies={applies_part};workflow={workflow_part}"


def maybe_normalize_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return normalize_text(value)


def parse_confidence_value(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        score = int(value)
        return score if 1 <= score <= 5 else 0
    if not isinstance(value, str):
        return 0

    text = normalize_text(value)
    if not text:
        return 0
    if text.endswith("/5"):
        text = text[:-2].strip()
    if not text.isdigit():
        return 0

    score = int(text)
    return score if 1 <= score <= 5 else 0


def render_confidence(score: int) -> str:
    return f"{score}/5" if score else ""


def learned_skill_signature(entry: LearnedSkillEntry) -> str:
    return learned_skill_signature_fields(entry.triggers, entry.applies_to, entry.workflow)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Update MySkill memory and learned skills with categorized, deduplicated notes.",
    )
    parser.add_argument("--memory-file", help="Override the default memory file path.")
    parser.add_argument("--skills-file", help="Override the default learned skills file path.")
    parser.add_argument(
        "--skills-template",
        choices=["approved", "pending", "rejected"],
        default="approved",
        help="Choose the default template when creating a learned skills file.",
    )
    parser.add_argument("--title", help="Short title for the conversation summary entry.")
    parser.add_argument("--date", help="Absolute date in YYYY-MM-DD format.")
    parser.add_argument("--tag", action="append", default=[], help="Repeatable tag.")
    parser.add_argument("--preference", action="append", default=[], help="Repeatable stable preference.")
    parser.add_argument("--context", action="append", default=[], help="Repeatable durable context.")
    parser.add_argument("--path", dest="paths", action="append", default=[], help="Repeatable important path.")
    parser.add_argument("--command", action="append", default=[], help="Repeatable reusable command.")
    parser.add_argument("--summary", action="append", default=[], help="Repeatable summary bullet.")
    parser.add_argument("--decision", action="append", default=[], help="Repeatable decision bullet.")
    parser.add_argument("--next-step", action="append", default=[], help="Repeatable next-step bullet.")
    parser.add_argument("--reference", action="append", default=[], help="Repeatable reference bullet.")
    parser.add_argument(
        "--learned-skill-json",
        action="append",
        default=[],
        help="Repeatable JSON object describing one learned skill entry.",
    )
    parser.add_argument(
        "--learned-skill-file",
        action="append",
        default=[],
        help="Repeatable JSON file containing one learned skill object or a list of them.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Compact old conversation summaries into archived insights.",
    )
    parser.add_argument(
        "--max-summaries",
        type=int,
        default=12,
        help="Keep at most this many recent conversation summaries after compaction.",
    )
    args = parser.parse_args()

    if args.date:
        try:
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError as exc:
            raise SystemExit(f"Invalid --date value: {exc}") from exc

    if args.max_summaries < 1:
        parser.error("--max-summaries must be at least 1.")

    has_entry_content = any([args.tag, args.summary, args.decision, args.next_step, args.reference])
    has_section_updates = any([args.preference, args.context, args.paths, args.command])
    has_skill_updates = bool(args.learned_skill_json or args.learned_skill_file)
    if has_entry_content and not args.title:
        parser.error("--title is required when adding a conversation summary entry.")
    if not any([has_entry_content, has_section_updates, has_skill_updates, args.compact]):
        parser.error("No updates requested.")

    return args


def default_memory_file() -> Path:
    return Path(__file__).resolve().parent.parent / "references" / "memory.md"


def default_skills_file() -> Path:
    return Path(__file__).resolve().parent.parent / "references" / "learned_skills.md"


def default_skill_template(template_name: str) -> tuple[str, str]:
    if template_name == "pending":
        return DEFAULT_PENDING_SKILLS_TITLE, DEFAULT_PENDING_SKILLS_INTRO
    if template_name == "rejected":
        return DEFAULT_REJECTED_SKILLS_TITLE, DEFAULT_REJECTED_SKILLS_INTRO
    return DEFAULT_SKILLS_TITLE, DEFAULT_SKILLS_INTRO


def split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.replace("，", ",").split(",") if item.strip()]


def parse_summary_header(header: str) -> SummaryEntry:
    text = header.strip()
    if " | " in text:
        date_text, title = text.split(" | ", 1)
        return SummaryEntry(date=date_text.strip(), title=title.strip())
    return SummaryEntry(date="", title=text)


def parse_summary_line(entry: SummaryEntry, line: str) -> None:
    for label, attr_name in MEMORY_LABEL_PREFIXES.items():
        prefix = f"{label}: "
        if line.startswith(prefix):
            value = line[len(prefix) :].strip()
            if label == "标签":
                entry.tags = unique(entry.tags + split_csv(value))
            else:
                current = getattr(entry, attr_name)
                setattr(entry, attr_name, unique(current + [value]))
            return
    entry.extras.append(line)


def parse_memory(content: str) -> tuple[str, list[str], dict[str, list[str]], list[SummaryEntry]]:
    lines = content.splitlines()
    title = DEFAULT_TITLE
    intro_lines: list[str] = [DEFAULT_INTRO]
    sections = {name: [] for name in MEMORY_SECTION_ORDER if name != "Conversation Summaries"}
    summaries: list[SummaryEntry] = []

    if not lines:
        return title, intro_lines, sections, summaries

    index = 0
    if lines[0].startswith("# "):
        title = lines[0]
        index = 1

    collected_intro: list[str] = []
    while index < len(lines) and not lines[index].startswith("## "):
        collected_intro.append(lines[index])
        index += 1
    trimmed_intro = [line for line in collected_intro if line.strip()]
    if trimmed_intro:
        intro_lines = trimmed_intro

    while index < len(lines):
        line = lines[index]
        if not line.startswith("## "):
            index += 1
            continue

        section_name = line[3:].strip()
        index += 1

        if section_name == "Conversation Summaries":
            current: SummaryEntry | None = None
            while index < len(lines) and not lines[index].startswith("## "):
                stripped = lines[index].strip()
                if not stripped:
                    index += 1
                    continue
                if stripped.startswith("### "):
                    if current:
                        summaries.append(current)
                    current = parse_summary_header(stripped[4:])
                elif stripped.startswith("- ") and current:
                    parse_summary_line(current, stripped[2:].strip())
                elif current:
                    current.extras.append(stripped)
                index += 1
            if current:
                summaries.append(current)
            continue

        items: list[str] = []
        while index < len(lines) and not lines[index].startswith("## "):
            stripped = lines[index].strip()
            if stripped.startswith("- "):
                items.append(stripped[2:].strip())
            index += 1
        if section_name in sections:
            sections[section_name] = unique(items)

    return title, intro_lines, sections, summaries


def build_summary_entry(args: argparse.Namespace) -> SummaryEntry | None:
    has_entry_content = any([args.tag, args.summary, args.decision, args.next_step, args.reference])
    if not has_entry_content:
        return None

    return SummaryEntry(
        date=args.date or datetime.now().strftime("%Y-%m-%d"),
        title=args.title.strip(),
        tags=unique(args.tag),
        summaries=unique(args.summary),
        decisions=unique(args.decision),
        next_steps=unique(args.next_step),
        references=unique(args.reference),
    )


def render_summary(entry: SummaryEntry) -> list[str]:
    header = f"### {entry.date} | {entry.title}" if entry.date else f"### {entry.title}"
    lines = [header]
    if entry.tags:
        lines.append(f"- 标签: {', '.join(entry.tags)}")
    for item in entry.summaries:
        lines.append(f"- 摘要: {item}")
    for item in entry.decisions:
        lines.append(f"- 决策: {item}")
    for item in entry.next_steps:
        lines.append(f"- 后续: {item}")
    for item in entry.references:
        lines.append(f"- 参考: {item}")
    for item in entry.extras:
        lines.append(f"- {item}")
    return lines


def compact_summaries(
    sections: dict[str, list[str]],
    summaries: list[SummaryEntry],
    max_summaries: int,
) -> tuple[dict[str, list[str]], list[SummaryEntry], bool]:
    if len(summaries) <= max_summaries:
        return sections, summaries, False

    archived = list(sections.get("Archived Insights", []))
    older_entries = summaries[:-max_summaries]
    kept_entries = summaries[-max_summaries:]

    for entry in older_entries:
        archived.extend(f"摘要: {item}" for item in entry.summaries)
        archived.extend(f"决策: {item}" for item in entry.decisions)
        archived.extend(f"后续: {item}" for item in entry.next_steps)
        archived.extend(f"参考: {item}" for item in entry.references)

    sections["Archived Insights"] = unique(archived)
    return sections, kept_entries, True


def render_memory(
    title: str,
    intro_lines: list[str],
    sections: dict[str, list[str]],
    summaries: list[SummaryEntry],
) -> str:
    lines = [title, ""]
    for line in intro_lines or [DEFAULT_INTRO]:
        lines.append(line)
    lines.append("")

    for section_name in MEMORY_SECTION_ORDER:
        lines.append(f"## {section_name}")
        lines.append("")

        if section_name == "Conversation Summaries":
            for index, entry in enumerate(summaries):
                lines.extend(render_summary(entry))
                if index != len(summaries) - 1:
                    lines.append("")
        else:
            for item in unique(sections.get(section_name, [])):
                lines.append(f"- {item}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def parse_learned_skill_line(entry: LearnedSkillEntry, line: str) -> None:
    for label, attr_name in SKILL_LIST_LABEL_PREFIXES.items():
        prefix = f"{label}: "
        if line.startswith(prefix):
            value = line[len(prefix) :].strip()
            current = getattr(entry, attr_name)
            setattr(entry, attr_name, unique(current + [value]))
            return
    for label, attr_name in SKILL_SCALAR_LABEL_PREFIXES.items():
        prefix = f"{label}: "
        if line.startswith(prefix):
            value = line[len(prefix) :].strip()
            if attr_name == "confidence":
                setattr(entry, attr_name, parse_confidence_value(value))
            else:
                setattr(entry, attr_name, normalize_text(value))
            return
    entry.extras.append(line)


def parse_learned_skills(content: str) -> tuple[str, list[str], list[LearnedSkillEntry]]:
    lines = content.splitlines()
    title = DEFAULT_SKILLS_TITLE
    intro_lines: list[str] = [DEFAULT_SKILLS_INTRO]
    entries: list[LearnedSkillEntry] = []

    if not lines:
        return title, intro_lines, entries

    index = 0
    if lines[0].startswith("# "):
        title = lines[0]
        index = 1

    collected_intro: list[str] = []
    while index < len(lines) and not lines[index].startswith("## "):
        collected_intro.append(lines[index])
        index += 1
    trimmed_intro = [line for line in collected_intro if line.strip()]
    if trimmed_intro:
        intro_lines = trimmed_intro

    current: LearnedSkillEntry | None = None
    while index < len(lines):
        line = lines[index].strip()
        if line.startswith("### "):
            if current:
                entries.append(current)
            current = LearnedSkillEntry(name=line[4:].strip())
        elif line.startswith("- ") and current:
            parse_learned_skill_line(current, line[2:].strip())
        index += 1
    if current:
        entries.append(current)

    return title, intro_lines, entries


def render_learned_skill(entry: LearnedSkillEntry) -> list[str]:
    lines = [f"### {entry.name}"]
    if entry.source_session_id:
        lines.append(f"- 来源会话: {entry.source_session_id}")
    if entry.source_title:
        lines.append(f"- 来源标题: {entry.source_title}")
    if entry.archived_at:
        lines.append(f"- 归档时间: {entry.archived_at}")
    if entry.review_status:
        lines.append(f"- 审核状态: {entry.review_status}")
    if entry.reviewed_at:
        lines.append(f"- 审核时间: {entry.reviewed_at}")
    if entry.review_note:
        lines.append(f"- 审核备注: {entry.review_note}")
    if entry.confidence:
        lines.append(f"- 抽取置信度: {render_confidence(entry.confidence)}")
    if entry.evidence:
        lines.append(f"- 抽取依据: {entry.evidence}")
    for item in entry.triggers:
        lines.append(f"- 触发: {item}")
    for item in entry.applies_to:
        lines.append(f"- 适用: {item}")
    for item in entry.workflow:
        lines.append(f"- 步骤: {item}")
    for item in entry.checks:
        lines.append(f"- 检查: {item}")
    for item in entry.avoid:
        lines.append(f"- 避免: {item}")
    for item in entry.commands:
        lines.append(f"- 命令: {item}")
    for item in entry.references:
        lines.append(f"- 参考: {item}")
    for item in entry.extras:
        lines.append(f"- {item}")
    return lines


def render_learned_skills(title: str, intro_lines: list[str], entries: list[LearnedSkillEntry]) -> str:
    lines = [title, ""]
    for line in intro_lines or [DEFAULT_SKILLS_INTRO]:
        lines.append(line)
    lines.append("")
    lines.append(f"## {SKILL_SECTION_NAME}")
    lines.append("")
    for index, entry in enumerate(entries):
        lines.extend(render_learned_skill(entry))
        if index != len(entries) - 1:
            lines.append("")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def list_field(value: object) -> list[str]:
    if isinstance(value, str):
        return unique([value])
    if isinstance(value, list):
        return unique([str(item) for item in value if isinstance(item, (str, int, float))])
    return []


def clone_learned_skill(entry: LearnedSkillEntry) -> LearnedSkillEntry:
    return LearnedSkillEntry(
        name=entry.name,
        triggers=list(entry.triggers),
        applies_to=list(entry.applies_to),
        workflow=list(entry.workflow),
        checks=list(entry.checks),
        avoid=list(entry.avoid),
        commands=list(entry.commands),
        references=list(entry.references),
        source_session_id=entry.source_session_id,
        source_title=entry.source_title,
        archived_at=entry.archived_at,
        review_status=entry.review_status,
        reviewed_at=entry.reviewed_at,
        review_note=entry.review_note,
        confidence=entry.confidence,
        evidence=entry.evidence,
        extras=list(entry.extras),
    )


def exact_learned_skill_key(entry: LearnedSkillEntry) -> tuple[object, ...]:
    return (
        normalize_name(entry.name),
        tuple(entry.triggers),
        tuple(entry.applies_to),
        tuple(entry.workflow),
        tuple(entry.checks),
        tuple(entry.avoid),
        tuple(entry.commands),
        tuple(entry.references),
        entry.source_session_id,
        entry.source_title,
        entry.archived_at,
        entry.review_status,
        entry.reviewed_at,
        entry.review_note,
        entry.confidence,
        entry.evidence,
        tuple(entry.extras),
    )


def sanitized_approved_skill(entry: LearnedSkillEntry) -> LearnedSkillEntry:
    approved = clone_learned_skill(entry)
    approved.source_session_id = ""
    approved.source_title = ""
    approved.archived_at = ""
    approved.review_status = ""
    approved.reviewed_at = ""
    approved.review_note = ""
    approved.confidence = 0
    approved.evidence = ""
    return approved


def rejected_reviewed_skill(entry: LearnedSkillEntry, note: str, reviewed_at: str) -> LearnedSkillEntry:
    rejected = clone_learned_skill(entry)
    rejected.review_status = "rejected"
    rejected.reviewed_at = normalize_text(reviewed_at)
    rejected.review_note = normalize_text(note)
    return rejected


def learned_skill_from_object(payload: object) -> LearnedSkillEntry:
    if not isinstance(payload, dict):
        raise SystemExit("Each learned skill payload must be a JSON object.")

    name = normalize_text(str(payload.get("name", "")))
    if not name:
        raise SystemExit("Each learned skill must include a non-empty name.")

    entry = LearnedSkillEntry(
        name=name,
        triggers=list_field(payload.get("triggers")),
        applies_to=list_field(payload.get("applies_to") or payload.get("scope")),
        workflow=list_field(payload.get("workflow") or payload.get("steps")),
        checks=list_field(payload.get("checks")),
        avoid=list_field(payload.get("avoid") or payload.get("pitfalls")),
        commands=list_field(payload.get("commands")),
        references=list_field(payload.get("references")),
        source_session_id=maybe_normalize_text(payload.get("source_session_id")),
        source_title=maybe_normalize_text(payload.get("source_title")),
        archived_at=maybe_normalize_text(payload.get("archived_at")),
        review_status=maybe_normalize_text(payload.get("review_status")),
        reviewed_at=maybe_normalize_text(payload.get("reviewed_at")),
        review_note=maybe_normalize_text(payload.get("review_note")),
        confidence=parse_confidence_value(payload.get("confidence")),
        evidence=maybe_normalize_text(payload.get("evidence")),
    )
    if not any(
        [
            entry.triggers,
            entry.applies_to,
            entry.workflow,
            entry.checks,
            entry.avoid,
            entry.commands,
            entry.references,
        ]
    ):
        raise SystemExit(f"Learned skill '{entry.name}' has no reusable content.")
    return entry


def learned_skill_from_json(raw_value: str) -> LearnedSkillEntry:
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid --learned-skill-json value: {exc}") from exc
    return learned_skill_from_object(payload)


def learned_skills_from_file(path_text: str) -> list[LearnedSkillEntry]:
    path = Path(path_text)
    if not path.exists():
        raise SystemExit(f"Learned skill file not found: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid learned skill file '{path}': {exc}") from exc

    if isinstance(payload, list):
        return [learned_skill_from_object(item) for item in payload]
    return [learned_skill_from_object(payload)]


def merge_learned_skills(
    existing_entries: list[LearnedSkillEntry],
    incoming_entries: list[LearnedSkillEntry],
) -> list[LearnedSkillEntry]:
    merged: list[LearnedSkillEntry] = []
    index_by_name: dict[str, int] = {}

    for entry in existing_entries:
        key = normalize_name(entry.name)
        if key in index_by_name:
            current = merged[index_by_name[key]]
            current.triggers = unique(current.triggers + entry.triggers)
            current.applies_to = unique(current.applies_to + entry.applies_to)
            current.workflow = unique(current.workflow + entry.workflow)
            current.checks = unique(current.checks + entry.checks)
            current.avoid = unique(current.avoid + entry.avoid)
            current.commands = unique(current.commands + entry.commands)
            current.references = unique(current.references + entry.references)
            current.source_session_id = current.source_session_id or entry.source_session_id
            current.source_title = current.source_title or entry.source_title
            current.archived_at = current.archived_at or entry.archived_at
            current.review_status = current.review_status or entry.review_status
            current.extras = unique(current.extras + entry.extras)
            continue
        index_by_name[key] = len(merged)
        merged.append(clone_learned_skill(entry))

    for entry in incoming_entries:
        key = normalize_name(entry.name)
        if key not in index_by_name:
            index_by_name[key] = len(merged)
            merged.append(clone_learned_skill(entry))
            continue
        current = merged[index_by_name[key]]
        current.triggers = unique(current.triggers + entry.triggers)
        current.applies_to = unique(current.applies_to + entry.applies_to)
        current.workflow = unique(current.workflow + entry.workflow)
        current.checks = unique(current.checks + entry.checks)
        current.avoid = unique(current.avoid + entry.avoid)
        current.commands = unique(current.commands + entry.commands)
        current.references = unique(current.references + entry.references)
        current.source_session_id = current.source_session_id or entry.source_session_id
        current.source_title = current.source_title or entry.source_title
        current.archived_at = current.archived_at or entry.archived_at
        current.review_status = current.review_status or entry.review_status
        current.extras = unique(current.extras + entry.extras)

    return merged


def append_unique_learned_skills(
    existing_entries: list[LearnedSkillEntry],
    incoming_entries: list[LearnedSkillEntry],
) -> list[LearnedSkillEntry]:
    merged = [clone_learned_skill(entry) for entry in existing_entries]
    seen = {exact_learned_skill_key(entry) for entry in merged}
    for entry in incoming_entries:
        key = exact_learned_skill_key(entry)
        if key in seen:
            continue
        merged.append(clone_learned_skill(entry))
        seen.add(key)
    return merged


def ensure_file(path: Path, default_content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(default_content, encoding="utf-8")


def main() -> int:
    args = parse_args()
    memory_path = Path(args.memory_file) if args.memory_file else default_memory_file()
    skills_path = Path(args.skills_file) if args.skills_file else default_skills_file()

    memory_requested = any(
        [
            args.preference,
            args.context,
            args.paths,
            args.command,
            args.tag,
            args.summary,
            args.decision,
            args.next_step,
            args.reference,
            args.compact,
        ]
    )
    skills_requested = bool(args.learned_skill_json or args.learned_skill_file)

    changed_paths: list[Path] = []

    if memory_requested:
        ensure_file(memory_path, render_memory(DEFAULT_TITLE, [DEFAULT_INTRO], {name: [] for name in MEMORY_SECTION_ORDER if name != "Conversation Summaries"}, []))
        content = memory_path.read_text(encoding="utf-8")
        title, intro_lines, sections, summaries = parse_memory(content)

        sections["Stable Preferences"] = unique(sections["Stable Preferences"] + args.preference)
        sections["Durable Context"] = unique(sections["Durable Context"] + args.context)
        sections["Key Paths"] = unique(sections["Key Paths"] + args.paths)
        sections["Useful Commands"] = unique(sections["Useful Commands"] + args.command)
        sections["Key Decisions"] = unique(sections["Key Decisions"] + args.decision)
        sections["Open Follow-ups"] = unique(sections["Open Follow-ups"] + args.next_step)

        new_entry = build_summary_entry(args)
        if new_entry:
            already_exists = any(render_summary(entry) == render_summary(new_entry) for entry in summaries)
            if not already_exists:
                summaries.append(new_entry)

        should_compact = args.compact or len(summaries) > args.max_summaries
        if should_compact:
            sections, summaries, _ = compact_summaries(sections, summaries, args.max_summaries)

        updated = render_memory(title, intro_lines, sections, summaries)
        if updated != content:
            memory_path.write_text(updated, encoding="utf-8")
            changed_paths.append(memory_path)

    if skills_requested:
        skills_title, skills_intro = default_skill_template(args.skills_template)
        ensure_file(skills_path, render_learned_skills(skills_title, [skills_intro], []))
        content = skills_path.read_text(encoding="utf-8")
        title, intro_lines, entries = parse_learned_skills(content)
        incoming_entries = [learned_skill_from_json(raw) for raw in args.learned_skill_json]
        for file_path in args.learned_skill_file:
            incoming_entries.extend(learned_skills_from_file(file_path))
        if args.skills_template == "pending":
            merged_entries = append_unique_learned_skills(entries, incoming_entries)
        else:
            merged_entries = merge_learned_skills(entries, incoming_entries)
        updated = render_learned_skills(title, intro_lines, merged_entries)
        if updated != content:
            skills_path.write_text(updated, encoding="utf-8")
            changed_paths.append(skills_path)

    if not changed_paths:
        print("No changes made.")
        return 0

    for path in changed_paths:
        print(f"Updated {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
