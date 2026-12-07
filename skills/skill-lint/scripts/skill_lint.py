#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skill-lint —— Agent Skill 目录体检工具。

检查项：
    L1 frontmatter 是否存在且合法（--- 包裹，含 name / description）
    L2 name 是否与目录名一致（不一致会导致加载时找不到）
    L3 description 长度是否在可用区间（过短触发不到，过长浪费上下文）
    L4 正文字符数是否超阈值（中文一字算一个字符，不按字节）
    L5 是否有且只有一个一级标题
    L6 文中引用的相对路径（references/… scripts/…）是否存在
    L7 跨技能重名检测

用法：
    python skill_lint.py <技能目录或包含多个技能的父目录>
    python skill_lint.py --root ~/.workbuddy/skills --json
    python skill_lint.py <dir> --max-chars 9000 --fail-on warn

退出码：
    0 = 全部通过（或仅提示级问题）
    1 = 存在 ERROR 级问题
    2 = 参数或路径错误
"""
import argparse
import json
import os
import re
import sys

TARGET, WARN, FAIL = 4500, 6000, 9000
DESC_MIN, DESC_MAX = 30, 600
SEV_ORDER = {'ERROR': 3, 'WARN': 2, 'INFO': 1}

PATH_REF = re.compile(r'(?:^|[\s`\'"(（])((?:references|scripts|assets|templates|examples)/[\w\-./\u4e00-\u9fa5]+)')
FENCE = re.compile(r'```.*?```', re.S)


def strip_fences(text):
    """去掉代码块：代码里的 # 注释不是标题，代码里的示例路径不是真实引用"""
    return FENCE.sub('\n', text)


def read_text(path):
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            with open(path, 'r', encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def parse_frontmatter(text):
    """返回 (dict | None, 余下正文)"""
    if not text.startswith('---'):
        return None, text
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n', text, re.S)
    if not m:
        return None, text
    body = text[m.end():]
    meta, key = {}, None
    for raw in m.group(1).splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if re.match(r'^\s+-\s+', line) and key:
            meta.setdefault(key, [])
            if isinstance(meta[key], list):
                meta[key].append(line.strip()[1:].strip())
            continue
        if ':' in line:
            k, v = line.split(':', 1)
            key = k.strip()
            v = v.strip().strip('"').strip("'")
            meta[key] = v if v else []
    return meta, body


def lint_one(skill_dir, max_chars):
    issues = []
    name_dir = os.path.basename(os.path.normpath(skill_dir))
    skill_md = os.path.join(skill_dir, 'SKILL.md')

    if not os.path.exists(skill_md):
        return name_dir, 0, [dict(level='ERROR', code='L1', msg='缺少 SKILL.md')], None

    text = read_text(skill_md)
    meta, body = parse_frontmatter(text)

    if meta is None:
        issues.append(dict(level='ERROR', code='L1', msg='frontmatter 缺失或未用 --- 包裹'))
        meta = {}

    name = meta.get('name') if isinstance(meta.get('name'), str) else ''
    desc = meta.get('description') if isinstance(meta.get('description'), str) else ''

    if not name:
        issues.append(dict(level='ERROR', code='L1', msg='frontmatter 缺少 name'))
    elif name != name_dir:
        issues.append(dict(level='ERROR', code='L2',
                           msg='name(%s) 与目录名(%s) 不一致' % (name, name_dir)))

    if not desc:
        issues.append(dict(level='ERROR', code='L1', msg='frontmatter 缺少 description'))
    elif len(desc) < DESC_MIN:
        issues.append(dict(level='WARN', code='L3',
                           msg='description 仅 %d 字符，可能触发不到（建议 ≥%d）' % (len(desc), DESC_MIN)))
    elif len(desc) > DESC_MAX:
        issues.append(dict(level='WARN', code='L3',
                           msg='description 达 %d 字符，建议压缩到 %d 内' % (len(desc), DESC_MAX)))

    chars = len(body)
    if chars > max_chars:
        issues.append(dict(level='ERROR', code='L4',
                           msg='正文 %d 字符，超过硬上限 %d，应拆分' % (chars, max_chars)))
    elif chars > WARN:
        issues.append(dict(level='WARN', code='L4',
                           msg='正文 %d 字符，超过 %d，建议拆分或外移' % (chars, WARN)))
    elif chars > TARGET:
        issues.append(dict(level='INFO', code='L4',
                           msg='正文 %d 字符，略超目标 %d' % (chars, TARGET)))

    scan = strip_fences(body)
    h1 = re.findall(r'^#\s+\S', scan, re.M)
    if len(h1) == 0:
        issues.append(dict(level='WARN', code='L5', msg='没有一级标题'))
    elif len(h1) > 1:
        issues.append(dict(level='ERROR', code='L5', msg='存在 %d 个一级标题，应仅 1 个' % len(h1)))

    for ref in sorted(set(PATH_REF.findall(scan))):
        ref_clean = ref.rstrip('.,;:)）`\'"')
        if not os.path.exists(os.path.join(skill_dir, ref_clean)):
            issues.append(dict(level='WARN', code='L6', msg='引用的路径不存在：%s' % ref_clean))

    return name_dir, chars, issues, name


def discover(path):
    """给定路径，返回技能目录列表"""
    if os.path.exists(os.path.join(path, 'SKILL.md')):
        return [path]
    out = []
    for entry in sorted(os.listdir(path)):
        sub = os.path.join(path, entry)
        if os.path.isdir(sub) and os.path.exists(os.path.join(sub, 'SKILL.md')):
            out.append(sub)
    return out


def main():
    ap = argparse.ArgumentParser(description='Agent Skill 目录体检')
    ap.add_argument('path', nargs='?', default='.', help='技能目录，或包含多个技能的父目录')
    ap.add_argument('--root', default=None, help='批量模式下的技能根目录（等同于 path）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    ap.add_argument('--max-chars', type=int, default=FAIL, help='正文字符数硬上限，默认 %d' % FAIL)
    ap.add_argument('--fail-on', choices=['error', 'warn', 'info', 'none'], default='error',
                    help='达到该级别即返回非零退出码，默认 error')
    args = ap.parse_args()

    target = args.root or args.path
    if not os.path.isdir(target):
        print('路径不存在或不是目录：%s' % target, file=sys.stderr)
        return 2

    dirs = discover(target)
    if not dirs:
        print('未找到任何含 SKILL.md 的目录：%s' % target, file=sys.stderr)
        return 2

    results, name_map = [], {}
    for d in dirs:
        name_dir, chars, issues, name = lint_one(d, args.max_chars)
        results.append(dict(skill=name_dir, path=d, chars=chars, issues=issues))
        if name:
            name_map.setdefault(name, []).append(name_dir)

    for name, owners in name_map.items():
        if len(owners) > 1:
            for r in results:
                if r['skill'] in owners:
                    r['issues'].append(dict(level='ERROR', code='L7',
                                            msg='name 重复：%s 出现在 %s' % (name, ', '.join(owners))))

    worst = 0
    for r in results:
        for i in r['issues']:
            worst = max(worst, SEV_ORDER.get(i['level'], 0))

    if args.json:
        print(json.dumps(dict(skills=results, worst=worst,
                              counts=dict(
                                  error=sum(1 for r in results for i in r['issues'] if i['level'] == 'ERROR'),
                                  warn=sum(1 for r in results for i in r['issues'] if i['level'] == 'WARN'),
                                  info=sum(1 for r in results for i in r['issues'] if i['level'] == 'INFO'),
                              )), ensure_ascii=False, indent=2))
    else:
        print('%-34s %8s  %s' % ('技能', '正文字符', '状态'))
        print('-' * 62)
        for r in results:
            lv = max([SEV_ORDER.get(i['level'], 0) for i in r['issues']] or [0])
            tag = {3: 'ERROR', 2: 'WARN', 1: 'INFO', 0: 'OK'}[lv]
            print('%-34s %8d  %s' % (r['skill'], r['chars'], tag))
            for i in r['issues']:
                print('    - [%s %s] %s' % (i['level'], i['code'], i['msg']))
        print('-' * 62)
        print('共 %d 个技能，ERROR %d / WARN %d / INFO %d' % (
            len(results),
            sum(1 for r in results for i in r['issues'] if i['level'] == 'ERROR'),
            sum(1 for r in results for i in r['issues'] if i['level'] == 'WARN'),
            sum(1 for r in results for i in r['issues'] if i['level'] == 'INFO'),
        ))

    gate = {'error': 3, 'warn': 2, 'info': 1, 'none': 99}[args.fail_on]
    return 1 if worst >= gate else 0


if __name__ == '__main__':
    sys.exit(main())
