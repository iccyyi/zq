#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import codex_auto_archive
import update_memory


UPDATE_MEMORY_SCRIPT = SCRIPTS_DIR / "update_memory.py"
REVIEW_SCRIPT = SCRIPTS_DIR / "review_learned_skills.py"


class MySkillTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="myskill-tests-")
        self.root = Path(self.temp_dir.name)
        self.memory_path = self.root / "memory.md"
        self.approved_path = self.root / "learned_skills.md"
        self.pending_path = self.root / "pending_learned_skills.md"
        self.rejected_path = self.root / "rejected_learned_skills.md"

        self.memory_path.write_text(
            update_memory.render_memory(
                update_memory.DEFAULT_TITLE,
                [update_memory.DEFAULT_INTRO],
                {name: [] for name in update_memory.MEMORY_SECTION_ORDER if name != "Conversation Summaries"},
                [],
            ),
            encoding="utf-8",
        )
        self.approved_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_SKILLS_TITLE,
                [update_memory.DEFAULT_SKILLS_INTRO],
                [],
            ),
            encoding="utf-8",
        )
        self.pending_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_PENDING_SKILLS_TITLE,
                [update_memory.DEFAULT_PENDING_SKILLS_INTRO],
                [],
            ),
            encoding="utf-8",
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [],
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def run_script(self, script: Path, *args: str, expect_success: bool = True) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(
            [sys.executable, str(script), *args],
            text=True,
            capture_output=True,
            cwd=str(SKILL_DIR),
        )
        if expect_success and completed.returncode != 0:
            self.fail(f"{script.name} failed: stdout={completed.stdout}\nstderr={completed.stderr}")
        return completed

    def write_json(self, filename: str, payload: object, encoding: str = "utf-8") -> Path:
        path = self.root / filename
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding=encoding)
        return path

    def test_pending_keeps_same_name_from_different_sources(self) -> None:
        skill1 = self.write_json(
            "pending-1.json",
            {
                "name": "论文修改原则",
                "triggers": ["润色论文"],
                "applies_to": ["中文工科论文"],
                "workflow": ["先锁定原意和边界"],
                "checks": ["术语统一"],
                "avoid": ["无依据扩写"],
                "commands": [],
                "references": [],
                "source_session_id": "session-a",
                "source_title": "第一次会话",
                "archived_at": "2026-03-11T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "多次围绕同一类论文修改动作形成了稳定步骤。",
            },
        )
        skill2 = self.write_json(
            "pending-2.json",
            {
                "name": "论文修改原则",
                "triggers": ["按意见改论文"],
                "applies_to": ["毕业论文修改"],
                "workflow": ["先修逻辑结构再润色表达"],
                "checks": ["章节衔接自然"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-b",
                "source_title": "第二次会话",
                "archived_at": "2026-03-11T11:00:00",
                "review_status": "pending",
                "confidence": 5,
                "evidence": "不同来源会话都沉淀出相近的修改方法。",
            },
        )

        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(skill1),
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(skill2),
        )

        content = self.pending_path.read_text(encoding="utf-8")
        self.assertEqual(content.count("### 论文修改原则"), 2)
        self.assertIn("来源会话: session-a", content)
        self.assertIn("来源会话: session-b", content)
        self.assertIn("抽取置信度: 4/5", content)
        self.assertIn("抽取依据: 多次围绕同一类论文修改动作形成了稳定步骤。", content)

    def test_approved_merges_by_name(self) -> None:
        skill1 = self.write_json(
            "approved-1.json",
            {
                "name": "日志排错流程",
                "triggers": ["排查报错"],
                "applies_to": ["脚本问题"],
                "workflow": ["先复现再缩小范围"],
                "checks": ["确认返回码"],
                "avoid": [],
                "commands": [],
                "references": [],
            },
        )
        skill2 = self.write_json(
            "approved-2.json",
            {
                "name": "日志排错流程",
                "triggers": ["定位失败原因"],
                "applies_to": ["命令行问题"],
                "workflow": ["补最小复现"],
                "checks": ["核对输入输出"],
                "avoid": ["跳过日志"],
                "commands": [],
                "references": [],
            },
        )

        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--learned-skill-file",
            str(skill1),
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--learned-skill-file",
            str(skill2),
        )

        content = self.approved_path.read_text(encoding="utf-8")
        self.assertEqual(content.count("### 日志排错流程"), 1)
        self.assertIn("步骤: 先复现再缩小范围", content)
        self.assertIn("步骤: 补最小复现", content)

    def test_bom_json_file_is_supported(self) -> None:
        skill = self.write_json(
            "bom-skill.json",
            {
                "name": "表格兼容性排查",
                "triggers": ["手机端乱码"],
                "applies_to": ["xlsx 文件"],
                "workflow": ["先检查是否为扩展格式"],
                "checks": ["确认图片嵌入方式"],
                "avoid": [],
                "commands": [],
                "references": [],
            },
            encoding="utf-8-sig",
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--learned-skill-file",
            str(skill),
        )
        content = self.approved_path.read_text(encoding="utf-8")
        self.assertIn("### 表格兼容性排查", content)

    def test_old_format_learned_skills_is_compatible(self) -> None:
        old_content = """# MySkill Learned Skills

只保留可跨会话复用的工作流。

## Skill Entries

### 论文修改原则
- 触发: 润色论文
- 适用: 中文工科论文
- 步骤: 先锁定原意和边界
- 检查: 术语统一
"""
        title, intro_lines, entries = update_memory.parse_learned_skills(old_content)
        self.assertEqual(title, "# MySkill Learned Skills")
        self.assertEqual(intro_lines, ["只保留可跨会话复用的工作流。"])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].name, "论文修改原则")
        self.assertEqual(entries[0].source_session_id, "")
        self.assertEqual(entries[0].review_status, "")

    def test_review_cli_rejects_conflicting_flags(self) -> None:
        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve-all",
            "--approve",
            "论文修改原则",
            expect_success=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("cannot be combined", completed.stderr)

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "论文修改原则",
            "--reject",
            "论文修改原则",
            expect_success=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("cannot be approved and rejected", completed.stderr)

    def test_review_moves_entries_and_writes_memory_audit(self) -> None:
        skill1 = self.write_json(
            "review-1.json",
            {
                "name": "论文修改原则",
                "triggers": ["润色论文"],
                "applies_to": ["中文工科论文"],
                "workflow": ["先锁定原意和边界"],
                "checks": ["术语统一"],
                "avoid": ["无依据扩写"],
                "commands": [],
                "references": [],
                "source_session_id": "session-1",
                "source_title": "论文会话",
                "archived_at": "2026-03-11T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "同类论文修改需求重复出现，步骤边界稳定。",
            },
        )
        skill2 = self.write_json(
            "review-2.json",
            {
                "name": "日志排错流程",
                "triggers": ["定位报错"],
                "applies_to": ["命令行问题"],
                "workflow": ["先复现再缩小范围"],
                "checks": ["确认返回码"],
                "avoid": ["跳过最小复现"],
                "commands": [],
                "references": [],
                "source_session_id": "session-2",
                "source_title": "排错会话",
                "archived_at": "2026-03-11T11:00:00",
                "review_status": "pending",
                "confidence": 3,
                "evidence": "对排错过程给出了可复用的顺序化操作。",
            },
        )

        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(skill1),
            "--learned-skill-file",
            str(skill2),
        )
        self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--memory-file",
            str(self.memory_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "论文修改原则",
            "--approve-note",
            "人工确认可跨会话复用",
            "--reject",
            "日志排错流程",
            "--reject-note",
            "当前仍过度依赖原会话上下文",
        )

        approved_content = self.approved_path.read_text(encoding="utf-8")
        pending_content = self.pending_path.read_text(encoding="utf-8")
        rejected_content = self.rejected_path.read_text(encoding="utf-8")
        memory_content = self.memory_path.read_text(encoding="utf-8")

        self.assertIn("### 论文修改原则", approved_content)
        self.assertNotIn("来源会话:", approved_content)
        self.assertNotIn("审核状态:", approved_content)
        self.assertNotIn("抽取置信度:", approved_content)
        self.assertNotIn("抽取依据:", approved_content)
        self.assertNotIn("### 论文修改原则", pending_content)
        self.assertNotIn("### 日志排错流程", pending_content)
        self.assertIn("### 日志排错流程", rejected_content)
        self.assertIn("审核状态: rejected", rejected_content)
        self.assertIn("审核备注: 当前仍过度依赖原会话上下文", rejected_content)
        self.assertIn("审核时间:", rejected_content)
        self.assertIn("批准技能卡片：论文修改原则", memory_content)
        self.assertIn("抽取置信度 4/5", memory_content)
        self.assertIn("审核备注 人工确认可跨会话复用", memory_content)
        self.assertIn("拒绝技能卡片：日志排错流程", memory_content)
        self.assertIn("审核备注 当前仍过度依赖原会话上下文", memory_content)

    def test_review_list_verbose_shows_pending_metadata(self) -> None:
        skill = self.write_json(
            "verbose.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-v",
                "source_title": "审核列表",
                "archived_at": "2026-03-11T12:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "该条目同时包含来源、步骤和明确复用边界。",
            },
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--list",
            "--verbose",
        )
        self.assertIn("session-v", completed.stdout)
        self.assertIn("4/5", completed.stdout)
        self.assertIn("该条目同时包含来源、步骤和明确复用边界。", completed.stdout)

    def test_review_blocks_incomplete_pending_entry(self) -> None:
        skill = self.write_json(
            "blocked.json",
            {
                "name": "不完整技能卡",
                "triggers": ["待审核技能"],
                "applies_to": ["myskill pending"],
                "workflow": ["先提交至 pending"],
                "checks": [],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-bad",
                "source_title": "缺少信息",
                "archived_at": "2026-03-11T13:00:00",
                "review_status": "pending",
            },
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "不完整技能卡",
        )

        self.assertIn("approval blocked", completed.stderr)
        self.assertNotIn("### 不完整技能卡", self.approved_path.read_text(encoding="utf-8"))
        self.assertIn("### 不完整技能卡", self.pending_path.read_text(encoding="utf-8"))

    def test_review_list_shows_rejected_history_count(self) -> None:
        rejected_skill = self.write_json(
            "rejected-history.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-old",
                "source_title": "旧会话",
                "archived_at": "2026-03-10T10:00:00",
                "review_status": "rejected",
                "reviewed_at": "2026-03-10T11:00:00",
                "review_note": "旧版本缺少清晰边界",
                "confidence": 2,
                "evidence": "当时只有模糊描述，没有稳定步骤。",
            },
        )
        pending_skill = self.write_json(
            "pending-history.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-new",
                "source_title": "新会话",
                "archived_at": "2026-03-12T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "这次补齐了来源、步骤和复用边界。",
            },
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.rejected_path),
            "--skills-template",
            "rejected",
            "--learned-skill-file",
            str(rejected_skill),
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(pending_skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--list",
            "--verbose",
        )

        self.assertIn("历史拒绝次数: 1", completed.stdout)
        self.assertIn("旧版本缺少清晰边界", completed.stdout)

    def test_review_blocks_reapproval_without_approve_note(self) -> None:
        rejected_skill = self.write_json(
            "rejected-reapprove.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-old",
                "source_title": "旧会话",
                "archived_at": "2026-03-10T10:00:00",
                "review_status": "rejected",
                "reviewed_at": "2026-03-10T11:00:00",
                "review_note": "旧版本缺少清晰边界",
                "confidence": 2,
                "evidence": "当时只有模糊描述，没有稳定步骤。",
            },
        )
        pending_skill = self.write_json(
            "pending-reapprove.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-new",
                "source_title": "新会话",
                "archived_at": "2026-03-12T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "这次补齐了来源、步骤和复用边界。",
            },
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.rejected_path),
            "--skills-template",
            "rejected",
            "--learned-skill-file",
            str(rejected_skill),
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(pending_skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "工作流审视清单",
        )

        self.assertIn("approval blocked", completed.stderr)
        self.assertIn("--approve-note", completed.stderr)
        self.assertNotIn("### 工作流审视清单", self.approved_path.read_text(encoding="utf-8"))
        self.assertIn("### 工作流审视清单", self.pending_path.read_text(encoding="utf-8"))

    def test_review_allows_reapproval_with_approve_note(self) -> None:
        rejected_skill = self.write_json(
            "rejected-allow.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-old",
                "source_title": "旧会话",
                "archived_at": "2026-03-10T10:00:00",
                "review_status": "rejected",
                "reviewed_at": "2026-03-10T11:00:00",
                "review_note": "旧版本缺少清晰边界",
                "confidence": 2,
                "evidence": "当时只有模糊描述，没有稳定步骤。",
            },
        )
        pending_skill = self.write_json(
            "pending-allow.json",
            {
                "name": "工作流审视清单",
                "triggers": ["审核 learned skill"],
                "applies_to": ["myskill pending"],
                "workflow": ["先看元数据再决定是否批准"],
                "checks": ["核对抽取依据"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-new",
                "source_title": "新会话",
                "archived_at": "2026-03-12T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "这次补齐了来源、步骤和复用边界。",
            },
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.rejected_path),
            "--skills-template",
            "rejected",
            "--learned-skill-file",
            str(rejected_skill),
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(pending_skill),
        )

        self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "工作流审视清单",
            "--approve-note",
            "本次补齐了复用边界和稳定步骤",
        )

        self.assertIn("### 工作流审视清单", self.approved_path.read_text(encoding="utf-8"))
        self.assertNotIn("### 工作流审视清单", self.pending_path.read_text(encoding="utf-8"))

    def test_apply_rejected_history_downgrades_confidence_and_appends_review_hint(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="工作流审视清单",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="旧版本缺少清晰边界",
            confidence=2,
            evidence="当时只有模糊描述，没有稳定步骤。",
        )
        adjusted = codex_auto_archive.apply_rejected_history(
            [
                {
                    "name": "工作流审视清单",
                    "triggers": ["审核 learned skill"],
                    "applies_to": ["myskill pending"],
                    "workflow": ["先看元数据再决定是否批准"],
                    "checks": ["核对抽取依据"],
                    "avoid": [],
                    "commands": [],
                    "references": [],
                    "confidence": 4,
                    "evidence": "这次补齐了来源、步骤和复用边界。",
                }
            ],
            [rejected_entry],
        )

        self.assertEqual(adjusted[0]["confidence"], 3)
        self.assertIn("命中过往拒绝历史 1 次", adjusted[0]["evidence"])
        self.assertIn("旧版本缺少清晰边界", adjusted[0]["evidence"])
        self.assertIn("需人工复审", adjusted[0]["evidence"])

    def test_archive_session_file_applies_rejected_history_before_persist(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="工作流审视清单",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="旧版本缺少清晰边界",
            confidence=2,
            evidence="当时只有模糊描述，没有稳定步骤。",
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [rejected_entry],
            ),
            encoding="utf-8",
        )

        session_path = self.root / "session.jsonl"
        state_path = self.root / "state.json"
        session_path.write_text("", encoding="utf-8")
        delta = codex_auto_archive.SessionDelta(
            session_path=session_path,
            session_id="session-1",
            cwd=self.root,
            turns=[],
            processed_line_count=1,
        )
        summary = {
            "should_save": True,
            "learned_skills": [
                {
                    "name": "工作流审视清单",
                    "triggers": ["审核 learned skill"],
                    "applies_to": ["myskill pending"],
                    "workflow": ["先看元数据再决定是否批准"],
                    "checks": ["核对抽取依据"],
                    "avoid": [],
                    "commands": [],
                    "references": [],
                    "confidence": 4,
                    "evidence": "这次补齐了来源、步骤和复用边界。",
                }
            ],
        }

        with mock.patch.object(codex_auto_archive, "load_state", return_value={"version": 1, "sessions": {}}):
            with mock.patch.object(codex_auto_archive, "extract_delta", return_value=delta):
                with mock.patch.object(codex_auto_archive, "summarize_delta", return_value=summary):
                    with mock.patch.object(codex_auto_archive, "persist_summary") as persist_mock:
                        with mock.patch.object(codex_auto_archive, "save_state"):
                            archived = codex_auto_archive.archive_session_file(
                                session_path,
                                state_path,
                                self.memory_path,
                                self.pending_path,
                                self.rejected_path,
                                False,
                            )

        self.assertTrue(archived)
        persisted_summary = persist_mock.call_args.args[0]
        self.assertEqual(persisted_summary["learned_skills"][0]["confidence"], 3)
        self.assertIn("命中过往拒绝历史 1 次", persisted_summary["learned_skills"][0]["evidence"])

    def test_resolve_codex_cmd_prefers_env_and_recursive_guard(self) -> None:
        with mock.patch.dict(os.environ, {codex_auto_archive.CODEX_CMD_ENV: "custom-codex"}, clear=False):
            self.assertEqual(codex_auto_archive.resolve_codex_cmd(), "custom-codex")

        with self.assertRaises(SystemExit) as ctx:
            with mock.patch.dict(os.environ, {codex_auto_archive.WRAPPER_ACTIVE_ENV: "1"}, clear=False):
                codex_auto_archive.main([])
        self.assertIn("recursive wrapper invocation", str(ctx.exception))

    def test_resolve_codex_cmd_raises_when_unavailable(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch("shutil.which", return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    codex_auto_archive.resolve_codex_cmd()
        self.assertIn(codex_auto_archive.CODEX_CMD_ENV, str(ctx.exception))

    def test_persist_summary_without_learned_skills_does_not_emit_pending_args(self) -> None:
        summary = {
            "stable_preferences": [],
            "durable_context": [],
            "key_paths": [],
            "useful_commands": [],
            "summary_points": ["仅更新记忆"],
            "key_decisions": [],
            "open_follow_ups": [],
            "references": [],
            "learned_skills": [],
            "title": "测试摘要",
            "workspace_memory": {},
        }
        with mock.patch("subprocess.run") as run_mock:
            run_mock.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            codex_auto_archive.persist_summary(
                summary,
                self.memory_path,
                self.pending_path,
                self.root,
                "2026-03-11",
                False,
            )
        command = run_mock.call_args.args[0]
        self.assertIn("--skills-template", command)
        self.assertIn("pending", command)
        self.assertNotIn("--learned-skill-json", command)

    def test_persist_workspace_memory_invokes_session_memory_capture(self) -> None:
        workspace_memory = {
            "overview": "项目总览",
            "focus": "当前焦点",
            "notes": "补充说明",
            "completed": ["完成事项"],
            "next_steps": ["下一步"],
            "blockers": ["阻塞项"],
            "references": ["src/main.py"],
        }
        with mock.patch.object(codex_auto_archive, "SESSION_MEMORY_SCRIPT", self.root / "session_memory.py"):
            (self.root / "session_memory.py").write_text("# placeholder\n", encoding="utf-8")
            with mock.patch("subprocess.run") as run_mock:
                run_mock.return_value = mock.Mock(returncode=0, stdout="", stderr="")
                codex_auto_archive.persist_workspace_memory(self.root, workspace_memory, False)
        command = run_mock.call_args.args[0]
        self.assertEqual(command[2], "capture")
        self.assertIn("--root", command)
        self.assertIn("项目总览", command)
        self.assertIn("当前焦点", command)

    def test_persist_workspace_memory_skips_when_session_memory_missing(self) -> None:
        workspace_memory = {
            "overview": "项目总览",
            "focus": "当前焦点",
            "notes": "补充说明",
            "completed": ["完成事项"],
            "next_steps": ["下一步"],
            "blockers": ["阻塞项"],
            "references": ["src/main.py"],
        }
        with mock.patch.object(codex_auto_archive, "SESSION_MEMORY_SCRIPT", self.root / "missing_session_memory.py"):
            with mock.patch("subprocess.run") as run_mock:
                codex_auto_archive.persist_workspace_memory(self.root, workspace_memory, False)
        run_mock.assert_not_called()

    def test_review_list_rejected_outputs_entries(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="draft-playbook",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata"],
            checks=["confirm evidence"],
            source_session_id="session-old",
            source_title="history source",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="too vague",
            confidence=2,
            evidence="missing reusable boundary",
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [rejected_entry],
            ),
            encoding="utf-8",
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--list-rejected",
        )

        self.assertIn("Rejected learned skills: 1", completed.stdout)
        self.assertIn("draft-playbook", completed.stdout)
        self.assertIn("too vague", completed.stdout)

    def test_review_show_history_outputs_named_entries(self) -> None:
        older_entry = update_memory.LearnedSkillEntry(
            name="draft-playbook",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata"],
            checks=["confirm evidence"],
            source_session_id="session-old",
            source_title="older source",
            archived_at="2026-03-09T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-09T11:00:00",
            review_note="too vague",
            confidence=2,
            evidence="missing reusable boundary",
        )
        newer_entry = update_memory.LearnedSkillEntry(
            name="draft-playbook",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata"],
            checks=["confirm evidence"],
            source_session_id="session-new",
            source_title="newer source",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="still depends on session details",
            confidence=3,
            evidence="still not stable enough",
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [older_entry, newer_entry],
            ),
            encoding="utf-8",
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--show-history",
            "draft-playbook",
        )

        self.assertIn("Rejected history for draft-playbook: 2", completed.stdout)
        self.assertIn("still depends on session details", completed.stdout)
        self.assertIn("too vague", completed.stdout)
        self.assertLess(
            completed.stdout.index("still depends on session details"),
            completed.stdout.index("too vague"),
        )

    def test_review_list_uses_similar_signature_history(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="old-approval-checklist",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata", "confirm reusable boundary"],
            checks=["confirm evidence"],
            source_session_id="session-old",
            source_title="history source",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="history note",
            confidence=2,
            evidence="missing reusable boundary",
        )
        pending_skill = self.write_json(
            "pending-similar-list.json",
            {
                "name": "new-approval-checklist",
                "triggers": ["review learned skill"],
                "applies_to": ["pending cards"],
                "workflow": ["inspect source metadata", "confirm reusable boundary"],
                "checks": ["confirm evidence"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-new",
                "source_title": "pending source",
                "archived_at": "2026-03-12T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "now includes the reusable boundary",
            },
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [rejected_entry],
            ),
            encoding="utf-8",
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(pending_skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--list",
            "--verbose",
        )

        self.assertIn("new-approval-checklist", completed.stdout)
        self.assertIn("history note", completed.stdout)
        self.assertIn("相似内容签名", completed.stdout)

    def test_review_blocks_similar_signature_reapproval_without_approve_note(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="old-approval-checklist",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata", "confirm reusable boundary"],
            checks=["confirm evidence"],
            source_session_id="session-old",
            source_title="history source",
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="history note",
            confidence=2,
            evidence="missing reusable boundary",
        )
        pending_skill = self.write_json(
            "pending-similar-approve.json",
            {
                "name": "new-approval-checklist",
                "triggers": ["review learned skill"],
                "applies_to": ["pending cards"],
                "workflow": ["inspect source metadata", "confirm reusable boundary"],
                "checks": ["confirm evidence"],
                "avoid": [],
                "commands": [],
                "references": [],
                "source_session_id": "session-new",
                "source_title": "pending source",
                "archived_at": "2026-03-12T10:00:00",
                "review_status": "pending",
                "confidence": 4,
                "evidence": "now includes the reusable boundary",
            },
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [rejected_entry],
            ),
            encoding="utf-8",
        )
        self.run_script(
            UPDATE_MEMORY_SCRIPT,
            "--skills-file",
            str(self.pending_path),
            "--skills-template",
            "pending",
            "--learned-skill-file",
            str(pending_skill),
        )

        completed = self.run_script(
            REVIEW_SCRIPT,
            "--skills-file",
            str(self.approved_path),
            "--pending-skills-file",
            str(self.pending_path),
            "--rejected-skills-file",
            str(self.rejected_path),
            "--approve",
            "new-approval-checklist",
        )

        self.assertIn("approval blocked", completed.stderr)
        self.assertIn("--approve-note", completed.stderr)
        self.assertNotIn("### new-approval-checklist", self.approved_path.read_text(encoding="utf-8"))
        self.assertIn("### new-approval-checklist", self.pending_path.read_text(encoding="utf-8"))

    def test_apply_rejected_history_matches_similar_signature(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="old-approval-checklist",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata", "confirm reusable boundary"],
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="history note",
            confidence=2,
            evidence="missing reusable boundary",
        )
        adjusted = codex_auto_archive.apply_rejected_history(
            [
                {
                    "name": "new-approval-checklist",
                    "triggers": ["review learned skill"],
                    "applies_to": ["pending cards"],
                    "workflow": ["inspect source metadata", "confirm reusable boundary"],
                    "checks": ["confirm evidence"],
                    "avoid": [],
                    "commands": [],
                    "references": [],
                    "confidence": 4,
                    "evidence": "now includes the reusable boundary",
                }
            ],
            [rejected_entry],
        )

        self.assertEqual(adjusted[0]["confidence"], 3)
        self.assertIn("相似内容签名", adjusted[0]["evidence"])
        self.assertIn("history note", adjusted[0]["evidence"])

    def test_archive_session_file_applies_similar_signature_history_before_persist(self) -> None:
        rejected_entry = update_memory.LearnedSkillEntry(
            name="old-approval-checklist",
            triggers=["review learned skill"],
            applies_to=["pending cards"],
            workflow=["inspect source metadata", "confirm reusable boundary"],
            archived_at="2026-03-10T10:00:00",
            review_status="rejected",
            reviewed_at="2026-03-10T11:00:00",
            review_note="history note",
            confidence=2,
            evidence="missing reusable boundary",
        )
        self.rejected_path.write_text(
            update_memory.render_learned_skills(
                update_memory.DEFAULT_REJECTED_SKILLS_TITLE,
                [update_memory.DEFAULT_REJECTED_SKILLS_INTRO],
                [rejected_entry],
            ),
            encoding="utf-8",
        )

        session_path = self.root / "session-similar.jsonl"
        state_path = self.root / "state-similar.json"
        session_path.write_text("", encoding="utf-8")
        delta = codex_auto_archive.SessionDelta(
            session_path=session_path,
            session_id="session-similar",
            cwd=self.root,
            turns=[],
            processed_line_count=1,
        )
        summary = {
            "should_save": True,
            "learned_skills": [
                {
                    "name": "new-approval-checklist",
                    "triggers": ["review learned skill"],
                    "applies_to": ["pending cards"],
                    "workflow": ["inspect source metadata", "confirm reusable boundary"],
                    "checks": ["confirm evidence"],
                    "avoid": [],
                    "commands": [],
                    "references": [],
                    "confidence": 4,
                    "evidence": "now includes the reusable boundary",
                }
            ],
        }

        with mock.patch.object(codex_auto_archive, "load_state", return_value={"version": 1, "sessions": {}}):
            with mock.patch.object(codex_auto_archive, "extract_delta", return_value=delta):
                with mock.patch.object(codex_auto_archive, "summarize_delta", return_value=summary):
                    with mock.patch.object(codex_auto_archive, "persist_summary") as persist_mock:
                        with mock.patch.object(codex_auto_archive, "save_state"):
                            archived = codex_auto_archive.archive_session_file(
                                session_path,
                                state_path,
                                self.memory_path,
                                self.pending_path,
                                self.rejected_path,
                                False,
                            )

        self.assertTrue(archived)
        persisted_summary = persist_mock.call_args.args[0]
        self.assertEqual(persisted_summary["learned_skills"][0]["confidence"], 3)
        self.assertIn("相似内容签名", persisted_summary["learned_skills"][0]["evidence"])
        self.assertIn("history note", persisted_summary["learned_skills"][0]["evidence"])


if __name__ == "__main__":
    unittest.main()
