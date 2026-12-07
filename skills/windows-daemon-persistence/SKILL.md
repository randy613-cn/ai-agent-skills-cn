---
name: windows-daemon-persistence
description: Windows 上让常驻后台进程（守护/daemon）真正长期存活的诊断与修复方法。核心是 Task Scheduler 的作业对象（Job Object）会把「启动器 spawn 的子进程」连带杀死——必须让守护本体直接作为任务动作运行。当出现「守护进程/后台服务启动后几秒就没了」「拉起了但活不长」「进程刚启动就消失」「daemon keeps dying」「schtasks 拉起后不存活」这类现象时使用。含可复现对照实验、判活口径与 schtasks / Git Bash 踩坑清单。
version: 1.0.0
license: MIT
keywords:
  - windows
  - daemon
  - schtasks
  - task-scheduler
  - job-object
  - process-persistence
---

# Windows 常驻守护进程的存活诊断与修复

## 核心结论（先看这个）

**Task Scheduler 会把任务动作放进作业对象（Job Object）。**

如果任务动作是「一个启动器脚本 spawn 出守护子进程后自己退出」，那么启动器退出的瞬间作业对象引用归零 → 作业被销毁 → **同一作业内的守护子进程被连带强杀**。

**症状**：守护启动成功、写状态文件、然后 **3–4 秒内消失**；反复拉起反复死。

**正确解法**：让守护本体**直接作为任务动作运行**，不经任何会退出的中转层。

```text
❌ cmd → launcher.py → spawn(detached) → launcher 退出 → 守护被作业连带杀死
✅ cmd → daemon.py（直接常驻，任务不结束）
```

## 关键判据：被外部强杀 vs 自身崩溃

进程自己的 `finally` 里若写了退出日志（如 `log("daemon_exit")`），则：

| 日志形态 | 结论 |
|---|---|
| `start` … `exit` 成对 | 正常退出（可能是自己判断条件不满足） |
| 连续多条 `start`，**0 条** `exit` | **被外部强杀** —— 就是本文的场景 |

**有 start 无 exit = 被外部强杀**，不要顺着代码 bug 查。

## 可复现对照实验（做一次就能定位）

写一个临时心跳脚本（每秒写一行到文件），再用若干临时计划任务做对照：

| 变体 | 任务动作 | 期望结果 |
|---|---|---|
| A | cmd → launcher → spawn 子进程 → launcher 退出 | 子进程 ~3–4s 后死 |
| B | 同 A + `CREATE_BREAKAWAY_FROM_JOB` | **仍然死**（该标志无效，别浪费时间） |
| C | cmd → **直接跑常驻进程** | **存活** ← 正确方案 |
| D | cmd → launcher spawn 子进程，launcher **保持存活 60s** | **存活**（父在则子在） |
| E | cmd → `pythonw.exe` 直接跑常驻进程 | **存活** |
| F | cmd → `cmd.exe` 无限循环 | **存活** |

**变体 D 是决定性对照**：如果父进程活着时子进程正常、只在父退出后死 → 确认是「作业对象连带清理」（而非沙箱清理、镜像名问题、`DETACHED_PROCESS` 标志问题）。

> 注意：**不要**用「进程启动后是否消失」下结论，要看**多次独立调用之间**是否存活。同一次调用内的观测会受该次调用自身生命周期影响。

`examples/daemon_probe.py` 提供了这套对照实验的可运行骨架。

## 修复步骤

### 1. 改计划任务动作（只改动作，保留触发器与设置）

```python
import subprocess
r = subprocess.run([
    'schtasks', '/change', '/tn', '<任务名>',
    '/tr', '"C:\\path\\pythonw.exe" "C:\\path\\daemon.py"'
], capture_output=True)
print(r.returncode, r.stdout.decode('gbk', errors='replace').strip())
```

**踩坑（均实测）**：

1. **不要**手写 XML 用 `schtasks /create /xml` 覆盖现有任务 → 报「任务 XML 包含来自意外命名空间的元素或属性」，而且还会**要求输入密码**。`/change` 只改动作，触发器 / 执行时限 / 多实例策略 / 失败重启全部保留。
2. `/change` 成功输出里带「请输入 <用户名> 的密码: 警告:…」——**属正常噪声**，RC=0 即成功，不要当成失败去交互式补密码（自动化环境会卡住）。
3. Git Bash 里**绝不能**直接跑 `cmd //c "schtasks /run /tn ..."`：Git Bash 会把 `/run`、`/tn` 当路径转换掉，报 `'un' 不是内部或外部命令`。必须走 Python `subprocess.run` 的**数组参数**形式。
4. 中文输出用 `.decode('gbk', errors='replace')`。

### 2. 保留这些设置（长驻必需）

| 设置 | 值 | 作用 |
|---|---|---|
| `ExecutionTimeLimit` | `PT0S` | 无限执行（默认 72h 会把长驻进程掐掉） |
| `MultipleInstancesPolicy` | `IgnoreNew` | 防重复实例 |
| `RestartOnFailure` | Count=5 / Interval=PT1M | 崩溃后自动重启 |
| 触发器 | 登录时 | 开机自启 |

### 3. 同步修好所有其他自启入口

多个自启入口（如「启动文件夹 .cmd」+「计划任务」）若指向不同路径，会**争抢同一个单实例互斥体** → 启动竞态 → 谁都可能赢错。**所有入口必须统一指向同一个已验证机制。**

```bat
@echo off
schtasks /run /tn <任务名>
exit /b 0
```

注意：启动文件夹的 `.cmd` 含中文注释要存 **GBK（ANSI）**，否则路径/注释乱码。

### 4. `pythonw.exe` 的坑

无控制台环境下 `sys.stdout` 为 `None`：

- `print()` **不报错**（CPython 下静默失败），脚本逻辑不受影响 —— 可安全用于计划任务。
- 但脚本里若有 `sys.stdout.write()`、`sys.stdout.flush()` 之类**直接调用**，会抛 `AttributeError`。
- 写日志一律用 `open(path, 'a')`，不要依赖 stdout。

## 判活口径（避免假阳性）

```text
1) 检查进程存活（PID / tasklist）
2) 再看状态文件或心跳文件的 updated 时间戳是否在 ~10 秒内刷新
3) 跨 2 次以上独立调用再验一次
```

**只看「刚启动时进程存在」会误判**——它可能 3 秒后就死。

## 清理纪律

诊断用的临时任务/进程**必须清干净**，否则会留下常驻垃圾进程干扰后续判断：

- 临时计划任务：`schtasks /end /tn X` + `schtasks /delete /tn X /f`
- 临时进程：`taskkill /PID <pid> /F /T`
- **坑**：清理脚本若匹配自己的命令行（如临时目录名出现在脚本路径里）会**把自己杀掉**。清理前先算出「自己 + 所有祖先」的 pid 集合并排除。
- **坑**：把诊断结果 grep 出来时，会匹配到**你自己这条命令**的命令行——看起来像残留，实则不是。判定残留要按 PID 逐个核对身份。

## 汇报要点

1. 一句话结论 + 新 PID + 存活验证方式（跨几次调用）
2. 根因（要给出对照实验结论，不能只说「可能是沙箱」）
3. 改了哪些配置（任务动作 / 自启入口）
4. 日志异常扫描结果（区分历史异常与新增异常）
5. 明确说明未执行任何删除/破坏性操作
