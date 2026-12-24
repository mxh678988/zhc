# -*- coding: utf-8 -*-
"""ollama 侧多路由级联评测（异构模型 × 多种子）。

路线：
  S0  model[0] seed[0]
  S1  model[1] seed[0]
  S2  model[0] seed[1]
  S3  model[1] seed[1]
首个 ok 即停，记录每层救回。

用法：
  python 验证_ollama级联_1.0.py --models "zhc-coder-v13:q8,zhc-coder-v15:q8" --seeds 42,7 --tag ollama_cas_v13_v15
"""
import os, sys, re, io, json, time, argparse, urllib.request, subprocess

ZHC = r"D:\DevEnv\zhc"
PY = sys.executable
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
DATA_ROOT = os.path.join(ZHC, "方案", "基线数据")

ap = argparse.ArgumentParser()
ap.add_argument("--models", required=True, help="逗号分隔，按路由顺序")
ap.add_argument("--seeds", default="42,7")
ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
ap.add_argument("--tag", required=True)
ap.add_argument("--temp", type=float, default=0.2)
ap.add_argument("--maxnew", type=int, default=1200)
ap.add_argument("--ids", default="")
a = ap.parse_args()

MODELS = [m.strip() for m in a.models.split(",") if m.strip()]
SEEDS = [int(s) for s in a.seeds.split(",") if s.strip()]
ROUTES = [(MODELS[0], SEEDS[0])]
if len(MODELS) > 1:
    ROUTES.append((MODELS[1], SEEDS[0]))
for s in SEEDS[1:]:
    for m in MODELS:
        ROUTES.append((m, s))


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def brief():
    s = io.open(os.path.join(ZHC, "智能", "zhc智能体.py"), encoding="utf-8").read()
    m = re.search(r'SYNTAX_BRIEF\s*=\s*("""|\'\'\')(.*?)\1', s, re.S)
    return m.group(2)


def clean(t):
    t = (t or "").strip()
    t = re.sub(r"^```[a-zA-Z]*\s*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = re.sub(r"\n```\s*$", "", t)
    return t.strip() + "\n"


def diagnose(path):
    try:
        r = subprocess.run([PY, "zhc.py", path, "--诊断"], cwd=ZHC,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        for line in reversed((r.stdout or "").strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                d = json.loads(line)
                return bool(d.get("ok")), d.get("码")
    except Exception:
        return False, "EXC"
    return False, "NOJSON"


def chat(model, system, user, seed):
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "stream": False, "keep_alive": "10m",
        "options": {"temperature": a.temp, "num_predict": a.maxnew,
                    "seed": seed, "top_p": 1.0, "top_k": 0, "repeat_penalty": 1.0},
    }).encode("utf-8")
    req = urllib.request.Request(a.endpoint.rstrip("/") + "/api/chat", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8")).get("message", {}).get("content", "")


BRIEF = brief()
data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
if a.ids.strip():
    want = {int(x) for x in a.ids.split(",") if x.strip()}
    data = [x for x in data if int(x["i"]) in want]

log("路由 %s | 题 %d" % (ROUTES, len(data)))
sdir = os.path.join(DATA_ROOT, "样本_%s" % a.tag)
os.makedirs(sdir, exist_ok=True)

rows, t0, gen = [], time.time(), 0
for n, it in enumerate(data, 1):
    i = int(it["i"])
    rec = {"i": i, "组": it.get("组"), "层级": it.get("层级"),
           "跳": 0, "ok": False, "码": None, "由": None}
    for mi, (model, seed) in enumerate(ROUTES, 1):
        code = clean(chat(model, BRIEF, it["需求"], seed))
        gen += 1
        fp = os.path.join(sdir, "%s_s%d.zc" % (i, mi))
        io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
        ok, ec = diagnose(fp)
        if ok:
            rec.update({"跳": mi, "ok": True, "码": ec, "由": "%s/seed%d" % (model, seed)})
            break
        rec["码"] = ec
        rec["由"] = "%s/seed%d" % (model, seed)
    rows.append(rec)
    if n % 10 == 0 or n == len(data):
        ok_n = sum(1 for r in rows if r["ok"])
        log("%d/%d 通过 %d (%.1f%%) | 均生成 %.2f 次 | %.1f 分" % (
            n, len(data), ok_n, 100.0 * ok_n / n, gen / n, (time.time() - t0) / 60))

from collections import Counter, defaultdict
ok_n = sum(1 for r in rows if r["ok"])
by_lv = defaultdict(lambda: [0, 0])
for r in rows:
    by_lv[r["层级"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1
hop = Counter(r["跳"] for r in rows if r["ok"])
rep = {"口径": "P3-EVAL-1.1-STRATA-ollama", "路由": ["%s/seed%d" % r for r in ROUTES],
       "题数": len(rows), "通过": ok_n, "通过率": round(100.0 * ok_n / len(rows), 1),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "命中跳数": dict(sorted(hop.items())),
       "平均生成次数": round(gen / len(rows), 2),
       "失败码": dict(Counter(r["码"] for r in rows if not r["ok"]).most_common()),
       "仍失败": [r["i"] for r in rows if not r["ok"]], "明细": rows}
out = os.path.join(DATA_ROOT, "级联_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
log("=== %d/%d = %.1f%% | 分层 %s | 命中 %s | 均生成 %.2f | 失败 %s" % (
    ok_n, len(rows), rep["通过率"], rep["分层"], rep["命中跳数"],
    rep["平均生成次数"], rep["仍失败"]))
log("报告 %s" % out)
