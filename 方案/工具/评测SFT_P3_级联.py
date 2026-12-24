# -*- coding: utf-8 -*-
"""ZHC P3 · SFT 分层级联评测（口径 P3-EVAL-1.1-STRATA）

strata 落地点：单一全局训练信号会让不同难度层此消彼长（零和）；把能力按层
拆成多路由，用编译诊断器做无监督升级，可把各路由的强项拼起来。
诊断器客观、不含答案，因此不是 oracle 取或，而是可部署的推理策略。

流程：主路由 adapter 生成 -> zhc --诊断 -> 失败样本移交次路由重试 -> 再诊断。
两路由均失败才计为失败。

用法：
  python 评测SFT_P3_级联.py --lora 方案\训练产物\lora_coder3b_v13 \
      --lora2 方案\训练产物\lora_coder3b_v15 --tag strata_v13_v15
  python 评测SFT_P3_级联.py ... --only-fail-of 方案\基线数据\基线_L1_sft_v13.json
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
ap.add_argument("--lora", required=True, help="主路由适配器")
ap.add_argument("--lora2", required=True, help="次路由适配器")
ap.add_argument("--tag", default="strata")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--only-fail-of", default="", help="只跑该基线报告中的失败题")
ap.add_argument("--only-ids", default="", help="逗号分隔题号")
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
    return False, "NOJSON", ""


BRIEF = brief()
log("主路由 %s | 次路由 %s | 提示词 %d 字" % (a.lora, a.lora2, len(BRIEF)))

# ---------- 数据 ----------
data = json.load(io.open(EVALSET, encoding="utf-8"))
if isinstance(data, dict):
    data = data.get("样本") or list(data.values())
by_i = {int(it.get("i")): it for it in data}
if a.only_ids:
    ids = [int(x) for x in a.only_ids.split(",") if x.strip()]
    data = [by_i[i] for i in ids]
elif a.only_fail_of:
    base = json.load(io.open(a.only_fail_of, encoding="utf-8"))
    fids = [int(r["i"]) for r in base["明细"] if not r["ok"]]
    data = [by_i[i] for i in fids]
    log("从 %s 取失败题 %d 条: %s" % (os.path.basename(a.only_fail_of), len(data), fids))
if a.limit:
    data = data[:a.limit]

# ---------- 模型 ----------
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


def run(items, adapter, round_name):
    """用指定 adapter 跑一批题，返回 {i: row}"""
    model.set_adapter(adapter)
    torch.manual_seed(a.seed)
    got = {}
    for b0 in range(0, len(items), a.bs):
        chunk = items[b0:b0 + a.bs]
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
                                 repetition_penalty=1.0,
                                 pad_token_id=tok.pad_token_id)
        for j, item in enumerate(chunk):
            i = int(item.get("i"))
            code = clean(tok.decode(out[j][inlen:], skip_special_tokens=True))
            fp = os.path.join(sdir, "%s_%s_%s.zc" % (i, round_name, a.seed))
            io.open(fp, "w", encoding="utf-8", newline="\n").write(code)
            ok, ec, msg = diagnose(fp)
            got[i] = {"i": i, "组": item.get("组"), "层级": item.get("层级"),
                      "ok": ok, "码": ec, "消息": msg, "文件": fp,
                      "轮次": round_name}
        log("  %s %d/%d" % (round_name, min(b0 + a.bs, len(items)), len(items)))
    return got


t0 = time.time()
log("=== 第一轮 主路由 ===")
r1 = run(data, "main", "main")
fail = [by_i[i] for i in sorted(r1) if not r1[i]["ok"]]
log("第一轮通过 %d/%d，失败 %s" % (len(r1) - len(fail), len(r1), [i["i"] for i in fail]))

r2 = {}
if fail:
    log("=== 第二轮 次路由重试 %d 条 ===" % len(fail))
    r2 = run(fail, "alt", "alt")

merged = {}
rescued = []
for i, row in r1.items():
    if row["ok"]:
        merged[i] = row
    elif r2.get(i, {}).get("ok"):
        merged[i] = r2[i]
        rescued.append(i)
    else:
        merged[i] = r2.get(i, row)

from collections import Counter, defaultdict
ok_n = sum(1 for r in merged.values() if r["ok"])
by_lv, by_gp = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
for r in merged.values():
    by_lv[r["层级"]][1] += 1; by_gp[r["组"]][1] += 1
    if r["ok"]:
        by_lv[r["层级"]][0] += 1; by_gp[r["组"]][0] += 1
codes = Counter(r["码"] for r in merged.values() if not r["ok"])

rep = {"口径": "P3-EVAL-1.1-STRATA", "主路由": a.lora, "次路由": a.lora2,
       "温度": a.temp, "seed": a.seed, "num_predict": a.maxnew,
       "评测量": len(merged), "通过": ok_n,
       "通过率": round(100.0 * ok_n / len(merged), 1),
       "首轮通过": len(r1) - len(fail),
       "次路由救回": sorted(rescued), "救回数": len(rescued),
       "分层": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_lv.items())},
       "分组": {k: "%d/%d" % (v[0], v[1]) for k, v in sorted(by_gp.items())},
       "失败码": dict(codes.most_common()),
       "仍失败": sorted([i for i, r in merged.items() if not r["ok"]]),
       "明细": [{k: r[k] for k in ("i", "组", "层级", "ok", "码", "轮次")}
                for r in sorted(merged.values(), key=lambda x: x["i"])]}
out = os.path.join(DATA_ROOT, "级联_%s.json" % a.tag)
json.dump(rep, io.open(out, "w", encoding="utf-8", newline="\n"),
          ensure_ascii=False, indent=1)
log("级联通过 %d/%d = %.1f%%（主路由 %d，次路由救回 %d 条 %s）用时 %.1f 分钟" % (
    ok_n, len(merged), rep["通过率"], rep["首轮通过"], len(rescued),
    sorted(rescued), (time.time() - t0) / 60))
log("分层 %s | 仍失败 %s" % (rep["分层"], rep["仍失败"]))
log("报告 %s" % out)
