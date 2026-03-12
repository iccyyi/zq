#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from update_memory import (
    DEFAULT_PENDING_SKILLS_INTRO,
    DEFAULT_PENDING_SKILLS_TITLE,
    DEFAULT_REJECTED_SKILLS_INTRO,
    DEFAULT_REJECTED_SKILLS_TITLE,
    DEFAULT_SKILLS_INTRO,
    DEFAULT_SKILLS_TITLE,
    LearnedSkillEntry,
    append_unique_learned_skills,
    default_skills_file,
    default_memory_file,
    ensure_file,
    learned_skill_signature,
    merge_learned_skills,
    normalize_name,
    parse_confidence_value,
    parse_learned_skills,
    rejected_reviewed_skill,
    render_confidence,
    render_learned_skills,
    sanitized_approved_skill,
)

UPDATE_MEMORY_SCRIPT = Path(__file__).resolve().parent / "update_memory.py"


@dataclass(frozen=True)
class RejectedHistoryLookup:
    counts_by_name: dict[str, int]
    latest_by_name: dict[str, LearnedSkillEntry]
    counts_by_signature: dict[str, int]
    latest_by_signature: dict[str, LearnedSkillEntry]


def default_pending_skills_file() -> Path:
    return Path(__file__).resolve().parent.parent / "references" / "pending_learned_skills.md"


def default_rejected_skills_file() -> Path:
    return Path(__file__).resolve().parent.parent / "references" / "rejected_learned_skills.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Review pending learned skills and move approved entries into learned_skills.md.",
    )
    parser.add_argument(
        "--skills-file",
        default=str(default_skills_file()),
        help="Override the approved learned skills file path.",
    )
    parser.add_argument(
        "--pending-skills-file",
        default=str(default_pending_skills_file()),
        help="Override the pending learned skills file path.",
    )
    parser.add_argument(
        "--memory-file",
        default=str(default_memory_file()),
        help="Override the memory file path used for review audit entries.",
    )
    parser.add_argument(
        "--rejected-skills-file",
        default=str(default_rejected_skills_file()),
        help="Override the rejected learned skills file path.",
    )
    parser.add_argument("--list", action="store_true", help="List pending learned skills.")
    parser.add_argument(
        "--list-rejected",
        action="store_true",
        help="List rejected learned skills.",
    )
    parser.add_argument(
        "--show-history",
        help="Show rejected review history for one learned skill name.",
    )
    parser.add_argument(
        "--approve",
        action="append",
        default=[],
        help="Approve one pending learned skill by name. Repeatable.",
    )
    parser.add_argument(
        "--reject",
        action="append",
        default=[],
        help="Reject one pending learned skill by name. Repeatable.",
    )
    parser.add_argument(
        "--approve-all",
        action="store_true",
        help="Approve every pending learned skill.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed pending skill information when listing.",
    )
    parser.add_argument(
        "--approve-note",
        default="",
        help="Optional audit note to attach to approved entries in this command.",
    )
    parser.add_argument(
        "--reject-note",
        default="",
        help="Optional audit note to attach to rejected entries in this command.",
    )
    args = parser.parse_args()

    if args.approve_all and args.approve:
        parser.error("--approve-all cannot be combined with --approve.")
    overlap = {normalize_name(name) for name in args.approve} & {normalize_name(name) for name in args.reject}
    overlap.discard("")
    if overlap:
        parser.error("The same learned skill cannot be approved and rejected in one command.")
    if not any([args.list, args.list_rejected, args.show_history, args.approve, args.reject, args.approve_all]):
        parser.error("No action requested.")

    return args


def load_skill_entries(path: Path, default_title: str, default_intro: str) -> tuple[str, str, list[str], list[LearnedSkillEntry]]:
    ensure_file(path, render_learned_skills(default_title, [default_intro], []))
    content = path.read_text(encoding="utf-8")
    title, intro_lines, entries = parse_learned_skills(content)
    return content, title, intro_lines, entries


def select_entries(
    entries: list[LearnedSkillEntry],
    requested_names: list[str],
) -> tuple[list[LearnedSkillEntry], list[LearnedSkillEntry], list[str]]:
    requested_keys = [normalize_name(name) for name in requested_names if normalize_name(name)]
    if not requested_keys:
        return [], list(entries), []

    matched: list[LearnedSkillEntry] = []
    remaining: list[LearnedSkillEntry] = []
    found_keys: set[str] = set()

    for entry in entries:
        key = normalize_name(entry.name)
        if key in requested_keys:
            matched.append(entry)
            found_keys.add(key)
        else:
            remaining.append(entry)

    missing = [name for name in requested_names if normalize_name(name) not in found_keys]
    return matched, remaining, missing


def write_skill_entries(
    path: Path,
    original_content: str,
    title: str,
    intro_lines: list[str],
    entries: list[LearnedSkillEntry],
) -> bool:
    updated = render_learned_skills(title, intro_lines, entries)
    if updated == original_content:
        return False
    path.write_text(updated, encoding="utf-8")
    return True


def rejected_history_counts(entries: list[LearnedSkillEntry]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in entries:
        key = normalize_name(entry.name)
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return counts


def history_sort_key(entry: LearnedSkillEntry) -> tuple[str, str]:
    return (entry.reviewed_at, entry.archived_at)


def latest_rejected_history(
    entries: list[LearnedSkillEntry],
    *,
    use_signature: bool = False,
) -> dict[str, LearnedSkillEntry]:
    latest: dict[str, LearnedSkillEntry] = {}
    for entry in entries:
        key = learned_skill_signature(entry) if use_signature else normalize_name(entry.name)
        if not key:
            continue
        current = latest.get(key)
        if current is None or history_sort_key(entry) > history_sort_key(current):
            latest[key] = entry
    return latest


def build_rejected_history_lookup(entries: list[LearnedSkillEntry]) -> RejectedHistoryLookup:
    counts_by_name = rejected_history_counts(entries)
    latest_by_name = latest_rejected_history(entries)

    counts_by_signature: dict[str, int] = {}
    for entry in entries:
        signature = learned_skill_signature(entry)
        if not signature:
            continue
        counts_by_signature[signature] = counts_by_signature.get(signature, 0) + 1

    return RejectedHistoryLookup(
        counts_by_name=counts_by_name,
        latest_by_name=latest_by_name,
        counts_by_signature=counts_by_signature,
        latest_by_signature=latest_rejected_history(entries, use_signature=True),
    )


def match_rejected_history(
    entry: LearnedSkillEntry,
    lookup: RejectedHistoryLookup,
) -> tuple[int, LearnedSkillEntry | None, str]:
    key = normalize_name(entry.name)
    if key and key in lookup.counts_by_name:
        return lookup.counts_by_name[key], lookup.latest_by_name.get(key), "name"

    signature = learned_skill_signature(entry)
    if signature and signature in lookup.counts_by_signature:
        return lookup.counts_by_signature[signature], lookup.latest_by_signature.get(signature), "signature"

    return 0, None, ""


def print_pending(
    entries: list[LearnedSkillEntry],
    verbose: bool,
    rejected_lookup: RejectedHistoryLookup,
) -> None:
    if not entries:
        print("No pending learned skills.")
        return
    print(f"Pending learned skills: {len(entries)}")
    for entry in entries:
        print(f"- {entry.name}")
        rejected_count, latest_rejected, match_type = match_rejected_history(entry, rejected_lookup)
        if rejected_count:
            print(f"  历史拒绝次数: {rejected_count}")
        if not verbose:
            continue
        if match_type == "signature":
            print("  拒绝匹配: 相似内容签名")
        if latest_rejected and latest_rejected.reviewed_at:
            print(f"  最近拒绝时间: {latest_rejected.reviewed_at}")
        if latest_rejected and latest_rejected.review_note:
            print(f"  最近拒绝备注: {latest_rejected.review_note}")
        if entry.source_session_id:
            print(f"  来源会话: {entry.source_session_id}")
        if entry.source_title:
            print(f"  来源标题: {entry.source_title}")
        if entry.archived_at:
            print(f"  归档时间: {entry.archived_at}")
        if entry.review_status:
            print(f"  审核状态: {entry.review_status}")
        if entry.confidence:
            print(f"  抽取置信度: {render_confidence(entry.confidence)}")
        if entry.evidence:
            print(f"  抽取依据: {entry.evidence}")
        for item in entry.triggers:
            print(f"  触发: {item}")
        for item in entry.workflow:
            print(f"  步骤: {item}")


def print_rejected_entries(entries: list[LearnedSkillEntry], verbose: bool) -> None:
    if not entries:
        print("No rejected learned skills.")
        return

    ordered = sorted(entries, key=history_sort_key, reverse=True)
    print(f"Rejected learned skills: {len(ordered)}")
    for entry in ordered:
        print(f"- {entry.name}")
        if entry.reviewed_at:
            print(f"  审核时间: {entry.reviewed_at}")
        if entry.review_note:
            print(f"  审核备注: {entry.review_note}")
        if not verbose:
            continue
        if entry.source_session_id:
            print(f"  来源会话: {entry.source_session_id}")
        if entry.source_title:
            print(f"  来源标题: {entry.source_title}")
        if entry.archived_at:
            print(f"  归档时间: {entry.archived_at}")
        if entry.confidence:
            print(f"  抽取置信度: {render_confidence(entry.confidence)}")
        if entry.evidence:
            print(f"  抽取依据: {entry.evidence}")
        for item in entry.triggers:
            print(f"  触发: {item}")
        for item in entry.workflow:
            print(f"  步骤: {item}")


def show_rejected_history(entries: list[LearnedSkillEntry], requested_name: str) -> None:
    requested_key = normalize_name(requested_name)
    matched = [entry for entry in entries if normalize_name(entry.name) == requested_key]
    if not matched:
        print(f"No rejected history for: {requested_name}")
        return

    ordered = sorted(matched, key=history_sort_key, reverse=True)
    print(f"Rejected history for {requested_name}: {len(ordered)}")
    for entry in ordered:
        print(f"- {entry.name}")
        if entry.reviewed_at:
            print(f"  审核时间: {entry.reviewed_at}")
        if entry.review_note:
            print(f"  审核备注: {entry.review_note}")
        if entry.source_session_id:
            print(f"  来源会话: {entry.source_session_id}")
        if entry.source_title:
            print(f"  来源标题: {entry.source_title}")
        if entry.archived_at:
            print(f"  归档时间: {entry.archived_at}")
        if entry.confidence:
            print(f"  抽取置信度: {render_confidence(entry.confidence)}")
        if entry.evidence:
            print(f"  抽取依据: {entry.evidence}")


def approval_issues(entry: LearnedSkillEntry) -> list[str]:
    issues: list[str] = []
    if not entry.source_session_id:
        issues.append("缺少来源会话")
    if not entry.source_title:
        issues.append("缺少来源标题")
    if not entry.archived_at:
        issues.append("缺少归档时间")
    else:
        try:
            datetime.fromisoformat(entry.archived_at)
        except ValueError:
            issues.append("归档时间不是 ISO 时间")
    if entry.review_status != "pending":
        issues.append("审核状态不是 pending")
    if not entry.triggers:
        issues.append("缺少触发词")
    if not entry.workflow:
        issues.append("缺少步骤")
    if parse_confidence_value(entry.confidence) == 0:
        issues.append("缺少有效抽取置信度")
    if not entry.evidence:
        issues.append("缺少抽取依据")
    return issues


def split_approvable_entries(
    entries: list[LearnedSkillEntry],
    rejected_lookup: RejectedHistoryLookup,
    approve_note: str,
) -> tuple[list[LearnedSkillEntry], list[tuple[LearnedSkillEntry, list[str]]]]:
    approved: list[LearnedSkillEntry] = []
    blocked: list[tuple[LearnedSkillEntry, list[str]]] = []
    for entry in entries:
        issues = approval_issues(entry)
        rejected_count, _, _ = match_rejected_history(entry, rejected_lookup)
        if rejected_count and not approve_note.strip():
            issues.append("存在拒绝历史，重新批准时必须提供 --approve-note 说明变化原因")
        if issues:
            blocked.append((entry, issues))
            continue
        approved.append(entry)
    return approved, blocked


def audit_line(action: str, entry: LearnedSkillEntry, note: str) -> str:
    source = entry.source_session_id or "unknown"
    title = entry.source_title or entry.name
    details = [f"来源会话 {source}", f"来源标题 {title}"]
    if entry.confidence:
        details.append(f"抽取置信度 {render_confidence(entry.confidence)}")
    if entry.evidence:
        details.append(f"抽取依据 {entry.evidence}")
    if note:
        details.append(f"审核备注 {note}")
    return f"{action}技能卡片：{entry.name}（{'，'.join(details)}）"


def audit_review(
    memory_path: Path,
    approved_entries: list[LearnedSkillEntry],
    rejected_entries: list[LearnedSkillEntry],
    approve_note: str,
    reject_note: str,
) -> None:
    if not approved_entries and not rejected_entries:
        return

    command = [
        sys.executable,
        str(UPDATE_MEMORY_SCRIPT),
        "--memory-file",
        str(memory_path),
        "--date",
        datetime.now().strftime("%Y-%m-%d"),
        "--title",
        "审核技能卡片",
    ]
    for entry in approved_entries:
        command.extend(["--summary", audit_line("批准", entry, approve_note)])
    for entry in rejected_entries:
        command.extend(["--summary", audit_line("拒绝", entry, reject_note)])
    completed = subprocess.run(command, text=True, capture_output=True)
    if completed.returncode != 0:
        raise RuntimeError("Failed to append review audit entry to memory.md")


def main() -> int:
    args = parse_args()
    skills_path = Path(args.skills_file)
    pending_path = Path(args.pending_skills_file)
    memory_path = Path(args.memory_file)
    rejected_path = Path(args.rejected_skills_file)

    approved_content, approved_title, approved_intro, approved_entries = load_skill_entries(
        skills_path,
        DEFAULT_SKILLS_TITLE,
        DEFAULT_SKILLS_INTRO,
    )
    pending_content, pending_title, pending_intro, pending_entries = load_skill_entries(
        pending_path,
        DEFAULT_PENDING_SKILLS_TITLE,
        DEFAULT_PENDING_SKILLS_INTRO,
    )
    rejected_content, rejected_title, rejected_intro, rejected_history_entries = load_skill_entries(
        rejected_path,
        DEFAULT_REJECTED_SKILLS_TITLE,
        DEFAULT_REJECTED_SKILLS_INTRO,
    )

    changed_paths: list[Path] = []
    rejected_entries: list[LearnedSkillEntry] = []
    rejected_archive_entries: list[LearnedSkillEntry] = []
    rejected_lookup = build_rejected_history_lookup(rejected_history_entries)

    entries_to_approve: list[LearnedSkillEntry] = []
    blocked_approvals: list[tuple[LearnedSkillEntry, list[str]]] = []
    if args.approve_all:
        approvable_entries, blocked_approvals = split_approvable_entries(
            pending_entries,
            rejected_lookup,
            args.approve_note,
        )
        entries_to_approve = approvable_entries
        pending_entries = [entry for entry, _ in blocked_approvals]
    elif args.approve:
        matched, pending_entries, missing = select_entries(pending_entries, args.approve)
        approvable_entries, blocked_approvals = split_approvable_entries(
            matched,
            rejected_lookup,
            args.approve_note,
        )
        entries_to_approve = approvable_entries
        pending_entries = [entry for entry, _ in blocked_approvals] + pending_entries
        for name in missing:
            print(f"[myskill] pending learned skill not found for approval: {name}", file=sys.stderr)
    for entry, issues in blocked_approvals:
        print(
            f"[myskill] approval blocked for {entry.name}: {'；'.join(issues)}",
            file=sys.stderr,
        )

    if entries_to_approve:
        approved_entries = merge_learned_skills(
            approved_entries,
            [sanitized_approved_skill(entry) for entry in entries_to_approve],
        )

    if args.reject:
        rejected_entries, pending_entries, missing = select_entries(pending_entries, args.reject)
        reviewed_at = datetime.now().isoformat(timespec="seconds")
        rejected_archive_entries = [
            rejected_reviewed_skill(entry, args.reject_note, reviewed_at) for entry in rejected_entries
        ]
        for name in missing:
            print(f"[myskill] pending learned skill not found for rejection: {name}", file=sys.stderr)

    if entries_to_approve:
        approved_changed = write_skill_entries(
            skills_path,
            approved_content,
            approved_title,
            approved_intro,
            approved_entries,
        )
        if approved_changed:
            changed_paths.append(skills_path)

    pending_changed = write_skill_entries(
        pending_path,
        pending_content,
        pending_title,
        pending_intro,
        pending_entries,
    )
    if pending_changed:
        changed_paths.append(pending_path)

    if rejected_archive_entries:
        rejected_history_entries = append_unique_learned_skills(rejected_history_entries, rejected_archive_entries)
        rejected_lookup = build_rejected_history_lookup(rejected_history_entries)
        rejected_changed = write_skill_entries(
            rejected_path,
            rejected_content,
            rejected_title,
            rejected_intro,
            rejected_history_entries,
        )
        if rejected_changed:
            changed_paths.append(rejected_path)

    if entries_to_approve or rejected_entries:
        audit_review(memory_path, entries_to_approve, rejected_entries, args.approve_note, args.reject_note)

    if args.list:
        print_pending(
            pending_entries,
            args.verbose,
            rejected_lookup,
        )
    if args.list_rejected:
        print_rejected_entries(rejected_history_entries, args.verbose)
    if args.show_history:
        show_rejected_history(rejected_history_entries, args.show_history)

    if not changed_paths:
        if not any([args.list, args.list_rejected, args.show_history]):
            print("No changes made.")
        return 0

    for path in changed_paths:
        print(f"Updated {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
