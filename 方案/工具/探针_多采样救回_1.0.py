# -*- coding: utf-8 -*-
"""ZHC P3 · 残余失败题多采样救回探针（口径 P3-EVAL-1.1-STRATA / S2 采样升级）

strata 第三层：前两层权重路由均失败的题，用同一路由的不同采样种子重采，
命中即停。用于量化 test-time scaling 对残余失败题的边际收益。

用法：
  python 探针_多采样救回_1.0.py --lora 方案\训练产物\lora_coder3b_v13 \
    --lora2 方案\训练产物\lora_coder3b_v15 --ids 18,38,63,76,78,99 \
    --seeds 7,13 --tag multiseed_1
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
ap.add_argument("--lora", required=True)
ap.add_argument("--lora2", required=True)
ap.add_argument("--ids", required=True)
ap.add_argument("--seeds", default="7,13")
ap.add_argument("--tag", default="multiseed")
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
                return bool(d.get("ok")), d.get("码"), d.get("消息")
    except Exception as e:
        return False, "EXC", str(e)[:120]
    return False, "NOJSON", ""


BRIEF = brief()
ids = [int(x) for x in a.ids.split(",") if x.strip()]
seeds = [int(x) for x in a.seeds.split(",") if x.strip()]
data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
by_i = {int(it.get("i")): it for it in data}
items = [by_i[i] for i in ids]
log("题 %s | seed %s | 主 %s | 次 %s" % (ids, seeds, a.lora, a.lora2))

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
model.load_adapter(os.path.join(ZHC, a.lora2), adapter_name="alt")
model.eval()
log("双路由就绪 显存 %.1f GB" % (torch.cuda.memory_allocated() / 2**30))

sdir = os.path.join(DATA_ROOT, "样本_%s" % a.tag)
os.makedirs(sdir, exist_ok=True)


def gen1(item, adapter, seed):
    model.set_adapter(adapter)
    torch.manual_seed(seed)
    msgs = [{"role": "system", "content": BRIEF},
            {"role": "user", "content": item["需求"]}]
    t = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    enc = tok([t], return_tensors="pt").to("cuda")
    inlen = enc["input_ids"].shape[1]
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=a.maxnew, do_sample=True,
                             temperature=a.temp, top_p=1.0, top_k=0,
                             repetition_penalty=1.0, pad_token_id=tok.pad_token_id)
    code = clean(tok.decode(out[0][inlen:], skip_special_tokens=True))
    i = int(item["i"])
    fp = os.path.join(sdir, "%s_%s_%s.zc" % (i, adapter, seed))
    io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
    ok, ec, msg = diagnose(fp)
    return ok, ec, msg, fp


rows = []
t0 = time.time()
for item in items:
    i = int(item["i"])
    hit = None
    trials = []
    for adapter in ("main", "alt"):
        for sd in seeds:
            ok, ec, msg, fp = gen1(item, adapter, sd)
            trials.append({"路由": adapter, "seed": sd, "ok": ok, "码": ec})
            log("  题 %d %s/seed%d -> %s" % (i, adapter, sd, "OK" if ok else ec))
            if ok:
                hit = {"路由": adapter, "seed": sd, "文件": fp}
                break
        if hit:
            break
    rows.append({"i": i, "组": item.get("组"), "层级": item.get("层级"),
                 "救回": bool(hit), "命中": hit, "尝试": trials})

from collections import Counter
rescued = [r["i"] for r in rows if r["救回"]]
rep = {"口径": "P3-EVAL-1.1-STRATA/S2", "主路由": a.lora, "次路由": a.lora2,
       "题": ids, "seed组": seeds, "温度": a.temp,
       "总尝试": sum(len(r["尝试"]) for r in rows),
       "救回": rescued, "救回数": len(rescued),
       "仍失败": [r["i"] for r in rows if not r["救回"]],
       "明细": rows}
out = os.path.join(DATA_ROOT, "多采样_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"),
          ensure_ascii=False, indent=1)
log("救回 %d/%d %s | 仍失败 %s | 尝试 %d 次 | %.1f 分钟" % (
    len(rescued), len(rows), rescued, rep["仍失败"], rep["总尝试"],
    (time.time() - t0) / 60))
log("报告 %s" % out)
