# myskill-bundle

一个可公开分发的 Codex bundle，包含：

- `myskill`：把对话中的长期记忆与可复用工作流沉淀为技能资产
- `session-memory`：把项目级状态外置到 `AGENTS.md`、`HANDOFF.md`、`TODO.md` 和 `.session-memory/state.json`
- `install.ps1`：一键安装脚本

这个 bundle 默认不包含作者的个人 `memory.md`、私有工作区上下文或本机绝对路径。

## 目录结构

```text
myskill-bundle/
├─ install.ps1
├─ myskill/
└─ session-memory/
```

## 快速安装

把仓库克隆到本地后，在 bundle 根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

默认会把 `myskill` 和 `session-memory` 安装到：

```text
~/.codex/skills
```

安装完成后重启 Codex。

## 安装并初始化项目记忆

如果你想在安装时顺手初始化某个项目目录：

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 `
  -InitProjectRoot "D:\your-project" `
  -ProjectName "your-project" `
  -Overview "project overview" `
  -Preference @('Reply in Chinese','Keep comments concise')
```

执行后会在目标项目下生成：

- `AGENTS.md`
- `HANDOFF.md`
- `TODO.md`
- `.session-memory/state.json`

## 常用参数

- `-DestRoot`：指定技能安装目录
- `-Overwrite`：覆盖已存在的同名技能目录
- `-InitProjectRoot`：安装后立即初始化项目级 session memory
- `-ProjectName`：初始化项目名
- `-Overview`：初始化项目概述
- `-Preference`：初始化稳定偏好，支持多个值
- `-CodexCmd`：设置用户级 `MYSKILL_CODEX_CMD`
- `-EnableProfileWrapper`：向 PowerShell profile 写入 `codex` / `codex-raw` 包装函数

## 可选验证

```powershell
python .\myskill\tests\test_myskill.py -v
python .\session-memory\scripts\test_session_memory.py
python "$HOME\.codex\skills\session-memory\scripts\session_memory.py" validate --root "D:\your-project"
```

## 适用边界

- 这个仓库提供的是可复用的 skill 引擎和最小初始化能力。
- 用户自己的长期记忆、项目摘要和 learned skills 需要在安装后按实际使用逐步沉淀。
