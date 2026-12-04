# -*- coding: utf-8 -*-
"""ZHC P3 · QLoRA 微调（口径 P3-QLORA-1.0）

基座: Qwen2.5-Coder-3B-Instruct（本地 D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct）
数据: 方案/语料/sft_train.jsonl (2709) / sft_val.jsonl (301)，均由 语料转SFT_P3.py 产出
方案: 4bit NF4 + double quant（compute fp16）+ LoRA r=16/alpha=32/dropout=0.05
      目标模块 q,k,v,o,gate,up,down_proj；max_seq_len 1024（语料代码最大 237 字符）
      per_device_batch=1 / grad_accum=8 / lr=2e-4 / cosine / warmup 3% / epochs=3

纪律（P3 落地方案红线）: 不改 zhc.py、不改 SYNTAX_BRIEF、不改评测集；
                          本脚本只产出 LoRA 适配器，不合并权重（合并由 合并导出_P3.py 负责）。

用法:
  python 训练QLoRA_P3.py --dry                 冒烟：加载模型 + 训练 3 步
  python 训练QLoRA_P3.py                       全量训练（3 epoch）
  python 训练QLoRA_P3.py --epochs 1 --tag v1a  指定轮次与产物 tag
"""
import os
import sys
import json
import time
import argparse

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
基座默认 = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"
语料目录 = os.path.join(ZHC, "方案", "语料")
产物根 = os.path.join(ZHC, "方案", "训练产物")

os.environ.setdefault("WANDB_DISABLED", "true")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--基座", default=基座默认)
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--seq", type=int, default=1792)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from peft import LoraConfig, prepare_model_for_kbit_training
    from trl import SFTTrainer, SFTConfig
    from datasets import load_dataset

    print("torch %s | cuda %s | %s" % (torch.__version__, torch.cuda.is_available(),
          torch.cuda.get_device_name(0) if torch.cuda.is_available() else "-"), flush=True)

    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                             bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)

    tok = AutoTokenizer.from_pretrained(a.基座, trust_remote_code=True, use_fast=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    model = AutoModelForCausalLM.from_pretrained(a.基座, quantization_config=bnb,
                                                 device_map={"": 0}, trust_remote_code=True)
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
                      task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                                      "gate_proj", "up_proj", "down_proj"])

    tr = load_dataset("json", data_files=os.path.join(语料目录, "sft_train.jsonl"), split="train")
    va = load_dataset("json", data_files=os.path.join(语料目录, "sft_val.jsonl"), split="train")

    # messages → 单列 text（与推理侧同源 chat template，显式展开以规避 trl 版本差异）
    def 展开(rec):
        return {"text": tok.apply_chat_template(rec["messages"], tokenize=False,
                                                add_generation_prompt=False)}
    tr = tr.map(展开, remove_columns=list(tr.column_names))
    va = va.map(展开, remove_columns=list(va.column_names))
    print("train %d / val %d | 样本预览 %d 字" % (len(tr), len(va), len(tr[0]["text"])), flush=True)
    print("----\n%s\n----" % tr[0]["text"][:600], flush=True)

    输出 = os.path.join(产物根, "lora_coder3b_%s" % a.tag)
    os.makedirs(输出, exist_ok=True)

    kw = dict(output_dir=输出, per_device_train_batch_size=1, per_device_eval_batch_size=1,
              gradient_accumulation_steps=a.accum, learning_rate=a.lr, num_train_epochs=a.epochs,
              lr_scheduler_type="cosine", warmup_ratio=0.03, logging_steps=10,
              save_strategy="epoch", save_total_limit=1, fp16=True, optim="paged_adamw_8bit",
              gradient_checkpointing=True, report_to=[], max_seq_length=a.seq,
              dataset_text_field="text", packing=False, gradient_checkpointing_kwargs={"use_reentrant": False})
    try:
        cfg = SFTConfig(eval_strategy="no", **kw)
    except TypeError:
        cfg = SFTConfig(evaluation_strategy="epoch", **kw)

    trainer = SFTTrainer(model=model, args=cfg, train_dataset=tr, eval_dataset=va,
                         peft_config=lora, tokenizer=tok)

    # messages 列 → 单条 text（trl 0.12 的 SFTTrainer 也会自动处理，这里显式化避免版本差异）
    print("样本展开完成", flush=True)

    t0 = time.time()
    if a.dry:
        tr_small = trainer.train_dataset.select(range(min(16, len(trainer.train_dataset))))
        trainer.train_dataset = tr_small
        trainer.args.num_train_epochs = 1
        trainer.args.max_steps = 3
        trainer.train()
        print("DRY OK  步数 3  耗时 %.1fs" % (time.time() - t0), flush=True)
    else:
        r = trainer.train()
        print("训练完成  %.1f 分钟  最终 loss %s" % ((time.time() - t0) / 60,
              getattr(r, "training_loss", "NA")), flush=True)
        m = trainer.evaluate()
        print("验证集 perplexity: %s" % json.dumps({k: round(v, 4) for k, v in m.items()}, ensure_ascii=False), flush=True)
        json.dump({"口径": "P3-QLORA-1.0", "基座": a.基座, "epochs": a.epochs, "lr": a.lr,
                   "seq": a.seq, "accum": a.accum, "train": len(tr), "val": len(va),
                   "training_loss": getattr(r, "training_loss", None), "eval": m,
                   "适配器": 输出},
                  open(os.path.join(产物根, "训练报告_%s.json" % a.tag), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    trainer.save_model(输出)
    tok.save_pretrained(输出)
    sz = sum(os.path.getsize(os.path.join(输出, f)) for f in os.listdir(输出))
    print("适配器已保存 %s （%.1f MB）" % (输出, sz / 1048576), flush=True)


if __name__ == "__main__":
    main()
