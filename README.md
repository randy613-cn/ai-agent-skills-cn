# ai-agent-skills-cn

**中文｜[English](#english)**

三个可以直接用的 Agent Skill（技能包），中文写、Windows 优先、**全部本地运行**。

Three ready-to-use Agent Skills. Written in Chinese, Windows-first, **100% local** — no network calls, no API keys, no dependencies beyond Python's standard library.

让 AI 干活不难，难的是让它**每次都用同一套规矩干**。这三个技能解决的是三件最容易反复踩坑的小事。

Getting an AI to do work is easy; getting it to follow the **same rules every time** is not. These three skills fix the three most common repeat-offender problems.

## 目录 / Skills

| 技能 / Skill | 解决什么 / What it fixes | 有代码 / Code |
|---|---|---|
| [`windows-daemon-persistence`](skills/windows-daemon-persistence/SKILL.md) | Windows 计划任务拉起守护进程，3 秒就死——根因是 Job Object 连带杀子进程 / Scheduled daemon dies in 3 seconds — root cause: Job Object kills child processes | 有 / Yes（对照实验 / repro experiments） |
| [`dialog-file-local-archive`](skills/dialog-file-local-archive/SKILL.md) | 对话里流转的文件散落各处、重复占空间、找不到——复制式归档 + 内容哈希查重 / Chat files scattered and duplicated — copy-based archiving with SHA-256 dedup | 有 / Yes（归档脚本 / archive CLI） |
| [`skill-lint`](skills/skill-lint/SKILL.md) | 技能写完了加载不上、触发不到——七条规则静态体检 / Skill written but won't load or trigger — 7-rule static lint | 有 / Yes（CLI, CI-ready） |

## 运行前提 / Requirements

| 依赖 / Dependency | 版本 / Version | 哪些技能需要 / Needed by | 不装会怎样 / If missing |
|---|---|---|---|
| Git | 2.40+ | 仅安装时 / Install only | 克隆不了，可下载 ZIP 代替（丢历史）/ Clone fails; download ZIP instead (loses history) |
| Python | 3.9+（仅标准库 / stdlib only） | 三个全要 / All three | CLI 跑不起来 / CLI tools won't run |
| Windows 10/11 | — | 仅 `windows-daemon-persistence` | 该技能无意义 / That skill is N/A |

> 三个技能**都不发网络请求**，不需要 API Key，不需要任何 pip 包 / **No network requests**, no API keys, no pip packages.

## 安装 / Install

技能目录取决于你用哪个 Agent 宿主，通用做法是放进该宿主的 `skills/` 目录 / Place the `skills/` directory under your Agent host's skills folder:

```bash
git clone https://github.com/randy613-cn/ai-agent-skills-cn.git
cp -r ai-agent-skills-cn/skills/* ~/.workbuddy/skills/     # 按你的宿主路径调整 / adjust to your host
```

每个技能是自包含的：`SKILL.md` 是给模型看的说明书，`scripts/` 是给人跑的脚本 —— **不装进 Agent 也能当命令行工具用** / Each skill is self-contained: `SKILL.md` is for the model, `scripts/` is for humans — **usable as standalone CLI without any Agent**.

## 快速验证 / Quick verification

```bash
# 1. 技能体检：三个都应输出 OK / Lint all skills — expect OK
python skills/skill-lint/scripts/skill_lint.py skills

# 2. 归档脚本：先干跑 / Archive CLI — dry-run first
cp skills/dialog-file-local-archive/archive.config.example.json /tmp/archive.config.json
python skills/dialog-file-local-archive/scripts/archive_file.py README.md \
    --config /tmp/archive.config.json --bucket inbox --dry-run

# 3. 守护进程对照实验：只打印计划，--execute 才真跑 / Daemon repro — prints plan; --execute to run
python skills/windows-daemon-persistence/examples/daemon_probe.py
```

## 设计取舍 / Design decisions

1. **只复制不移动**：归档工具如果会动源文件，就没人敢用第二次 / **Copy, never move**: an archiver that touches source files won't be trusted twice.
2. **按内容哈希查重，不按文件名**：同名不同内容、同内容不同名都真实存在 / **Dedup by content hash, not filename**: same name/different content and vice versa both happen.
3. **给出可复现的对照实验，不给「可能是…」的结论** / **Ship reproducible experiments, not "maybe"**: readers can falsify the daemon root cause themselves.
4. **静态检查按字符不按字节**：中文一个字 3 字节，按字节判阈值会让中文技能被误判三倍 / **Count characters, not bytes**: Chinese chars are 3 bytes; byte-based thresholds misjudge Chinese skills 3×.
5. **不做网络请求**：三个技能一个 HTTP 调用都没有 / **Zero network calls**: not a single HTTP request in any of the three.

## 边界与不做的事 / Non-goals

- 不做云端同步、不做异地备份 / No cloud sync, no offsite backup
- 不破解加密文件（加密压缩包/PDF 原样归档）/ No encrypted-file cracking (archived as-is)
- 不保证跨平台：`windows-daemon-persistence` 仅 Windows / Not cross-platform: `windows-daemon-persistence` is Windows-only
- 不提供「一键全自动」：三个技能都在需要人拍板的地方停下来 / No full automation: all three pause where human judgment is required

## 许可 / License

MIT，见 [LICENSE](LICENSE)。可以商用、可以改、可以闭源分发，保留版权声明即可 / MIT. Commercial use, modification, and closed-source redistribution are permitted with copyright notice retained.

## 反馈 / Feedback

提 Issue 请附：OS 版本、Python 版本、完整命令、实际输出与预期输出 / When filing an issue, include: OS version, Python version, full command, actual and expected output.

---

<a name="english"></a>
## English

This repository contains three Agent Skills that solve recurring, well-defined problems in AI-assisted workflows. All run locally with Python standard library only. See the bilingual tables above for details, requirements, installation, and verification.

| Skill | One-line summary |
|---|---|
| `windows-daemon-persistence` | Diagnoses and fixes daemons that die seconds after being launched via Windows Task Scheduler (Job Object child-process kill). |
| `dialog-file-local-archive` | Copy-based file archiving from chat conversations with SHA-256 content deduplication. |
| `skill-lint` | Seven-rule static linter for Agent Skill directories; JSON output and `--fail-on` for CI. |

MIT licensed. Issues welcome with OS version, Python version, and full command/output.
