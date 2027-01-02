# -*- coding: utf-8 -*-
"""口语化需求闭环评测（意图判定 + 智能体生成并编译）。

与 验证_智能体口径_1.0.py 的区别：
  那条读纯生成评测集、直接调 生成并编译，绕过意图判定，测的是「生成侧」；
  这条读 评测集_口语化_1.0.json，先记录 判定意图 的判定结果，再对期望为「创建」的题
  走完整生成并编译（含手册注入、机械修复、多轮换模型），一次性给出两个指标：
    1) 意图准确率：口语说法能否被分到正确分支
    2) 闭环通过率：判对分支后能否真的编译通过

用法：
  python 验证_口语化闭环_1.0.py --models "zhc-coder-v15:q8,zhc-coder-v16:q8" --tag kou_v15_v16
  python 验证_口语化闭环_1.0.py --ids 1,2,3 --only-intent   # 只测意图，不跑生成（秒级）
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
ap.add_argument("--models", default="zhc-coder-v15:q8,zhc-coder-v16:q8")
ap.add_argument("--tag", default="kou_v15_v16")
ap.add_argument("--ids", default="")
ap.add_argument("--rounds", type=int, default=3)
ap.add_argument("--only-intent", action="store_true", help="只跑意图判定，不跑生成")
ap.add_argument("--集", default="主", choices=["主", "L3扩充", "全部"],
                help="主=评测集_口语化_1.2.json（61 条）；L3扩充=评测集_口语化_L3扩充_1.0.json（20 条 L3）；"
                     "全部=两者合并（81 条，L3 合计 31 条）")
a = ap.parse_args()


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


集文件 = {"主": ["评测集_口语化_1.2.json"],
          "L3扩充": ["评测集_口语化_L3扩充_1.0.json"],
          "全部": ["评测集_口语化_1.2.json", "评测集_口语化_L3扩充_1.0.json"]}[a.集]
data = []
for 名 in 集文件:
    o = json.load(io.open(os.path.join(ZHC, "方案", 名), encoding="utf-8"))
    if isinstance(o, dict):
        o = o.get("样本") or list(o.values())
    data.extend(o)
题号 = [int(x["i"]) for x in data]
if len(题号) != len(set(题号)):
    raise SystemExit("[FATAL] 集合题号重复：%s" % sorted(t for t in set(题号) if 题号.count(t) > 1))
if a.ids.strip():
    want = {int(x) for x in a.ids.split(",") if x.strip()}
    data = [x for x in data if int(x["i"]) in want]

log("模型链 %s | 题 %d | 只测意图 %s" % (a.models, len(data), a.only_intent))

rows, t0 = [], time.time()
for n, it in enumerate(data, 1):
    i = int(it["i"])
    意图 = M.判定意图(it["需求"])
    rec = {"i": i, "类别": it.get("类别"), "层级": it.get("层级", "-"), "期望意图": it["期望意图"], "实测意图": 意图,
           "意图对": 意图 == it["期望意图"], "需求": it["需求"],
           "跑生成": False, "ok": None, "轮": 0, "模型序": []}
    if not a.only_intent and it["期望意图"] == "创建":
        rec["跑生成"] = True
        buf = io.StringIO()
        agent = M.智能体(model=a.models, endpoint="http://127.0.0.1:11434",
                         rounds=a.rounds, 自愈=False)
        try:
            with contextlib.redirect_stdout(buf):
                ok = bool(agent.生成并编译(it["需求"], 允许分段=False))
        except Exception as e:
            ok = False
            rec["异常"] = repr(e)[:200]
        txt = buf.getvalue()
        used = [l.split("本地模型 ")[-1].split(" 生成")[0] for l in txt.splitlines() if "本地模型 " in l]
        rec.update({"ok": ok, "轮": len(used), "模型序": used[:6]})
    rows.append(rec)
    if n % 3 == 0 or n == len(data):
        done = [r for r in rows if r["跑生成"]]
        ok_n = sum(1 for r in done if r["ok"])
        log("%d/%d | 意图对 %d | 闭环 %d/%d | %.1f 分" % (
            n, len(data), sum(1 for r in rows if r["意图对"]), ok_n, len(done),
            (time.time() - t0) / 60))

意图对 = sum(1 for r in rows if r["意图对"])
跑 = [r for r in rows if r["跑生成"]]
过 = sum(1 for r in 跑 if r["ok"])
rep = {"口径": "KOU-AGENT-1.0", "模型链": a.models, "题数": len(rows),
       "意图准确": 意图对, "意图准确率": round(100.0 * 意图对 / len(rows), 1),
       "闭环题数": len(跑), "闭环通过": 过,
       "闭环通过率": (round(100.0 * 过 / len(跑), 1) if 跑 else None),
       "均轮数": (round(sum(r["轮"] for r in 跑) / len(跑), 2) if 跑 else None),
       "意图错题": [(r["i"], r["期望意图"], r["实测意图"], r["需求"]) for r in rows if not r["意图对"]],
       "闭环失败": [r["i"] for r in 跑 if not r["ok"]],
       "分层": {lv: "%d/%d" % (sum(1 for r in 跑 if r["层级"] == lv and r["ok"]),
                              sum(1 for r in 跑 if r["层级"] == lv))
                for lv in ("L1", "L2", "L3")}, "明细": rows}
out = os.path.join(ZHC, "方案", "基线数据", "口语化闭环_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
log("=== 意图 %d/%d = %.1f%% | 闭环 %s/%s = %s%% | 均轮 %s" % (
    意图对, len(rows), rep["意图准确率"], 过, len(跑), rep["闭环通过率"], rep["均轮数"]))
log("意图错题 %s" % [x[0] for x in rep["意图错题"]])
log("闭环失败 %s" % rep["闭环失败"])
log("报告 %s" % out)