# MySkill Learned Skills

只保留可跨会话复用的工作流、修改原则、排错方法与触发条件，避免记录一次性操作。

## Skill Entries

### 手动沉淀对话记忆
- 触发: 保存这次对话, 记住这个约定, 更新 myskill
- 适用: 需要把长期偏好、关键路径、命令、决策或后续事项沉淀到 skill
- 步骤: 先区分稳定信息与项目临时状态
- 步骤: 先读 `references/memory.md` 与 `references/learned_skills.md`，避免重复写入
- 步骤: 用 `scripts/update_memory.py` 分类写入 preference、context、path、command、decision、summary
- 步骤: 若产出了可跨会话复用的方法，再补到 `references/learned_skills.md`
- 检查: 不写入秘密、临时日志或一次性原始输出
- 检查: 摘要使用绝对日期并保持去重
- 避免: 把项目级进展直接堆进 `memory.md`
- 避免: 把一次性聊天原文当作长期记忆保存
- 命令: `python scripts/update_memory.py --help`
- 参考: `references/memory.md`
- 参考: `scripts/update_memory.py`

### 审核待处理技能卡
- 触发: 审核 learned skills, 批准技能卡, 拒绝候选技能卡
- 适用: `references/pending_learned_skills.md` 中的候选 workflow
- 步骤: 先用 `--list --verbose` 查看来源、步骤、置信度和依据
- 步骤: 缺少来源元数据、触发词、步骤、置信度或依据时先补全，不要直接批准
- 步骤: 有 reject 历史时，重新批准必须附带 `--approve-note`
- 步骤: 审核完成后回读 `learned_skills.md`、`pending_learned_skills.md` 与 `rejected_learned_skills.md`
- 检查: 正式技能库只保留可跨会话复用的方法
- 检查: 拒绝条目保留审核备注，便于后续追溯
- 避免: 用 `approve` 把不完整或一次性的流程推进正式库
- 命令: `python scripts/review_learned_skills.py --list --verbose`
- 命令: `python scripts/review_learned_skills.py --approve "<name>" --approve-note "<what changed>"`
- 命令: `python scripts/review_learned_skills.py --reject "<name>" --reject-note "<reason>"`
- 参考: `references/pending_learned_skills.md`
- 参考: `references/rejected_learned_skills.md`
- 参考: `scripts/review_learned_skills.py`

### 初始化项目级会话记忆
- 触发: 记住这个项目, 初始化项目记忆, 保存工作区状态
- 适用: 需要在具体工作目录下创建可恢复的 `AGENTS.md`、`HANDOFF.md`、`TODO.md`
- 步骤: 安装 `session-memory` 后，先对目标项目运行 `init`
- 步骤: 在有稳定偏好或阶段进展时，用 `capture` 写入偏好、focus、completed、next-step、reference
- 步骤: 新会话开始时用 `restore` 恢复项目状态
- 步骤: 每次写入后再运行 `validate`
- 检查: 只保存项目级持久状态，不把长篇聊天原文写入工作区文件
- 检查: 保留用户在 managed block 之外的原始内容
- 避免: 把 skill 自身知识与单个项目状态混在一起
- 命令: `python ../session-memory/scripts/session_memory.py init --root <project-root>`
- 命令: `python ../session-memory/scripts/session_memory.py capture --root <project-root> --focus "<current focus>"`
- 命令: `python ../session-memory/scripts/session_memory.py restore --root <project-root>`
- 命令: `python ../session-memory/scripts/session_memory.py validate --root <project-root>`
- 参考: `../session-memory/SKILL.md`
- 参考: `../session-memory/scripts/session_memory.py`
