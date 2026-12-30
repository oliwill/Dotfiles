# windows-cleanup

在能访问本机的 Windows 助手中调用。默认只读，无联网、自动提权或定时清理。修改操作需要当次清单和明确选择；永久删除不进回收站。

- `/windows-cleanup C 盘昨天下午少了 5 GiB，只查原因。`
- `/windows-cleanup 盘点多版本软件，按 P0–P3 给候选清单，不删除。`
- `/windows-cleanup 执行 P1，保留安装包和回退版本。`
- `/windows-cleanup 只查 P2，看看 AI 工具哪些是项目依赖。`
- `/windows-cleanup 检查 D 盘 P3，保护笔记、聊天记录和草稿，不提权。`

P0：明显残留；P1：旧客户端及缓存；P2：Agent、开发环境与启动器；P3：跨盘安装及补丁。分级不代表可以直接删除。即使只说“继续”，也要重新确认范围。

入口：`SKILL.md`。本机 PowerShell 负责引用调查；可选 Windows Python 3.10+ 标准库脚本 `scripts/snapshot.py` 只读核对文件，不提供一键清理。详见 `references/evidence.md` 和 `references/verification.md`。
