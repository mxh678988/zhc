# -*- coding: utf-8 -*-
"""把 P3 LoRA adapter 合并进基座，产出完整权重目录（供 ollama 装载 / 直接推理）。

ollama 0.40+ 已移除 ADAPTER 指令支持，故产品侧部署须走"合并后整模型"路线。

用法：
  python 合并LoRA_1.0.py --lora 方案\训练产物\lora_coder3b_v13 --tag v13
"""
import os, sys, json, io, time, argparse
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

ZHC = r"D:\DevEnv\zhc"
BASE = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"

ap = argparse.ArgumentParser()
ap.add_argument("--lora", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--out", default="")
ap.add_argument("--device", default="cuda")
a = ap.parse_args()


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


out = a.out or os.path.join(ZHC, "方案", "训练产物", "merged_%s" % a.tag)
lora = os.path.join(ZHC, a.lora)
log("基座 %s" % BASE)
log("适配器 %s" % lora)
log("输出 %s" % out)

t0 = time.time()
log("加载基座 fp16 ...")
base = AutoModelForCausalLM.from_pretrained(
    BASE, torch_dtype=torch.float16, device_map=a.device, trust_remote_code=True)
log("叠加 LoRA ...")
m = PeftModel.from_pretrained(base, lora)
log("合并权重 ...")
m = m.merge_and_unload()
m.eval()
os.makedirs(out, exist_ok=True)
log("保存 ...")
m.save_pretrained(out, safe_serialization=True, max_shard_size="4GB")
tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True)
tok.save_pretrained(out)
n = sum(p.numel() for p in m.parameters())
rep = {"源适配器": lora, "基座": BASE, "输出": out, "参数量": n,
       "精度": "float16", "用时秒": int(time.time() - t0)}
json.dump(rep, io.open(os.path.join(out, "_merge_report.json"), "w",
                       encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
size = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)
           if f.endswith(".safetensors"))
log("完成 %.1f 分钟 | 参数量 %.2f B | safetensors %.2f GB" % (
    (time.time() - t0) / 60, n / 1e9, size / 2**30))
