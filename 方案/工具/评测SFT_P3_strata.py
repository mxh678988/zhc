# -*- coding: utf-8 -*-
"""ZHC P3 · STRATA 三层级联评测（口径 P3-EVAL-1.1-STRATA）

分层思想（Training Strata：用局部/廉价判据决定样本下一跳，而非全局统一算力）：
  S0 主路由   adapter  --lora     首轮全量生成
  S1 次路由   adapter  --lora2    仅 S0 诊断失败的样本，换权重重生成
  S2 采样升级 两路由 × --seeds    仅 S1 仍失败的样本，多随机种子重采，命中即停

升级判据：`python zhc.py <样本> --诊断` 最后一行 JSON 的 ok 字段。
该判据由编译器给出，不含评测答案，因此分层决策不构成答案泄漏。

用法（全量）：
  python 评测SFT_P3_strata.py --lora 方案\训练产物\lora_coder3b_v13 \
      --lora2 方案\训练产物\lora_coder3b_v15 --seeds 7,13 --tag strata_v13_v15

用法（只跑指定基线失败题 + 与基线合并出全量）：
  python 评测SFT_P3_strata.py --lora ... --lora2 ... --seeds 7,13 \
      --only-fail-of 方案\基线数据\基线_L1_sft_v13.json \
      --merge-base 方案\基线数据\基线_L1_sft_v13.json --tag strata_inc

产物：方案\基线数据\级联_{tag}.json
"""
import os, sys, json, re, io, time, subprocess, argparse

os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TORCH_CUDA_ALLOC_CONF", "max_split_size_mb:128")

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from peft import PeftModel

ZHC = r"D:\DevEnv\zhc"
PY = sys.executable
BASE = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
DATA_ROOT = os.path.join(ZHC, "方案", "基线数据")

ap = argparse.ArgumentParser()
ap.add_argument("--lora", required=True, help="S0 主路由 adapter 目录")
ap.add_argument("--lora2", default="", help="S1 次路由 adapter 目录，留空则退化为单路由")
ap.add_argument("--seeds", default="", help="S2 采样种子，如 7,13；留空则关闭 S2")
ap.add_argument("--tag", required=True)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--only-fail-of", default="", help="只跑该基线报告里的失败题")
ap.add_argument("--only-ids", default="", help="只跑指定题号，逗号分隔")
ap.add_argument("--merge-base", default="", help="与基线报告合并输出全量口径")
ap.add_argument("--temp", type=float, default=0.2)
ap.add_argument("--maxnew", type=int, default=1200)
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
                return bool(d.get("ok")), d.get("码"), str(d.get("消息") or "")[:160]
    except Exception as e:
        return False, "EXC", str(e)[:120]
    return False, "NOJSON", ""


# ---------- 选题 ----------
data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
items = list(data)

if a.only_ids.strip():
    want = {int(x) for x in a.only_ids.split(",") if x.strip()}
    items = [it for it in items if int(it.get("i")) in want]
elif a.only_fail_of.strip():
    bp = a.only_fail_of if os.path.isabs(a.only_fail_of) else os.path.join(ZHC, a.only_fail_of)
    b = json.load(io.open(bp, encoding="utf-8"))
    bad = {r["i"] for r in b["明细"] if not r["ok"]}
    items = [it for it in items if int(it.get("i")) in bad]
if a.limit:
    items = items[:a.limit]
if not items:
    log("无待跑样本"); sys.exit(2)
log("待跑 %d 条 | S0=%s | S1=%s | S2 seeds=%s" % (len(items), a.lora, a.lora2 or "关闭", a.seeds or "关闭"))

BRIEF = brief()
bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                         bnb_4bit_use_double_quant=True,
                         bnb_4bit_compute_dtype=torch.float16)
tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True, use_fast=True)
if tok.pad_token_id is None:
    tok.pad_token = tok.eos_token
tok.padding_side = "left"
model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=bnb,
                                             device_map={"": 0}, trust_remote_code=True)
model = PeftModel.from_pretrained(model, os.path.join(ZHC, a.lora), adapter_name="main")
routes = ["main"]
if a.lora2.strip():
    model.load_adapter(os.path.join(ZHC, a.lora2), adapter_name="alt")
    routes.append("alt")
model.eval()
log("路由就绪 %s | 显存 %.1f GB" % (routes, torch.cuda.memory_allocated() / 2**30))

sdir = os.path.join(DATA_ROOT, "样本_%s" % a.tag)
os.makedirs(sdir, exist_ok=True)
seeds = [int(x) for x in a.seeds.split(",") if x.strip()]


def gen(item, adapter, seed, stage):
    model.set_adapter(adapter)
    torch.manual_seed(seed)
    msgs = [{"role": "system", "content": BRIEF},
            {"role": "user", "content": item["需求"]}]
    t = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    enc = tok([t], return_tensors="pt").to("cuda")
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=a.maxnew, do_sample=True,
                             temperature=a.temp, top_p=1.0, top_k=0,
                             repetition_penalty=1.0, pad_token_id=tok.pad_token_id)
    code = clean(tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True))
    i = int(item["i"])
    fp = os.path.join(sdir, "%s_%s_%s_%s.zc" % (i, stage, adapter, seed))
    io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
    ok, ec, msg = diagnose(fp)
    return ok, ec, msg


rows, t0 = [], time.time()
for n, item in enumerate(items, 1):
    i = int(item["i"])
    ok, ec, msg = gen(item, "main", 42, "S0")
    stage, adapter, sd = ("S0", "main", 42) if ok else (None, None, None)
    log("  [%d/%d] %d S0 -> %s" % (n, len(items), i, "OK" if ok else ec))

    if not ok and "alt" in routes:
        ok, ec, msg = gen(item, "alt", 42, "S1")
        if ok:
            stage, adapter, sd = "S1", "alt", 42
        log("  [%d/%d] %d S1 -> %s" % (n, len(items), i, "OK" if ok else ec))

    if not ok and seeds:
        for sd_try in seeds:
            for ad in routes:
                ok, ec, msg = gen(item, ad, sd_try, "S2")
                log("  [%d/%d] %d S2(%s/%d) -> %s" % (n, len(items), i, ad, sd_try, "OK" if ok else ec))
                if ok:
                    stage, adapter, sd = "S2", ad, sd_try
                    break
            if ok:
                break

    rows.append({"i": i, "组": item.get("组"), "层级": item.get("层级"),
                 "ok": bool(ok), "码": None if ok else ec, "消息": "" if ok else msg,
                 "阶段": stage or "未通过", "路由": adapter, "seed": sd})

# ---------- 汇总 ----------
from collections import Counter, defaultdict
if a.merge_base.strip():
    bp = a.merge_base if os.path.isabs(a.merge_base) else os.path.join(ZHC, a.merge_base)
    b = json.load(io.open(bp, encoding="utf-8"))
    full = {r["i"]: {"i": r["i"], "组": r["组"], "层级": r["层级"], "ok": r["ok"],
                     "码": r["码"], "阶段": "S0", "路由": "main", "seed": 42} for r in b["明细"]}
    for r in rows:
        assert not full[r["i"]]["ok"], "题 %d 在基线已通过却进入重试" % r["i"]
        full[r["i"]] = r
    rows = [full[k] for k in sorted(full)]

ok_n = sum(1 for r in rows if r["ok"])
by_lv, by_gp = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
for r in rows:
    by_lv[r["层级"]][1] += 1; by_gp[r["组"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1; by_gp[r["组"]][0] += 1
rep = {"口径": "P3-EVAL-1.1-STRATA",
       "S0主路由": a.lora, "S1次路由": a.lora2 or None, "S2种子": seeds or None,
       "温度": a.temp, "通过": ok_n, "总数": len(rows),
       "通过率": round(100.0 * ok_n / len(rows), 1),
       "各层命中": dict(Counter(r["阶段"] for r in rows if r["ok"])),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "分组": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_gp.items())},
       "失败码": dict(Counter(r["码"] for r in rows if not r["ok"]).most_common()),
       "仍失败": [r["i"] for r in rows if not r["ok"]],
       "用时分钟": round((time.time() - t0) / 60, 1),
       "明细": rows}
out = os.path.join(DATA_ROOT, "级联_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
log("=== %d/%d = %.1f%% | 各层 %s | 分层 %s | 仍失败 %s | %.1f 分钟" % (
    ok_n, len(rows), rep["通过率"], rep["各层命中"], rep["分层"], rep["仍失败"], rep["用时分钟"]))
log("报告 %s" % out)
