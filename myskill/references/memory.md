# MySkill Memory

只保留对未来还有复用价值的信息，避免把这里写成原始聊天记录。

## Stable Preferences


## Durable Context

- 这里用于沉淀 skill 自身的长期记忆，不用于保存单个项目的临时进展。
- 可复用方法应进入 `references/learned_skills.md`，而不是长期堆积在摘要里。
- 自动抽取的候选 workflow 先进入 `references/pending_learned_skills.md`，审核后再进入正式技能库。
- 若安装了 `session-memory`，项目/工作区状态应外置到对应工作区；未安装时可跳过，不阻塞本 skill。
- 若系统找不到 Codex CLI，可设置环境变量 `MYSKILL_CODEX_CMD` 指向真实命令。
- 这个公开 bundle 默认同时分发 `myskill` 与 `session-memory`，并通过根目录 `install.ps1` 安装。

## Key Paths

- `references/memory.md`
- `references/learned_skills.md`
- `references/pending_learned_skills.md`
- `references/rejected_learned_skills.md`
- `scripts/update_memory.py`
- `scripts/review_learned_skills.py`
- `scripts/codex_auto_archive.py`
- `../install.ps1`

## Useful Commands

- `python scripts/update_memory.py --help`
- `python scripts/review_learned_skills.py --list`
- `python scripts/review_learned_skills.py --list --verbose`
- `python scripts/review_learned_skills.py --list-rejected`
- `python scripts/codex_auto_archive.py --help`
- `powershell -ExecutionPolicy Bypass -File ..\\install.ps1`

## Key Decisions

- 公开版默认不携带任何用户私有记忆、个人路径、工作区上下文或机器专属命令。
- 公开分发时，应优先保持 skill 通用化；用户自己的项目记忆和 learned skills 由安装后的实际使用再逐步沉淀。
- 缺少 `session-memory` 时，自动归档脚本应跳过工作区状态写入，而不是直接报错。
- 找不到 `codex` 或 `codex-raw` 时，应提示用户配置 `MYSKILL_CODEX_CMD`，而不是依赖硬编码本机路径。
- 为了让别人装上后立刻可用，公开 bundle 应至少包含 `myskill`、`session-memory` 和一键安装脚本。

## Open Follow-ups

- 按实际使用继续补充新的 learned skills。
- 如需公开分发，优先在独立仓库中维护这个干净版本。

## Archived Insights


## Conversation Summaries
