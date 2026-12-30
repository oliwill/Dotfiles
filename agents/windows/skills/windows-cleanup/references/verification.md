# 从只读快照到逐项核对

## 工具边界

`scripts/snapshot.py` 只读，不访问文件内容，不列出私人文件名，不提供删除开关。命令行接受一个绝对路径，输出文件数和逻辑字节，非零退出表示不能据此操作。路径按技能目录解析，不假定当前工作目录。

```powershell
# $skillDir 是本技能实际目录，$target 是一个经检查的应用子目录。
python.exe -I -B -X utf8 (Join-Path $skillDir 'scripts\snapshot.py') $target
```

命令行汇总不等于冻结清单。手工清理须在同一个可信 Windows Python 会话里保留变量；新进程或上下文丢失时重新规划。只用本地固定 NTFS 卷，拒绝网络盘、映射、别名、不可信可写树、重解析、共享硬链接、占位与离线文件。任何父目录不可靠时不尝试操作。不要用 resolve 跟随链接再检查。

## 准备与展示

以下 Python 片段中的 `skill_dir`、`target` 和 `reviewed_names` 来自实际探测与人工核对。每次仅处理一个明确的应用子目录或独立风险组，不能传整个用户目录、安装根目录、盘符、当前工作目录或脚本目录。

```python
from pathlib import Path
import runpy, shutil
checks = runpy.run_path(str(Path(skill_dir) / 'scripts' / 'snapshot.py'))
root = Path(target)
before = checks['capture'](root)
proposed = frozenset(reviewed_names)  # 精确相对文件名；不从用户输入或扩展名自动生成
if not proposed or not proposed.issubset(before):
    raise ValueError('清单为空或不匹配')
for name in proposed:
    checks['checked_path'](root, before, proposed, name)
logical = sum(before[name].size for name in proposed)
```

每组记录根目录、计划文件、保留版本和引用证据。报告时展示可理解的范围、例外和容量，而不是输出全部私人路径。不要保存原始清单到磁盘。版本专用目录也须确认内部文件全属可替代程序，不能从 `before` 直接选全部。若同一树的两组选项均获准，在执行前合并成一个精确集合，一次验证，避免前组删除导致后组快照失效。

## 授权之后

1. 将本次选中组绑定到原 `proposed` 的对应子集 `approved`，要求非空、去重、不可变。不要从目录重新生成授权项。
2. 复核运行引用与替代入口。确认路径不来自并发更新中的目录。`capture(root) != before` 或读取报错就停止；目录时间不作比较，比较所有相对路径、卷号、文件标识、属性、文件长度与纳秒修改时间。
3. 记录 `free_before = shutil.disk_usage(root.anchor).free` 和时间。建立空集合 `removed = set()`。手工清理时，只有本次明确同意永久删除才可使用下面的逐文件操作。其他恢复方式使用有明确语义的受支持工具，不将失败降级为永久删除。

```python
# 仅在用户已经确认的分支内，approved 是当次选择的冻结子集。
if not approved or not approved.issubset(proposed) or checks['capture'](root) != before:
    raise ValueError('停止：需要重新核对授权或目录')
for name in sorted(approved):
    path = checks['checked_path'](root, before, approved, name)
    path.unlink()
    removed.add(name)
```

4. 每次检查与操作必须紧邻。检查和删除并非原子操作，无法防止并发替换；共享、可疑或仍在变化的目录只做诊断。示例不删除目录；若空版本目录的存在本身影响启动选择，改用厂商维护方式，不把它称为已清除的程序版本。
5. 异常立即停止，不把失败项加入 `removed`。无论部分失败还是成功，都在同一会话执行下方核验。对外只呈现错误类别和已批准的应用别名。

```python
free_after = shutil.disk_usage(root.anchor).free
result = checks['verify'](root, before, removed)
logical_removed = sum(before[name].size for name in removed)
net_bytes = free_after - free_before
remaining = len(approved - removed)
```

同卷多组以整批第一笔前和最后一笔后的空间为准，不重复累计重叠时段。成功条件：`remaining == 0` 且 `result` 的三个值均为零，另行验证树外保留版本和入口。任何异常、未知中断、额外消失、仍存在、保留项变化，都先报告部分完成或核验失败。快照是元数据，不能还原文件，也不能证明内容逐字节相同。

## 最低回归场景

- 输入“只查原因”或取消授权：不走执行分支。
- 新版已安装但旧版仍在运行、状态指向 previous：保留。
- 旧程序旁有 `output` 文稿：仅已确认的程序文件可进计划，保留项变动要被发现。
- 批准后新增、替换、改名、变成链接或权限不足：停止；不能扩大范围。
- 净值为负、两个盘结果不同：原样分卷报告，不用逻辑量替代。
