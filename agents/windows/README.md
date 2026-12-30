# Windows 上的 Agent 同步

Windows 使用 `codex/windows-agent-sync` 分支，接收 `origin/main` 的更新。Windows 的推送只写入独立分支。Mac 继续跟踪 main。请保留分支隔离，避免把 Windows 专用提交整体合入 main。

## 日常使用

PowerShell 启动时通过 Git for Windows 的 Bash 执行 `agents/sync.sh`。用 `Receive-Job -Name dotsync -Keep` 查看当前终端的结果。最近一次状态保存在 `%USERPROFILE%\AppData\Local\Dotfiles\startup.log`。

- `bash agents/sync.sh` 抓取两个分支。工作区不干净、有冲突或网络不可用时停止并报告。没有自动推送。
- `bash agents/apply.sh` 补齐受管技能，保留目录链接、非受管文件和本机差异。缺少 SKILL.md 的路径文件不作技能分发。Windows 专用技能只进入共用入口。
- `dotsync-push` 将既有 Codex 默认项和 MCP 开关回收到 Windows 模板，再提交 Windows 范围内的已核对修改。共用技能、Pi、Claude、Gemini 和 Mac 配置的改动会阻止推送。Windows 的新技能在 agents/windows/skills 维护。
- 模板仅首次创建 Codex 配置时使用本机密钥占位符。已有配置保留通知程序、Node 运行时、桌面、插件、项目授权、凭据和其他机器状态。OMP 使用单独的 config-windows.yml。

## 技能入口

`python -I -B agents/windows/skills.py` 只列出断链、旧路径文件、同名入口和重复 pstack 的数量。隔离需要传入与当前检查完全一致的分类数。该操作只移动 Windows 入口，保留目标库。发现同名路径被重建时，恢复会拒绝覆盖。

隔离清单和原始入口位于 `%USERPROFILE%\AppData\Local\Dotfiles\SkillArchives\时间戳`。恢复时执行 `python -I -B agents/windows/skills.py restore 时间戳`。日常同步不自动隔离技能。Magpie 或其他安装管理器更新后可重新检查。
