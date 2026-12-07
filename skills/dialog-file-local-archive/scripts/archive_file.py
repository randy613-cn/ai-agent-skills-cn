# -*- coding: utf-8 -*-
"""对话/下载文件本地归档器（复制式、可查重、带日志、绝不删源文件）。

设计原则：
    1. 只复制，不移动、不删除源文件
    2. 按内容 sha256 查重，重复只登记不重复占空间
    3. 命名 YYYYMMDD-来源-原文件名.ext，同名不覆盖，自动追加 -1/-2
    4. 每次归档追加写入 <root>/archive-log.csv
    5. 目标路径必须落在配置的 root 之内（防误写到系统目录）
    6. 全程本地，不发起任何网络请求

用法：
    python archive_file.py <源文件或目录> [更多源...]
        [--bucket work] [--source 微信] [--subdir 子目录] [--note 备注]
        [--config archive.config.json] [--dry-run]

配置（archive.config.json）：
    {
      "root": "D:/Archive",
      "default_bucket": "inbox",
      "buckets": {
        "work":     {"dir": "工作",   "wechat_dir": "微信传输"},
        "personal": {"dir": "个人",   "wechat_dir": "微信传输"},
        "inbox":    {"dir": "未分类"}
      }
    }
    未给 --config 时按脚本同目录查找；仍找不到则用当前目录下的 ./archive。
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime

VALID_SOURCES = ('对话框', '微信', '企微', '邮件', '工具生成', '其他')
LOG_FIELDS = ('归档时间', '源路径', '目标路径', '分类', '来源', 'sha256', '字节数', '备注')


def load_config(path=None):
    if path is None:
        guess = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'archive.config.json')
        path = guess if os.path.exists(guess) else None
    if path and os.path.exists(path):
        with open(path, 'r', encoding='utf-8-sig') as f:
            cfg = json.load(f)
    else:
        cfg = {}
    cfg.setdefault('root', os.path.join(os.getcwd(), 'archive'))
    cfg.setdefault('default_bucket', 'inbox')
    cfg.setdefault('buckets', {'inbox': {'dir': '未分类'}})
    cfg['root'] = os.path.abspath(cfg['root'])
    return cfg


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def log_path(cfg):
    return os.path.join(cfg['root'], 'archive-log.csv')


def load_known(cfg):
    p = log_path(cfg)
    if not os.path.exists(p):
        return set()
    known = set()
    with open(p, 'r', encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            if row.get('sha256'):
                known.add(row['sha256'])
    return known


def append_log(cfg, rows):
    os.makedirs(cfg['root'], exist_ok=True)
    p = log_path(cfg)
    new_file = not os.path.exists(p)
    with open(p, 'a', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(LOG_FIELDS))
        if new_file:
            w.writeheader()
        w.writerows({k: r.get(k, '') for k in LOG_FIELDS} for r in rows)


def inside(root, path):
    root = os.path.normcase(os.path.abspath(root))
    path = os.path.normcase(os.path.abspath(path))
    return path == root or path.startswith(root + os.sep)


def unique_dest(dest_dir, filename):
    stem, ext = os.path.splitext(filename)
    cand = os.path.join(dest_dir, filename)
    n = 1
    while os.path.exists(cand):
        cand = os.path.join(dest_dir, '%s-%d%s' % (stem, n, ext))
        n += 1
    return cand


def resolve_dest(cfg, bucket, source, subdir):
    conf = cfg['buckets'].get(bucket) or cfg['buckets'][cfg['default_bucket']]
    base = os.path.join(cfg['root'], conf.get('dir', bucket))
    if subdir:
        return os.path.join(base, subdir)
    if source in ('微信', '企微') and conf.get('wechat_dir'):
        return os.path.join(base, conf['wechat_dir'])
    return base


def archive_one(cfg, src, bucket, source, subdir, note, known, dry_run):
    src = os.path.abspath(src)
    if not os.path.isfile(src):
        return {'源路径': src, '状态': '失败', '备注': '文件不存在'}
    digest = sha256_of(src)
    size = os.path.getsize(src)
    dest_dir = resolve_dest(cfg, bucket, source, subdir)
    if not inside(cfg['root'], dest_dir):
        return {'源路径': src, '状态': '拒绝', '备注': '目标目录越出 root：%s' % dest_dir}
    if inside(src, dest_dir) and os.path.dirname(src) == dest_dir:
        return {'源路径': src, '状态': '跳过', '备注': '已在目标目录内'}
    new_name = '%s-%s-%s' % (datetime.now().strftime('%Y%m%d'), source, os.path.basename(src))
    dest = unique_dest(dest_dir, new_name)
    dup = digest in known
    if dry_run:
        return {'源路径': src, '目标路径': dest, '状态': '预演', '备注': '重复' if dup else ''}
    if dup:
        dest_display = '(内容已归档，未复制) ' + dest
        status = '已登记(重复)'
    else:
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copy2(src, dest)
        known.add(digest)
        dest_display = dest
        status = '已归档'
    return {
        '归档时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        '源路径': src,
        '目标路径': dest_display,
        '分类': bucket,
        '来源': source,
        'sha256': digest,
        '字节数': size,
        '备注': note + ('；疑似重复' if dup else ''),
        '状态': status,
    }


def main():
    ap = argparse.ArgumentParser(description='本地文件归档（复制式、查重、带日志）')
    ap.add_argument('sources', nargs='+', help='要归档的文件或目录（可多个）')
    ap.add_argument('--bucket', default=None, help='分类键，对应配置里的 buckets')
    ap.add_argument('--source', default='对话框', choices=VALID_SOURCES)
    ap.add_argument('--subdir', default=None, help='覆盖默认子目录')
    ap.add_argument('--note', default='')
    ap.add_argument('--config', default=None)
    ap.add_argument('--dry-run', action='store_true', help='只打印将要做什么')
    args = ap.parse_args()

    cfg = load_config(args.config)
    bucket = args.bucket or cfg['default_bucket']
    if bucket not in cfg['buckets']:
        print('未知分类：%s（可用：%s）' % (bucket, ', '.join(cfg['buckets'])), file=sys.stderr)
        return 2

    targets = []
    for s in args.sources:
        if os.path.isdir(s):
            for root, _d, files in os.walk(s):
                targets.extend(os.path.join(root, n) for n in files)
        else:
            targets.append(s)
    if not targets:
        print('没有可归档的文件。', file=sys.stderr)
        return 1

    known = load_known(cfg)
    rows = [archive_one(cfg, t, bucket, args.source, args.subdir, args.note, known, args.dry_run)
            for t in targets]

    done = [r for r in rows if r['状态'] in ('已归档', '已登记(重复)', '预演')]
    if done and not args.dry_run:
        append_log(cfg, rows)

    print('root = %s' % cfg['root'])
    print('处理 %d 个文件，成功 %d 个%s' % (len(rows), len(done), '（预演，未落盘）' if args.dry_run else ''))
    for r in rows:
        print('  [%s] %s -> %s %s' % (r['状态'], r['源路径'],
                                      r.get('目标路径', ''), r.get('备注', '')))
    return 0 if done else 1


if __name__ == '__main__':
    sys.exit(main())
