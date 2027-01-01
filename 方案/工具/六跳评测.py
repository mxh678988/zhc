# -*- coding: utf-8 -*-
"""ZHC 六跳全量评测驱动（智能体口径 · --高质 三级级联）。

为什么要分段
------------
长跑单进程约第 29-35 题后编译全部返回 rc=2147483908(0x80000104) 且无输出，
属环境异常；同一 .zc 在新进程里手工跑 rc=0。故每段 <=20 题、段间独立进程。

为什么要增量落盘
----------------
2026-12-29 实测：I/C 组个别题在显存紧张时退化到 CPU 单核，单题可跑 20 分钟以上；
段级 json 只在段尾写一次，段被中断即整段 20 题成果全丢（本轮段2 已因此损失 7 题）。
本脚本**每题完成立即追加** `<输出>.jsonl`，段被中断只丢当前那一题。

口径
----
- 判定：智能体输出 `[意图] X · 编译通过`（含机械修复层），与历史基线同源
- 跳数：`[高质] 级联 N 跳，编译通过/未通过`
- 纯只读评测：不改内核、不改 BRIEF、不改账口径（账沿用默认路径）

用法
----
    python 方案\\工具\\六跳评测.py --段 1-20  --输出 <temp>/seg_1.json
    python 方案\\工具\\六跳评测.py --全量     --输出目录 方案\\基线数据 --前缀 级联_hop6_16
    # 段被中断后：同一命令重跑即可，已完成的题从 jsonl 自动跳过
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import time

ZH = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
AGENT = os.path.join(ZH, '智能', 'zhc智能体.py')
EVALSET = os.path.join(ZH, '方案', '评测集_100条_1.0.json')
PY_TRAIN = r'D:\DevEnv\venv-train\Scripts\python.exe'

RE_HOP = re.compile(r'\[高质\] 级联 (\d+) 跳，编译(通过|未通过)')
RE_INTENT = re.compile(r'\[意图\] (\S+) · (.+)$')
RE_RUNOK = re.compile(r'\[成功\] 编译通过且实跑通过')

慢题阈值 = 600


def 载模块():
    spec = importlib.util.spec_from_file_location('zhc_agent_mod', AGENT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['zhc_agent_mod'] = mod
    spec.loader.exec_module(mod)
    return mod


def 读已完成(jsonl):
    完成 = {}
    if os.path.isfile(jsonl):
        for line in open(jsonl, encoding='utf-8', errors='replace'):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if 'i' in r:
                    完成[r['i']] = r
            except Exception:
                pass
    return 完成


def 前置校验():
    """训练产物前置校验。

    --高质 依赖 方案/训练产物 下的 v13/v15 adapter；该目录被 .gitignore 排除，
    会被环境后台成批清理。缺失时智能体静默降级 ollama，整段评测产出全假失败
    （2026-12-29 实测两轮共 10 题全 FAIL、跳=None），污染基线数据。故在生成前 fail-fast。
    """
    缺 = []
    for 名 in ('lora_coder3b_v13', 'lora_coder3b_v15'):
        d = os.path.join(ZH, '方案', '训练产物', 名)
        for f in ('adapter_config.json', 'adapter_model.safetensors'):
            if not os.path.isfile(os.path.join(d, f)):
                缺.append(os.path.join(d, f))
    return 缺


def 自动恢复训练产物():
    """缺件时直接调用恢复工具自愈（--ensure），避免整段评测产出全假失败。

    训练产物目录被 .gitignore 排除、不受 git 保护，历史上多次被外部清理整批清空；
    前置校验只 fail-fast 仍需人工介入，故改为先自愈、再判缺。
    """
    工 = os.path.join(ZH, '方案', '工具', '恢复训练产物.py')
    if not os.path.isfile(工):
        print('[自动恢复] 恢复工具不在场，跳过自愈：' + 工, flush=True)
        return
    print('[自动恢复] 训练产物缺件，调用 恢复训练产物.py --ensure', flush=True)
    try:
        import subprocess
        r = subprocess.run([sys.executable, '-X', 'utf8', 工, '--ensure'], cwd=ZH,
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        for l in (r.stdout or '').strip().splitlines()[-4:]:
            print('  ' + l, flush=True)
        if r.returncode != 0:
            print('  [自动恢复] rc=%d %s' % (r.returncode, (r.stderr or '').strip()[:200]), flush=True)
    except Exception as e:
        print('  [自动恢复] 异常：%r' % (e,), flush=True)


def 跑段(lo, hi, out, 全部题):
    缺 = 前置校验()
    if 缺:
        自动恢复训练产物()
        缺 = 前置校验()
    if 缺:
        print('[前置校验失败] 训练产物不在场，--高质 会静默降级 ollama 并产出全假失败：', flush=True)
        for p in 缺:
            print('  缺 ' + p, flush=True)
        print('先执行: python 方案\\工具\\恢复训练产物.py --write', flush=True)
        raise SystemExit(3)
    题 = [x for x in 全部题 if lo <= x['i'] <= hi]
    jsonl = out + 'l' if out.endswith('.json') else out + '.jsonl'
    完成 = 读已完成(jsonl)
    待跑 = [x for x in 题 if x['i'] not in 完成]
    print('[段 %d-%d] 共 %d 题，已完成 %d，待跑 %d' % (
        lo, hi, len(题), len(完成), len(待跑)), flush=True)

    行 = []
    if 待跑:
        mod = 载模块()
        agent = mod.智能体(model='zhc-coder-v15:q8,zhc-coder-v16:q8',
                         rounds=3, 自愈=True, 高质=True)
        for it in 待跑:
            buf = io.StringIO()
            t0 = time.time()
            err = None
            try:
                with contextlib.redirect_stdout(buf):
                    agent.处理(it['需求'])
            except Exception as e:
                err = '%s: %s' % (type(e).__name__, e)
            text = buf.getvalue()
            dt = round(time.time() - t0, 1)
            m = RE_HOP.search(text)
            hop = int(m.group(1)) if m else None
            m2 = RE_INTENT.search(text)
            intent = m2.group(2).strip() if m2 else None
            r = {
                'i': it['i'], '组': it['组'], '层级': it['层级'], '需求': it['需求'],
                'ok': bool(hop is not None and '编译通过' in (intent or '')),
                '跳': hop, '意图': intent,
                '实跑通过': bool(RE_RUNOK.search(text)),
                '耗时': dt, 'err': err,
                '降级ollama': '本题降级 ollama' in text,
            }
            with open(jsonl, 'a', encoding='utf-8') as f:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
            完成[r['i']] = r
            print('[%3d] %s 跳=%s %s %6.1fs%s%s' % (
                it['i'], 'OK ' if r['ok'] else 'FAIL', hop, it['层级'], dt,
                ('  <<慢题' if dt >= 慢题阈值 else ''),
                ('  ERR ' + err) if err else ''), flush=True)
            if r['降级ollama']:
                print('[中止] 本题降级 ollama，说明高质后端未生效；停止本段以免产出假失败。'
                      '先执行 python 方案\\工具\\恢复训练产物.py --write 再重跑。', flush=True)
                agent._关高质()
                raise SystemExit(3)
        agent._关高质()

    for it in 题:
        if it['i'] in 完成:
            行.append(完成[it['i']])
    行.sort(key=lambda r: r['i'])
    段 = {'段': [lo, hi], '题数': len(行),
         '通过': sum(1 for r in 行 if r['ok']), '明细': 行}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(段, f, ensure_ascii=False, indent=1)
    print('[段完成] %d/%d 通过 -> %s' % (段['通过'], 段['题数'], out), flush=True)
    return 段


def 合并(段们, 输出目录, 前缀):
    所有 = []
    for d in 段们:
        所有.extend(d['明细'])
    所有.sort(key=lambda r: r['i'])
    层 = {}
    for r in 所有:
        L = r['层级']
        层.setdefault(L, [0, 0])
        层[L][1] += 1
        if r['ok']:
            层[L][0] += 1
    跳 = {}
    for r in 所有:
        if r['ok'] and r['跳']:
            跳[r['跳']] = 跳.get(r['跳'], 0) + 1
    总 = len(所有)
    通过 = sum(1 for r in 所有 if r['ok'])
    合 = {
        '口径': '智能体口径 · --高质 三级分层级联（ROUTES 六跳）',
        '内核': '见 zhc.py 版本行',
        '评测集': '方案/评测集_100条_1.0.json',
        '判定': '[意图] · 编译通过（含机械修复层）',
        '日期': time.strftime('%Y-%m-%d %H:%M:%S'),
        '题数': 总, '通过': 通过,
        '通过率': round(通过 * 100.0 / 总, 1) if 总 else 0,
        '层级': {k: '%d/%d' % (v[0], v[1]) for k, v in sorted(层.items())},
        '命中跳分布': 跳,
        '总生成': sum(跳.values()),
        '均生成': round(sum(k * v for k, v in 跳.items()) / sum(跳.values()), 2) if 跳 else 0,
        '失败题': [r['i'] for r in 所有 if not r['ok']],
        '降级题': [r['i'] for r in 所有 if r.get('降级ollama')],
        '明细': 所有,
    }
    p = os.path.join(输出目录, 前缀 + '_合并.json')
    os.makedirs(输出目录, exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(合, f, ensure_ascii=False, indent=1)
    print('[汇总] %d/%d = %.1f%% | 层级 %s | 跳 %s | 均 %.2f' % (
        通过, 总, 合['通过率'], 合['层级'], 跳, 合['均生成']))
    print('[汇总] 失败题 %s | 降级题 %s' % (合['失败题'], 合['降级题']))
    print('[合并件] %s' % p)
    return 合


def main():
    ap = argparse.ArgumentParser(description='ZHC 六跳全量评测（智能体口径）')
    ap.add_argument('--段', default=None, help='题段，如 21-40')
    ap.add_argument('--全量', action='store_true', dest='全量', help='按 20 题一段跑 1-100')
    ap.add_argument('--输出', default=None, help='单段时输出 json 路径')
    ap.add_argument('--输出目录', default=None, dest='输出目录', help='全量时输出目录')
    ap.add_argument('--前缀', default='级联_hop6', help='全量时文件名前缀')
    args = ap.parse_args()

    数据 = json.load(open(EVALSET, encoding='utf-8'))
    全部题 = 数据['样本']

    if args.全量:
        目 = args.输出目录 or os.path.join(ZH, '方案', '基线数据')
        段们 = []
        for lo in range(1, 101, 20):
            hi = lo + 19
            out = os.path.join(目, '%s_seg%d.json' % (args.前缀, (lo - 1) // 20 + 1))
            段们.append(跑段(lo, hi, out, 全部题))
        合并(段们, 目, args.前缀)
    elif args.段:
        lo, hi = [int(x) for x in args.段.split('-')]
        if not args.输出:
            print('单段需给 --输出 <json>')
            return 2
        跑段(lo, hi, args.输出, 全部题)
    else:
        print('需指定 --段 或 --全量')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
