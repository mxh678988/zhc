# -*- coding: utf-8 -*-
"""ZHC P3 · QLoRA 微调（纯 torch 训练循环，口径 P3-QLORA-1.1）

替代 trl SFTTrainer：显存与速度可控，避免 trainer 将显存压满导致的降速。
基座 Qwen2.5-Coder-3B-Instruct（-fresh 完整权重），4bit NF4 + LoRA r16。
数据 方案/语料/sft_train.jsonl；只产出 LoRA 适配器。

用法：
  python 训练QLoRA_P3v2.py --probe 30           速度探针（跑 30 个 micro-batch 即停）
  python 训练QLoRA_P3v2.py --epochs 1 --tag v1  全量 1 epoch
  可选 --no-ckpt / --seq / --accum / --lr / --limit
"""
import os, sys, json, time, math, argparse, random

os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "max_split_size_mb:128,garbage_collection_threshold:0.8")

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

BASE = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"
CORPUS = r"D:\DevEnv\zhc\方案\语料"
OUT_ROOT = r"D:\DevEnv\zhc\方案\训练产物"
REPORT = r"D:\DevEnv\zhc\方案\训练产物"

ap = argparse.ArgumentParser()
ap.add_argument("--epochs", type=float, default=1.0)
ap.add_argument("--seq", type=int, default=1792)
ap.add_argument("--accum", type=int, default=8)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--tag", default="v1")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--probe", type=int, default=0)
ap.add_argument("--no-ckpt", action="store_true")
ap.add_argument("--save-every", type=int, default=400)
ap.add_argument("--train", default="sft_train.jsonl")
ap.add_argument("--val", default="sft_val.jsonl")
a = ap.parse_args()

t_start = time.time()


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


torch.manual_seed(42)
random.seed(42)

tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True, use_fast=True)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
tok.padding_side = "right"

log("torch %s | cuda %s | %s" % (torch.__version__, torch.cuda.is_available(),
    torch.cuda.get_device_name(0) if torch.cuda.is_available() else "-"))

# ---------- 数据 ----------
def load_split(name, trunc):
    rows = []
    with open(os.path.join(CORPUS, name), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            t = tok.apply_chat_template(r["messages"], tokenize=False,
                                        add_generation_prompt=False)
            e = tok(t, truncation=True, max_length=trunc, return_attention_mask=True)
            ids = e["input_ids"]
            if len(ids) < 8:
                continue
            rows.append(ids)
    return rows


tr_ids = load_split(a.train, a.seq)
va_ids = load_split(a.val, a.seq)
if a.limit:
    tr_ids = tr_ids[:a.limit]
log("样本 train %d / val %d | 长度 P50=%d max=%d | seq 上限 %d" % (
    len(tr_ids), len(va_ids),
    sorted(len(x) for x in tr_ids)[len(tr_ids) // 2],
    max(len(x) for x in tr_ids), a.seq))

# ---------- 模型 ----------
bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                         bnb_4bit_use_double_quant=True,
                         bnb_4bit_compute_dtype=torch.float16)
ckpt = not a.no_ckpt
t0 = time.time()
model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=bnb,
                                             device_map={"": 0}, trust_remote_code=True)
model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=ckpt)
if ckpt:
    model.gradient_checkpointing_enable()
model = get_peft_model(model, LoraConfig(
    r=16, lora_alpha=32, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                    "gate_proj", "up_proj", "down_proj"]))
model.train()
params = [p for p in model.parameters() if p.requires_grad]
log("模型就绪 %.1fs | 可训参数 %.2f M | ckpt=%s | 显存 %.1f GB" % (
    time.time() - t0, sum(p.numel() for p in params) / 1e6, ckpt,
    torch.cuda.memory_allocated() / 2**30))

opt = torch.optim.AdamW(params, lr=a.lr, betas=(0.9, 0.999), weight_decay=0.0)
total_micro = int(len(tr_ids) * a.epochs)
total_step = max(1, total_micro // a.accum)
warm = max(1, int(total_step * 0.03))


def lr_at(step):
    if step < warm:
        return a.lr * (step + 1) / warm
    p = (step - warm) / max(1, total_step - warm)
    return 0.5 * a.lr * (1 + math.cos(math.pi * min(1.0, p)))


def batch_loss(ids_list, train=True):
    # R16：固定到 seq 上限，避免变长张量反复分配导致 caching allocator 碎片膨胀
    # （实测变长时 reserved 涨到 11.4 GB 并回退共享内存，单步 35 s；固定后回落）
    L = a.seq
    ids = torch.full((len(ids_list), L), tok.pad_token_id, dtype=torch.long)
    am = torch.zeros((len(ids_list), L), dtype=torch.long)
    for i, x in enumerate(ids_list):
        ids[i, :len(x)] = torch.tensor(x, dtype=torch.long)
        am[i, :len(x)] = 1
    ids, am = ids.to("cuda"), am.to("cuda")
    lab = ids.clone()
    lab[am == 0] = -100
    out = model(input_ids=ids, attention_mask=am, labels=lab)
    return out.loss


# ---------- 探针 ----------
if a.probe:
    idx = list(range(min(a.probe, len(tr_ids))))
    ts = []
    t_grp = time.time()  # R16b：计时起点必须落在累积组首 micro，否则只量到末尾单 micro
    for k, i in enumerate(idx):
        if (k % a.accum) == 0:
            torch.cuda.synchronize(); t_grp = time.time()
        loss = batch_loss([tr_ids[i]]) / a.accum
        loss.backward()
        if (k + 1) % a.accum == 0:
            torch.cuda.synchronize()
            ts.append(time.time() - t_grp)
            opt.step(); opt.zero_grad(set_to_none=True)
            log("probe micro %d | loss %.4f | 累积 %.2fs | 显存峰值 %.1f GB" % (
                k + 1, loss.item() * a.accum, ts[-1],
                torch.cuda.max_memory_allocated() / 2**30))
    if ts:
        avg = sum(ts) / len(ts)
        log("探针结论：每 optimizer step %.2fs → 全量 %.0f 条 × %.1f epoch ≈ %.2f 小时" % (
            avg, len(tr_ids), a.epochs, avg * total_step / 3600))
    sys.exit(0)

# ---------- 训练 ----------
out_dir = os.path.join(OUT_ROOT, "lora_coder3b_%s" % a.tag)
os.makedirs(out_dir, exist_ok=True)
step = 0
micro = 0
run = 0.0
t_epoch = time.time()
losses = []
for ep in range(int(math.ceil(a.epochs))):
    order = list(range(len(tr_ids)))
    random.shuffle(order)
    for i in order:
        loss = batch_loss([tr_ids[i]]) / a.accum
        loss.backward()
        run += loss.item()
        micro += 1
        if micro % a.accum == 0:
            for g in opt.param_groups:
                g["lr"] = lr_at(step)
            torch.cuda.synchronize()
            opt.step(); opt.zero_grad(set_to_none=True)
            step += 1
            losses.append(run / a.accum)
            if step % 5 == 0:
                log("ep%d step %d/%d | loss %.4f | %.1f s/step | 累计 %.2f h | 显存 %.1f GB" % (
                    ep + 1, step, total_step, run / a.accum,
                    (time.time() - t_epoch) / max(1, step - (0 if ep == 0 else 0)),
                    (time.time() - t_start) / 3600,
                    torch.cuda.max_memory_allocated() / 2**30))
            run = 0.0
            if step % 200 == 0:  # R17：固定长度后碎片已消失，20 步频次属多余开销，降为兜底
                torch.cuda.empty_cache()
            if a.save_every and step % a.save_every == 0:
                model.save_pretrained(out_dir)
                log("中途保存 step %d" % step)

model.save_pretrained(out_dir)
tok.save_pretrained(out_dir)


def eval_loss():
    model.eval()
    tot, n = 0.0, 0
    with torch.no_grad():
        for x in va_ids:
            tot += batch_loss([x]).item(); n += 1
    model.train()
    return tot / max(1, n)


ev = eval_loss()
rep = {"口径": "P3-QLORA-1.1", "基座": BASE, "epochs": a.epochs, "lr": a.lr,
       "seq": a.seq, "accum": a.accum, "ckpt": ckpt,
       "train": len(tr_ids), "val": len(va_ids), "steps": step,
       "first5_loss": [round(x, 4) for x in losses[:5]],
       "last5_loss": [round(x, 4) for x in losses[-5:]],
       "train_loss_mean_last50": round(sum(losses[-50:]) / max(1, len(losses[-50:])), 4),
       "eval_loss": round(ev, 4), "hours": round((time.time() - t_start) / 3600, 2),
       "适配器": out_dir}
os.makedirs(REPORT, exist_ok=True)
with open(os.path.join(REPORT, "训练报告_%s.json" % a.tag), "w", encoding="utf-8") as f:
    json.dump(rep, f, ensure_ascii=False, indent=2)
mb = sum(os.path.getsize(os.path.join(out_dir, x)) for x in os.listdir(out_dir)) / 2**20
log("完成 %s | eval_loss %.4f | 耗时 %.2f h | 适配器 %.1f MB" % (
    out_dir, ev, (time.time() - t_start) / 3600, mb))
