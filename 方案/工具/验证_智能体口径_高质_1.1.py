# -*- coding: utf-8 -*-
"""按产品真实口径跑评测集，支持 --高质 旁路（transformers 三级级联）。

与 验证_智能体口径_1.0.py 同一套题、同一口径（都走 智能体.生成并编译），
唯一差别：构造 智能体 时传 高质=True，改由 transformers 级联生成。

两个工程细节：
1. 所有题共用同一个高质后端进程——否则每题都要重新加载 4bit 权重（约 40 秒），
   20 题光冷启动就多花 13 分钟，测出来的耗时也不反映真实使用。
2. 每跑完一题立即追加落盘到 --out 的 jsonl，超时/中断后重跑同一命令会自动跳过
   已完成的题，可以放心分批跑。
"""
import os, sys, io, json, time, argparse, contextlib

ZHC = r"D:\DevEnv\zhc"
sys.path.insert(0, ZHC)
sys.path.insert(0, os.path.join(ZHC, "智能"))
os.chdir(ZHC)

import importlib.util
spec = importlib.util.spec_from_file_location("zcagent", os.path.join(ZHC, "智能", "zhc智能体.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

ap = argparse.ArgumentParser()
ap.add_argument("--ids", default="")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--out", default=os.path.join(ZHC, "方案", "基线数据", "高质口径_逐题.jsonl"))
ap.add_argument("--tag", default="agent_high")
a = ap.parse_args()


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


data = json.load(io.open(os.path.join(ZHC, "方案", "评测集_100条_1.0.json"), encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
if a.ids.strip():
    want = {int(x) for x in a.ids.split(",") if x.strip()}
    data = [x for x in data if int(x["i"]) in want]
if a.limit:
    data = data[:a.limit]

os.makedirs(os.path.dirname(a.out), exist_ok=True)
done = set()
if os.path.isfile(a.out):
    for line in io.open(a.out, encoding="utf-8"):
        line = line.strip()
        if line:
            try:
                done.add(int(json.loads(line)["i"]))
            except Exception:
                pass
todo = [x for x in data if int(x["i"]) not in done]
log("总 %d 题，已完成 %d，本次要跑 %d" % (len(data), len(data) - len(todo), len(todo)))

# 共享高质后端：起一次，所有题复用
share = None
if todo:
    boot = M.智能体(model="zhc-coder-v15:q8,zhc-coder-v13:q8", endpoint="http://127.0.0.1:11434",
                    rounds=a.rounds, 自愈=False, 高质=True)
    t = time.time()
    share = boot._高质起服务()
    log("高质后端就绪，加载 %.1fs" % (time.time() - t))

t0 = time.time()
for n, it in enumerate(todo, 1):
    i = int(it["i"])
    tt = time.time()
    buf = io.StringIO()
    agent = M.智能体(model="zhc-coder-v15:q8,zhc-coder-v13:q8", endpoint="http://127.0.0.1:11434",
                     rounds=a.rounds, 自愈=False, 高质=True)
    agent._高质服务 = share          # 复用常驻后端，不每题重加载
    try:
        with contextlib.redirect_stdout(buf):
            ok = bool(agent.生成并编译(it["需求"], 允许分段=False))
    except Exception as e:
        ok = False
    txt = buf.getvalue()
    跳 = [l for l in txt.splitlines() if "[高质] 级联" in l]
    用 = sum(1 for l in txt.splitlines() if "生成代码" in l)
    row = {"i": i, "层级": it.get("层级"), "ok": ok, "轮": 用,
           "耗时": round(time.time() - tt, 1), "跳": 跳[:1]}
    with io.open(a.out, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log("%d 题[%s] %s %.1fs 轮%d 累计 %.1f 分" % (
        i, it.get("层级"), "过" if ok else "败", time.time() - tt, 用, (time.time() - t0) / 60))

rows = [json.loads(l) for l in io.open(a.out, encoding="utf-8") if l.strip()]
rows = [r for r in rows if int(r["i"]) in {int(x["i"]) for x in data}]
ok_n = sum(1 for r in rows if r["ok"])
from collections import defaultdict
by = defaultdict(lambda: [0, 0])
for r in rows:
    by[r["层级"]][1] += 1
    if r["ok"]:
        by[r["层级"]][0] += 1
log("=== %d/%d = %.1f%% | 分层 %s | 均轮 %.2f | 均耗时 %.1fs | 失败 %s" % (
    ok_n, len(rows), 100.0 * ok_n / max(1, len(rows)),
    {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by.items())},
    sum(r["轮"] for r in rows) / max(1, len(rows)),
    sum(r["耗时"] for r in rows) / max(1, len(rows)),
    [r["i"] for r in rows if not r["ok"]]))
