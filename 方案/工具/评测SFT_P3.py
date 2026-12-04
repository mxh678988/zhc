# -*- coding: utf-8 -*-
"""ZHC P3 · SFT 模型一次编译通过率评测（口径 P3-EVAL-1.0）

与 BASELINE-L1-1.0 口径对齐的六项：评测集、提示词来源（SYNTAX_BRIEF 全文）、
温度 0.2、seed 42、num_predict 1200、单次生成不经智能体链路不自愈；
差异仅在推理后端：由 ollama qwen2.5:3b 换成 本地 4bit 基座 + LoRA 适配器。
判定：python zhc.py <样本> --诊断，取最后一行 JSON ok==true。

用法：
  python 评测SFT_P3.py --lora 方案\训练产物\lora_coder3b_v1s --tag sft_v1s
  python 评测SFT_P3.py --lora ... --limit 10     冒烟
"""
import os, sys, json, re, io, time, subprocess, argparse

os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from peft import PeftModel

ZHC = r"D:\DevEnv\zhc"
PY = sys.executable
BASE = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
SAMPLE_ROOT = os.path.join(ZHC, "方案", "基线数据")
DATA_ROOT = os.path.join(ZHC, "方案", "基线数据")

ap = argparse.ArgumentParser()
ap.add_argument("--lora", required=True)
ap.add_argument("--tag", default="sft")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--temp", type=float, default=0.2)
ap.add_argument("--seed", type=int, default=42)
ap.add_argument("--maxnew", type=int, default=1200)
ap.add_argument("--bs", type=int, default=4)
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
        out = (r.stdout or "").strip().splitlines()
        for line in reversed(out):
            line = line.strip()
            if line.startswith("{"):
                d = json.loads(line)
                return bool(d.get("ok")), d.get("码"), d.get("消息")
    except Exception as e:
        return False, "EXC", str(e)[:120]
    return False, "NOJSON", (r.stdout or "")[-120:]


BRIEF = brief()
log("提示词 SYNTAX_BRIEF %d 字 | LoRA %s" % (len(BRIEF), a.lora))

bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                         bnb_4bit_use_double_quant=True,
                         bnb_4bit_compute_dtype=torch.float16)
tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True, use_fast=True)
model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=bnb,
                                             device_map={"": 0}, trust_remote_code=True)
model = PeftModel.from_pretrained(model, os.path.join(ZHC, a.lora))
model.eval()
log("模型就绪 显存 %.1f GB" % (torch.cuda.memory_allocated() / 2**30))

data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
if a.limit:
    data = data[:a.limit]

sdir = os.path.join(SAMPLE_ROOT, "样本_%s" % a.tag)
os.makedirs(sdir, exist_ok=True)
torch.manual_seed(a.seed)

tok.padding_side = "left"
if tok.pad_token_id is None:
    tok.pad_token = tok.eos_token

rows = []
t0 = time.time()
for b0 in range(0, len(data), a.bs):
    chunk = data[b0:b0 + a.bs]
    texts = []
    for item in chunk:
        msgs = [{"role": "system", "content": BRIEF},
                {"role": "user", "content": item["需求"]}]
        texts.append(tok.apply_chat_template(msgs, tokenize=False,
                                             add_generation_prompt=True))
    enc = tok(texts, return_tensors="pt", padding=True).to("cuda")
    inlen = enc["input_ids"].shape[1]
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=a.maxnew, do_sample=True,
                             temperature=a.temp, top_p=1.0, top_k=0,
                             repetition_penalty=1.0, pad_token_id=tok.pad_token_id)
    for j, item in enumerate(chunk):
        n = b0 + j + 1
        i = item.get("i", n)
        gen = tok.decode(out[j][inlen:], skip_special_tokens=True)
        code = clean(gen)
        fp = os.path.join(sdir, "%s_%s.zc" % (i, a.seed))
        io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
        ok, ec, msg = diagnose(fp)
        rows.append({"i": i, "组": item.get("组"), "层级": item.get("层级"),
                     "ok": ok, "码": ec, "消息": msg, "文件": fp})
    if n % 10 == 0 or n == len(data):
        ok_n = sum(1 for r in rows if r["ok"])
        log("%d/%d 通过 %d (%.1f%%) | %.0f 分钟" % (
            n, len(data), ok_n, 100.0 * ok_n / n, (time.time() - t0) / 60))

ok_n = sum(1 for r in rows if r["ok"])
from collections import Counter, defaultdict
by_lv = defaultdict(lambda: [0, 0])
by_gp = defaultdict(lambda: [0, 0])
for r in rows:
    by_lv[r["层级"]][1] += 1; by_gp[r["组"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1; by_gp[r["组"]][0] += 1
codes = Counter(r["码"] for r in rows if not r["ok"])

rep = {"口径": "P3-EVAL-1.0", "适配器": a.lora, "温度": a.temp, "seed": a.seed,
       "num_predict": a.maxnew, "评测集": EVALSET, "总数": len(rows),
       "通过": ok_n, "一次通过率": round(100.0 * ok_n / len(rows), 1),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "分组": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_gp.items())},
       "失败码": dict(codes.most_common()),
       "明细": [{k: r[k] for k in ("i", "组", "层级", "ok", "码", "消息")} for r in rows]}
out_json = os.path.join(DATA_ROOT, "基线_L1_%s.json" % a.tag)
json.dump(rep, io.open(out_json, "w", encoding="utf-8", newline="\n"),
          ensure_ascii=False, indent=1)
log("一次通过率 %d/%d = %.1f%%" % (ok_n, len(rows), 100.0 * ok_n / len(rows)))
log("分层 %s" % rep["分层"])
log("失败码 %s" % rep["失败码"])
log("未通过 %d 条：%s" % (len(rows) - ok_n,
    [r["i"] for r in rows if not r["ok"]]))
log("报告 %s" % out_json)
