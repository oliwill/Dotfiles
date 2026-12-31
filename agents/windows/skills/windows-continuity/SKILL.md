---
name: windows-continuity
description: Windows 本机长任务分批与恢复。当 Python 或 Node 长计算中断、Node 续接过期、需要跨批次运行、MCP 暂未就绪、Web Reader 500、网络中断或 T3 配额暂停时使用。也用于检查 T3 漏跑。
---

# Windows 任务恢复

## 确认当前状态

在 PowerShell 运行 `Get-AgentHealth`，无启动配置的终端可用 `python -I -B -X utf8 "$HOME/Dotfiles/agents/windows/continuity.py"`。结果只含本机状态，不代表外部服务已登录。查看 `T3.state`、`schedule`、`missed`、`overdue`、`quotaResume` 以及过去一天的启动告警。夜间停机或注销后，核实实际运行记录。不要自行补做漏跑的清理。

在新 PowerShell 中运行 `Get-AgentHealth -Mcp -Progress`。它按名称汇总近期的 UIStacks、KovaView、Web Reader、Node 调用，单独列出 CLI 登录缺口和当前目录的批处理。注册信息不保证本轮已挂载。远端入口慢时，按需要用当前会话的工具清单复查一次。不要为了检查而调用涉及用户数据或有写入副作用的工具。

周五清理的验收同时看 `current`、`outcome`、`threadEvidence` 和 `issue`。检查时刻为 18:15、18:45、19:30。历史失败可能已经恢复。先核实当前状态，再核对产物。线程证据只关联同一线程在任务登记启动后三小时内的首条运行，不能证明送达，不能替代任务回执。

## 网页与工具

- 需要的 MCP 在清单中缺失，先检查当前会话是否已提供对应工具，按需刷新一次。CLI 注册、运行时已加载、账户可用分别核实。不要为了临时等待打开全部服务或更改全局审批。
- 公开网页经 web-reader 返回 500、1234 或不可用时，在用户允许联网的范围内用 web.run 打开相同原始 URL。原站有动态内容时可用已获授权的浏览器，遵守访问限制。核实页面正文和日期再引用，搜索摘要不能替代原文。没有权限的页面直接说明缺口。
- 私有数据只使用原连接器或已授权的原站。401、403、明确的访问拒绝或验证码应先处理授权。429 和额度已满按服务重置时间安排，T3 已有续跑时先查原运行，避免重复请求。
- 连接中断先记录最后确认的结果。需要重试写操作时从目标系统读回状态，区分成功、失败、未知。未知不能当作未发生。

## 可恢复的 Python 和 Node 计算

对耗时、可拆分且在本地执行的计算，用项目目录中已审阅的 Python 或 Node 脚本分批。单批默认 45 秒，最大 120 秒。脚本收到从 0 开始的批号和总批数，完成本批输出的原子写入与校验后才以 0 退出。示例使用已审阅的工作区脚本和稳定的任务名。将示例路径与批数替换为实际值。

```powershell
$batch = "$HOME/.agents/skills/windows-continuity/scripts/batches.py"
python -I -B -X utf8 $batch report work/compute.cjs 12 --input-file work/input.json
python -I -B -X utf8 $batch report --show
```

进度保存在当前工作区 `work/.agent-progress/`，只包括摘要、批次、状态和时间，不记录输入正文或凭据。不要把凭据用作输入。变动输入请传 `--input-file`。源脚本、输入摘要或总批数变化时，应检查产物并换新任务名。不要将进度文件提交到仓库。

- 退出码 75 表示网络暂停，76 表示配额耗尽，77 表示认证问题。已知重置时间可在运行时加 `--reset-at` 和带时区的 ISO 时间。到期前不会重试。
- 超时或中断后检查输出。确认本批已完成且输出正确时，同一命令附加 `--resolve done`。仅当确认本批未完成且重做安全时附加 `--resolve retry`。已完成的批次自动跳过。不要仅依据终端返回码重放外部写入。
- 不支持分批的长任务保存简短交接，写清原请求、完成位置、待核验结果和下一步。不得保存密钥或完整私有请求。

## 小批量交接与验证

对长计算优先使用 `--limit` 和 `--output-pattern`。批号从 0 开始，输出模板只放一个 `{index}`，路径相对于工作区。脚本先在自己的临时文件中完整写入和验证，再原子改名。每批的输入、脚本与已确认结果全部通过摘要核验后才继续。

```powershell
$batch = "$HOME/.agents/skills/windows-continuity/scripts/batches.py"
python -I -B -X utf8 $batch analysis work/compute.py 12 --input-file work/input.json --limit 2 --output-pattern 'work/parts/{index}.json'
Get-AgentHealth -Progress
```

同一命令可以重复执行。退出码 5 表示达到本次批数上限，进度已保存。0 为全部完成，2 为输入、产物或配置需要核对，3 为待确认，4 为重置时间未到。已有文件、缺失产物、空文件、摘要变化、超时均不可静默重写。只有身份与内容均已核实时才用 `--resolve done`。批处理限本地可信计算，不自动处理外部写入和付款操作。
