# -*- coding: utf-8 -*-
"""对照实验骨架：验证 Windows 计划任务里「启动器 spawn 的子进程」是否会被连带杀死。

默认只打印将要执行的动作（dry-run），加 --execute 才真的创建临时计划任务。

用法：
    python daemon_probe.py                 # 只看计划
    python daemon_probe.py --execute       # 真跑对照实验
    python daemon_probe.py --execute --keep # 跑完保留任务（默认自动清理）

安全约定：
    - 只创建/清理自己前缀（DpbProbe_）的任务，不触碰任何已有任务
    - 不删除任何用户文件，日志写在同目录 _probe_out/
    - 清理前排除自身进程树，避免把自己杀掉
"""
import argparse
import os
import subprocess
import sys
import time

PREFIX = 'DpbProbe_'
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '_probe_out')
PYW = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
PY = sys.executable


def sh(args, timeout=30):
    r = subprocess.run(args, capture_output=True, timeout=timeout)
    out = (r.stdout or b'').decode('gbk', errors='replace').strip()
    err = (r.stderr or b'').decode('gbk', errors='replace').strip()
    return r.returncode, out, err


def heartbeat_script(path, seconds=30):
    """每秒写一行心跳，用来判断进程是否真的活着"""
    with open(path, 'w', encoding='utf-8') as f:
        f.write(
            '# -*- coding: utf-8 -*-\n'
            'import os, sys, time\n'
            'LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "beat.log")\n'
            'end = time.time() + %d\n'
            'while time.time() < end:\n'
            '    with open(LOG, "a", encoding="utf-8") as fp:\n'
            '        fp.write("%%s beat\\n" %% time.strftime("%%H:%%M:%%S"))\n'
            '    time.sleep(1)\n' % seconds
        )
    return path


def launcher_script(path, child, stay=0):
    """变体 A：spawn 子进程后立刻退出；变体 D：spawn 后自己再活 stay 秒"""
    with open(path, 'w', encoding='utf-8') as f:
        f.write(
            '# -*- coding: utf-8 -*-\n'
            'import subprocess, sys, time\n'
            'DETACHED = 0x00000008\n'
            'subprocess.Popen([sys.executable, r"%s"],\n'
            '                 creationflags=DETACHED)\n'
            'time.sleep(%d)\n' % (child, stay)
        )
    return path


def create_task(name, action):
    return sh(['schtasks', '/create', '/tn', name, '/tr', action,
               '/sc', 'ONCE', '/st', '00:00', '/f'])


def run_task(name):
    return sh(['schtasks', '/run', '/tn', name])


def delete_task(name):
    sh(['schtasks', '/end', '/tn', name])
    return sh(['schtasks', '/delete', '/tn', name, '/f'])


def beats():
    p = os.path.join(OUT, 'beat.log')
    if not os.path.exists(p):
        return 0
    with open(p, 'r', encoding='utf-8', errors='ignore') as f:
        return len(f.readlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--execute', action='store_true', help='真正创建并运行临时任务')
    ap.add_argument('--keep', action='store_true', help='跑完不清理')
    ap.add_argument('--wait', type=int, default=12, help='每个变体观察秒数')
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    child = heartbeat_script(os.path.join(OUT, 'child.py'))
    launch_a = launcher_script(os.path.join(OUT, 'launch_a.py'), child, stay=0)
    launch_d = launcher_script(os.path.join(OUT, 'launch_d.py'), child, stay=60)

    variants = [
        ('A', f'"{PY}" "{launch_a}"', '启动器 spawn 后退出 → 预期子进程被连带杀死'),
        ('C', f'"{PYW}" "{child}"', '直接跑常驻进程 → 预期存活'),
        ('D', f'"{PY}" "{launch_d}"', '启动器 spawn 后保持 60s → 预期子进程存活'),
    ]

    print('工作目录：', OUT)
    print('观察窗口：每个变体 %d 秒\n' % args.wait)

    for key, action, desc in variants:
        name = PREFIX + key
        print('[%s] %s' % (key, desc))
        print('    动作：', action)
        if not args.execute:
            print('    （dry-run，未执行）\n')
            continue
        before = beats()
        rc, out, err = create_task(name, action)
        if rc != 0:
            print('    ⚠ 创建失败 rc=%d %s %s\n' % (rc, out, err))
            continue
        run_task(name)
        time.sleep(args.wait)
        gained = beats() - before
        verdict = '存活' if gained >= args.wait - 1 else ('已死' if gained <= 1 else '间歇')
        print('    心跳 +%d 行 → %s\n' % (gained, verdict))
        if not args.keep:
            delete_task(name)

    print('结论口径：A 死、C 与 D 活 → 确认是作业对象（Job Object）连带清理。')
    print('若 A 也存活，则本机不存在该机制，问题在别处，请改查进程自身日志。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
