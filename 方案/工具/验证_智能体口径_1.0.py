# -*- coding: utf-8 -*-
"""按产品真实口径（智能体生成提示 + 双路由自愈）跑评测集。

与 验证_ollama模型_1.0.py 的区别：那条走裸 /api/chat(system+user)，只测模型本身；
这条走 zhc智能体.py 的 生成并编译（含手册注入、择码、语法预处理、机械修复、多轮换模型），
反映用户实际使用时的成绩。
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
ap.add_argument("--models", default="zhc-coder-v15:q8,zhc-coder-v13:q8")
ap.add_argument("--tag", default="agent_v15_v13")
ap.add_argument("--ids", default="")
ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--limit", type=int, default=0)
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

log("模型链 %s | 题 %d" % (a.models, len(data)))

rows, t0 = [], time.time()
for n, it in enumerate(data, 1):
    i = int(it["i"])
    buf = io.StringIO()
    agent = M.智能体(model=a.models, endpoint="http://127.0.0.1:11434",
                     rounds=a.rounds, 自愈=False)
    try:
        with contextlib.redirect_stdout(buf):
            ok = bool(agent.生成并编译(it["需求"], 允许分段=False))
    except Exception as e:
        ok = False
    txt = buf.getvalue()
    used = [l.split("本地模型 ")[-1].split(" 生成")[0] for l in txt.splitlines() if "本地模型 " in l]
    rows.append({"i": i, "层级": it.get("层级"), "ok": ok, "轮": len(used), "模型序": used[:6]})
    if n % 5 == 0 or n == len(data):
        ok_n = sum(1 for r in rows if r["ok"])
        log("%d/%d 通过 %d (%.1f%%) | %.1f 分" % (n, len(data), ok_n, 100.0 * ok_n / n, (time.time() - t0) / 60))

from collections import Counter, defaultdict
ok_n = sum(1 for r in rows if r["ok"])
by_lv = defaultdict(lambda: [0, 0])
for r in rows:
    by_lv[r["层级"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1
rep = {"口径": "AGENT-CLI-1.0", "模型链": a.models, "题数": len(rows),
       "通过": ok_n, "通过率": round(100.0 * ok_n / len(rows), 1),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "平均轮数": round(sum(r["轮"] for r in rows) / len(rows), 2),
       "仍失败": [r["i"] for r in rows if not r["ok"]], "明细": rows}
out = os.path.join(ZHC, "方案", "基线数据", "智能体口径_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
log("=== %d/%d = %.1f%% | 分层 %s | 均轮 %.2f | 失败 %s" % (
    ok_n, len(rows), rep["通过率"], rep["分层"], rep["平均轮数"], rep["仍失败"]))
log("报告 %s" % out)
