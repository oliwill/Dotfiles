# AI Agent 配置同步层

跨设备同步 Claude Code / Pi / Codex / OMP / Paseo 的配置与 Skills。密钥不入库，由本机 `secrets.env` 渲染（建议用 1Password 管理）。

## 目录结构

```
agents/
├── skills/                        # 唯一事实来源（~/.agents/skills 的全集）
├── pi/settings.json               # Pi 配置（packages 列表决定扩展，全平台共享）
├── claude/
│   ├── settings.json              # Claude 配置（Mac/Linux 基线）
│   ├── settings-windows.json      # Claude 配置（Windows 变体）
│   ├── CLAUDE.md / rules/         # 全局指令与规则
│   └── agents/                    # 子代理
├── codex/
│   ├── config.toml.tmpl           # Codex 配置（Mac 变体模板）
│   ├── config-windows.toml.tmpl   # Codex 配置（Windows 变体模板）
│   └── AGENTS.md
├── omp/                           # Oh My Pi
├── gemini/GEMINI.md               # Gemini CLI / Antigravity 全局指令
├── paseo/config.json              # Paseo 配置（provider 定义，无密钥，全平台共享）
├── secrets.env.example            # 密钥模板（复制到 ~/.config/dotfiles/secrets.env）
├── apply.sh                       # 应用到本机（仓库 → 家目录）
├── sync.sh                        # 启动时快进，同步远端有变化的文件
└── push.sh                        # 推送明确选定的源文件，可显式回收指引和技能
```

## 首次接入与升级

脚本需要 Git、Bash 和 Python 3.9 或更高版本。Windows 使用 Git Bash，保留原来的 PowerShell 入口。使用软链的 Mac 运行同一条命令，脚本会解析到真实仓库。

新设备先克隆私有仓库，在本机配置所需的密钥，再运行 `bash ~/Dotfiles/agents/apply.sh`。模板仅初始化不存在的文件，保留已有的 Codex 模型、插件、MCP、认证和桌面状态。模板中的占位符优先取同名环境变量，其次取本机密钥文件的简单赋值。不执行文件中的命令。新建 Codex 配置时，缺少凭据的 MCP 单独跳过。Windows 模板的 TestSprite 使用 `TESTSPRITE_API_KEY`。

旧版脚本因 Git 不支持原有超时参数，无法自动升级。每台未更新的设备先在 Bash 或 Git Bash 运行一次以下命令。遇到分支分叉、路径冲突或本地自定义指引时，先核对差异。

```bash
cd -P "$HOME/Dotfiles/agents" &&
  git pull --ff-only --no-autostash origin main &&
  bash apply.sh --only agents/codex/AGENTS.md agents/fish/dotsync.fish
```

## 自动对齐

- fish 在交互启动时通过独立的 `conf.d/dotsync.fish` 后台执行。已有的 zsh 和 Windows PowerShell 启动脚本仍可调用 `bash ~/Dotfiles/agents/sync.sh`。
- 同一仓库只允许一次同步。获取远端有 20 秒超时，仅在 main 上快进。未推送的提交、与远端重叠的本地修改和分叉都会阻止合并。无关的修改和未跟踪文件保留。
- 仅应用远端有变化的受管文件。目标必须不存在、已经一致或与更新前一致。保留已修改的本机内容，不跟随技能软链写入，也不自动删除远端已移除的本机文件。
- 在真实仓库的 Git 目录查看 `dotsync.status`。若出现冲突，运行 `bash ~/Dotfiles/agents/sync.sh` 查看提示。手动合并目标或备份后移走目标，再运行一次。不要删除 `dotsync.pending`，它记录了待处理的起点。
- Codex 技能排重按本机实际安装生成。只在两个副本同时存在时，为内容相同的 pstack 技能以及内置版已存在的 skill-creator 生成路径排除。保留共享技能供其他客户端调用。手工维护的技能排除列表优先。

## 推送修改

直接编辑 `agents/` 中的源文件。路径从仓库根目录起算，先核对差异，再明确选择要提交的文件。

```bash
bash ~/Dotfiles/agents/push.sh "Update Codex instructions" --only agents/codex/AGENTS.md
```

若从运行目录回收指引、规则或单个技能文件，使用 `--collect`。已有草稿和受其他安装器管理的软链不会被覆盖。修改模板或客户端设置时直接维护脱敏源文件，禁止从运行目录批量复制配置。

```bash
bash ~/Dotfiles/agents/push.sh --collect agents/codex/AGENTS.md
bash ~/Dotfiles/agents/push.sh --collect agents/skills/example/SKILL.md
```

无文件参数时只处理已手工暂存的 agent 文件。没有暂存项时不会提交。推送前仍需人工核对脱敏，脚本只检查常见凭据格式。推送失败会保留新提交，核对远端和本地历史后再重试。

## 离线测试

在仓库根目录运行 `python3 -B -m unittest discover -s agents/tests -v`。测试使用临时家目录和本地 Git 远端，不连接真实账号。
