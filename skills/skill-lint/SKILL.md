---
name: skill-lint
description: 检查 Agent Skill 目录是否合规的静态体检工具。核对 frontmatter 合法性、name 与目录名是否一致、description 长度是否在可触发区间、正文字符数是否超阈值（中文按字符不按字节）、一级标题数量、文中引用的 references/scripts 路径是否存在、跨技能重名。当用户说「检查这个 skill」「skill 写得对不对」「技能体检」「skill lint」「为什么这个技能加载不上」时使用。
version: 1.0.0
license: MIT
keywords:
  - skill
  - lint
  - agent
  - frontmatter
  - quality
---

# Skill 体检

## 为什么要有它

技能加载不上、触发不到，原因几乎都在几个固定位置：frontmatter 写坏、`name` 和目录名不一致、`description` 太短被忽略、正文过长挤爆上下文、引用了不存在的文件。这些都不需要人工读一遍全文才能发现。

## 用法

```bash
# 单个技能
python scripts/skill_lint.py path/to/my-skill

# 批量：父目录下所有含 SKILL.md 的子目录
python scripts/skill_lint.py ~/.workbuddy/skills

# 机器可读 + CI 用
python scripts/skill_lint.py ./skills --json --fail-on warn
```

退出码：`0` 通过、`1` 达到 `--fail-on` 阈值、`2` 路径错误。

## 七条规则

| 代码 | 检查 | 级别 | 说明 |
|---|---|---|---|
| **L1** | frontmatter 存在且合法，含 `name` 与 `description` | ERROR | 缺失则整个技能不会被正确加载 |
| **L2** | `name` == 目录名 | ERROR | 不一致时按名字检索不到 |
| **L3** | `description` 长度 30–600 字符 | WARN | 太短触发不到，太长浪费每次上下文 |
| **L4** | 正文字符数 ≤ 阈值 | ERROR/WARN | 默认 4500 目标 / 6000 提示 / 9000 硬上限 |
| **L5** | 有且只有一个一级标题 | WARN/ERROR | 多个 `#` 说明结构分裂，该拆文件 |
| **L6** | 文中引用的相对路径存在 | WARN | 引用 references / scripts / examples 下的文件写错就会断链 |
| **L7** | 跨技能 `name` 不重复 | ERROR | 重名时加载行为不确定 |

**为什么按字符而不按字节**：中文一个字 3 字节，按字节判会让中文技能被误判三倍，阈值形同虚设。

## 阈值怎么来的

`4500 / 6000 / 9000` 是经验值：单文件超过 4500 字符后，模型对后半段内容的遵循度明显下降；超过 9000 基本等于「写了但不会被执行到」。真正的解法不是压缩文字，而是**把细节外移到 `references/`，正文只留判断规则**。

## 输出示例

```
技能                                     正文字符  状态
--------------------------------------------------------------
dialog-file-local-archive                  1832  OK
windows-daemon-persistence                 4980  WARN
    - [WARN L4] 正文 4980 字符，超过 6000，建议拆分或外移
```

## 边界

- **只管形式，不管内容质量**：一个形式满分的技能也可能写得很差，反过来也成立
- **不做语义重复检测**：两个技能内容重叠 L7 查不出来
- **不校验 description 的触发词效果**：这需要真实调用数据，静态检查给不了
