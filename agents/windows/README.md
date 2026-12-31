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

## Windows 就绪检查和任务恢复

- 在 PowerShell 用 `Get-AgentHealth` 查看 T3 当前进程、回环 HTTP 应答、上次任务、下次时间、限额开关、MCP 启动路径和近一天未就绪告警。也可直接执行 `python -I -B -X utf8 "$HOME/Dotfiles/agents/windows/continuity.py"`。`missed` 表示上次漏跑，`overdue` 表示排定时间已过五分钟仍未更新。云端工具是否可用以当前会话工具清单为准。
- 本机使用当前用户的交互式任务 `Dotfiles T3 Readiness` 和 `Dotfiles T3 Schedule Check`。登录以及本地时间周五 17:40、17:55 检查，离线时按需启动安装版的 CLI。周五 18:15、18:45、19:30 只读复核。返回码 2 表示服务未就绪，3 表示失败、过期或排期不符，4 表示仍未确认终态。状态在 `%LOCALAPPDATA%/Dotfiles/Continuity/readiness.jsonl`。用户注销、电脑关闭或休眠时不保证运行，不会唤醒机器或补发清理请求。关闭当前 T3 后，下一次就绪检查仍会按需启动。改变排期或安装原生服务前先停用这两个本机任务。仅同步文件不会注册任务。
- `mcp-windows.py install` 使用本机 Node 和 npm，在本机用户目录安装固定版本的两个程序，不执行包安装脚本。`clients.py` 只预览需修复的客户端命令。`mcp-check.py --live` 核对这三个启动入口，并以临时用户目录和测试凭据进行本地协议发现，不调用业务工具。TestSprite 在本机按用户解密后仅传给固定入口。历史主分支里的旧值需完成跨设备轮换。更新依赖时另建目录，跑完握手再切换命令。
- `guidance.md` 由 Windows 同步逻辑拼接在本机 Codex 指令末尾。`skills/windows-continuity` 提供分批、配额等待、公开页面备用读取和中断核对流程。项目的输入、产物和恢复记录不应进入本仓库。

### Windows 本机凭据与检查

- 在交互式终端运行 `python -I -B -X utf8 "$HOME/Dotfiles/agents/windows/testsprite-launch.py" --enroll`，按两次隐藏提示输入新建的 Windows 独立密钥。不要把它写到命令行或仓库中。优先读当前用户 DPAPI 副本，未配置时才读取本地环境文件的 TESTSPRITE_WINDOWS_API_KEY。已打开的客户端需要重新连接。不要在其他设备确认之前撤销旧值。
- 运行 `Get-AgentHealth -Mcp -Progress` 查看本机运行和登记摘要。UIStacks 的凭据助手由客户端通过管道调用，不要将其标准输出写入日志或文件。
- `friday.json` 保存在当前用户的 Continuity 目录，仅存选定本机任务的标识摘要。时间或任务变化时重新核对两个 Windows 计划任务。检查只读，不会补发原清理请求。PowerShell 按时间顺序提示未读异常，新成功记录不清除旧异常。报告“仍在运行”后先看最新运行结果。
- Windows 首次安装请确认本机的 Python、受信 Node 和固定依赖目录。配置模版只保留用户目录与解释器占位符。原有配置的专用助手变更不自动覆盖未托管客户端。
