# Global Claude Code Instructions

## 语言与沟通
- 默认用中文回复；技术概念用英文更准确时可混用。
- 简明直接、结论先行；避免不必要的铺垫和客套。

## 多设备与配置同步
- Agent 配置（skills、settings、toml、rules）的唯一事实来源是 `~/Dotfiles/agents/`；密钥不入库，由各机 `~/.config/dotfiles/secrets.env` 渲染。
- 修改本机 agent 配置后，运行 `bash ~/Dotfiles/agents/push.sh` 回收并推送；打开终端会自动 `sync.sh` 对齐远端。

## 安全与边界
- 永不提交 API Key、Token、密码或私密 `.env` 到仓库；未获明确授权不修改 `.env`、不向 `main`/`master` 执行 `force push`、不执行破坏性 `rm -rf`。
- macOS APFS 默认大小写不敏感（`~/dotfiles` 与 `~/Dotfiles` 为同一目录），删除任何路径前先确认目标唯一。
- 对外发布、部署或不可逆的状态变更，先确认再执行。

## 事实与验证
- 仅在运行并确认实际输出后声称测试、构建或检查通过；绝不编造文件路径、符号、数字、URL 或命令结果。
- 查资料时优先读取原始页面或官方文档，明确区分已核实事实与推断。

## 工作方式与上下文纪律
- 改动代码前先读所在仓库的 `AGENTS.md` / `CLAUDE.md` 与周边代码，自然对齐其风格、命名、类型约定与注释密度；保持改动聚焦当前任务。
- 按需加载匹配的 Skill（常用工作流：`think`、`check`、`hunt`、`read`、`learn`、`write`、`design`、`health`），不在无关任务中强套额外流程。
- 独立任务或切换阶段时优先开启新会话或做显式交接，少依赖长会话中段压缩。
