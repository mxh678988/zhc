# -*- coding: utf-8 -*-
"""验证 ollama 部署的 ZHC 微调模型是否保持训练效果（口径 P3-EVAL-1.0 对齐）。

走 /api/chat（system+user，等价于 transformers 的 apply_chat_template），
生成后用 zhc.py --诊断 判定一次通过。

用法：
  python 验证_ollama模型_1.0.py --model zhc-coder-v13 --n 20 --tag ollama_v13
  python 验证_ollama模型_1.0.py --model qwen2.5-coder:3b-instruct-q4 --n 20 --tag ollama_base
"""
import os, sys, re, io, json, time, argparse, urllib.request, subprocess

ZHC = r"D:\DevEnv\zhc"
PY = sys.executable
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
DATA_ROOT = os.path.join(ZHC, "方案", "基线数据")
BASELINE = os.path.join(DATA_ROOT, "基线_L1_sft_v13.json")

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
ap.add_argument("--tag", required=True)
ap.add_argument("--n", type=int, default=0, help="0=全部")
ap.add_argument("--ids", default="", help="指定题号，逗号分隔")
ap.add_argument("--temp", type=float, default=0.2)
ap.add_argument("--maxnew", type=int, default=1200)
ap.add_argument("--seed", type=int, default=42)
a = ap.parse_args()


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def brief():
    s = io.open(os.path.join(ZHC, "智能", "zhc智能体.py"), encoding="utf-8").read()
    m = re.search(r'SYNTAX_BRIEF\s*=\s*("""|\'\'\')(.*?)\1', s, re.S)
    return m.group(2)


def clean(t):
    t = t.strip()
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
    except Exception as e:
        return False, "EXC"
    return False, "NOJSON"


def chat(system, user):
    payload = json.dumps({
        "model": a.model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "stream": False,
        "options": {"temperature": a.temp, "num_predict": a.maxnew,
                    "seed": a.seed, "top_p": 1.0, "top_k": 0,
                    "repeat_penalty": 1.0},
    }).encode("utf-8")
    req = urllib.request.Request(a.endpoint.rstrip("/") + "/api/chat", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8")).get("message", {}).get("content", "")


BRIEF = brief()
data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
by_i = {int(x["i"]): x for x in data}

if a.ids.strip():
    items = [by_i[int(x)] for x in a.ids.split(",") if x.strip()]
elif a.n:
    base = json.load(io.open(BASELINE, encoding="utf-8"))
    fail = [r["i"] for r in base["明细"] if not r["ok"]]
    ok = [r["i"] for r in base["明细"] if r["ok"]]
    half = max(1, a.n // 2)
    items = [by_i[i] for i in (fail[:half] + ok[:a.n - half])]
else:
    items = data

log("模型 %s | 题 %d 条 | BRIEF %d 字" % (a.model, len(items), len(BRIEF)))
sdir = os.path.join(DATA_ROOT, "样本_%s" % a.tag)
os.makedirs(sdir, exist_ok=True)

rows, t0 = [], time.time()
for n, it in enumerate(items, 1):
    i = int(it["i"])
    code = clean(chat(BRIEF, it["需求"]))
    fp = os.path.join(sdir, "%s.zc" % i)
    io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
    ok, ec = diagnose(fp)
    rows.append({"i": i, "组": it.get("组"), "层级": it.get("层级"), "ok": ok, "码": ec})
    if n % 5 == 0 or n == len(items):
        ok_n = sum(1 for r in rows if r["ok"])
        log("%d/%d 通过 %d (%.1f%%) | %.1f 分钟" % (
            n, len(items), ok_n, 100.0 * ok_n / n, (time.time() - t0) / 60))

from collections import Counter, defaultdict
ok_n = sum(1 for r in rows if r["ok"])
by_lv = defaultdict(lambda: [0, 0])
for r in rows:
    by_lv[r["层级"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1
rep = {"口径": "P3-EVAL-1.0-ollama", "模型": a.model, "温度": a.temp, "seed": a.seed,
       "num_predict": a.maxnew, "题数": len(rows), "通过": ok_n,
       "通过率": round(100.0 * ok_n / len(rows), 1),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "失败码": dict(Counter(r["码"] for r in rows if not r["ok"]).most_common()),
       "未通过": [r["i"] for r in rows if not r["ok"]], "明细": rows}
out = os.path.join(DATA_ROOT, "ollama验证_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
log("=== %d/%d = %.1f%% | 分层 %s | 未过 %s" % (ok_n, len(rows), rep["通过率"],
    rep["分层"], rep["未通过"]))
log("报告 %s" % out)
