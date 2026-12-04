# -*- coding: utf-8 -*-
"""ZHC P3 · HF 栈一次编译通过率评测（口径 P3-HF-1.0）

用途：与 ollama 侧 `基线_L1.py` 逐项同口径（温度 0.2 / seed 42 / num_predict 1200 /
      评测集_100条_1.0 / SYNTAX_BRIEF / 判定 --诊断 ok=true），仅把「生成器」换成
      transformers 本地直推，从而做到：
        1) 量化核查：基座 fp16 直推 vs ollama q4_K_M，量化损失可量化（风险清单第 2 项）；
        2) 归因干净：同一推理栈下「基座」与「基座+LoRA」对比，S3 的 +pp 可归给微调。

两种提示形态（P3 关键）：
  raw  = brief + 需求 + 只输出代码     —— 对齐 ollama /api/generate 的裸提示
  chat = system(brief+只输出代码) / user(需求) —— 对齐 SFT 训练时的 chat template
  微调会见过 chat 形态，故 chat 档才是 S3 的公平对照；raw 档用于量化核查。

用法:
  python 评测_P3_hf.py --模式 raw  --tag hf3b_raw
  python 评测_P3_hf.py --模式 chat --tag hf3b_chat
  python 评测_P3_hf.py --模式 chat --适配器 方案/训练产物/lora_coder3b_v1 --tag lora_v1_chat
  python 评测_P3_hf.py --模式 raw --limit 5 --tag smoke    冒烟
"""
import os
import sys
import json
import time
import re
import subprocess

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMP = os.path.join(ZHC, "zhc.py")
AGENT = os.path.join(ZHC, "智能", "zhc智能体.py")
集默认 = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
数据目录 = os.path.join(ZHC, "方案", "基线数据")
基座默认 = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct"

温度, seed, num_predict = 0.2, 42, 1200


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel

    模式 = _arg("--模式", "chat")
    基座 = _arg("--基座", 基座默认)
    适配器 = _arg("--适配器")
    tag = _arg("--tag", "hf3b_%s" % 模式)
    limit = int(_arg("--limit", 0))
    out = os.path.join(数据目录, "基线_L1_%s.json" % tag)
    样本目录 = os.path.join(数据目录, "样本_%s" % tag)
    os.makedirs(数据目录, exist_ok=True)
    os.makedirs(样本目录, exist_ok=True)

    s = open(AGENT, encoding="utf-8").read()
    brief = re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S).group(2)
    集 = json.load(open(集默认, encoding="utf-8"))["样本"]

    print("加载 %s%s | %s" % (基座, (" + LoRA " + os.path.basename(适配器)) if 适配器 else "",
          torch.cuda.get_device_name(0)), flush=True)
    tok = AutoTokenizer.from_pretrained(基座, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(基座, torch_dtype=torch.float16,
                                                 device_map={"": 0}, trust_remote_code=True)
    if 适配器:
        model = PeftModel.from_pretrained(model, 适配器)
    model.eval()

    def 组提示(需求):
        if 模式 == "raw":
            return brief + "\n\n需求：" + 需求 + "\n\n只输出代码。"
        msgs = [{"role": "system", "content": brief + "\n\n只输出代码。"},
                {"role": "user", "content": "需求：" + 需求}]
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    def 生成(需求):
        torch.manual_seed(seed)
        ids = tok(组提示(需求), return_tensors="pt").to(model.device)
        with torch.no_grad():
            o = model.generate(**ids, max_new_tokens=num_predict, do_sample=True,
                               temperature=温度, top_p=0.9, top_k=40,
                               pad_token_id=tok.pad_token_id, repetition_penalty=1.1)
        return tok.decode(o[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)

    def 清洗(t):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", (t or "").strip())
        t = re.sub(r"\s*```$", "", t)
        return t.strip() + "\n"

    def 诊断(路径):
        r = subprocess.run([sys.executable, COMP, 路径, "--诊断"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180, cwd=ZHC)
        for line in reversed((r.stdout or "").strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    j = json.loads(line)
                    return bool(j.get("ok")), j
                except Exception:
                    pass
        return False, {"ok": False, "码": None, "消息": (r.stderr or r.stdout or "")[:200]}

    口径 = {"口径版本": "P3-HF-1.0", "生成器": "transformers fp16 本地直推",
            "基座": 基座, "适配器": 适配器, "提示形态": 模式, "温度": 温度, "seed": seed,
            "num_predict": num_predict, "top_p": 0.9, "top_k": 40, "repetition_penalty": 1.1,
            "评测集": os.path.basename(集默认), "判定": "--诊断 ok=true"}
    D = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {"口径": 口径, "结果": {}}
    D["口径"] = 口径

    n, t0 = 0, time.time()
    for smp in 集:
        i = str(smp["i"])
        if i in D["结果"]:
            continue
        if limit and n >= limit:
            break
        t1 = time.time()
        码 = 清洗(生成(smp["需求"]))
        f = os.path.join(样本目录, "%s_%d.zc" % (i, seed))
        open(f, "w", encoding="utf-8", newline="\n").write(码)
        ok, j = 诊断(f)
        D["结果"][i] = {"组": smp["组"], "层级": smp["层级"], "需求": smp["需求"], "ok": ok,
                        "码": j.get("码"), "行": j.get("行"), "列": j.get("列"),
                        "消息": str(j.get("消息", ""))[:200], "耗时": round(time.time() - t1, 1)}
        json.dump(D, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        n += 1
        print("[%d/%d] %s %s %s (%.1fs)" % (len(D["结果"]), len(集), i, "通过" if ok else "失败",
              j.get("码") or "-", time.time() - t1), flush=True)

    总 = len(D["结果"])
    过 = sum(1 for v in D["结果"].values() if v["ok"])
    耗时 = time.time() - t0
    print("tag=%s 模式=%s 累计 %d/%d 通过 = %.1f%%  耗时 %.1f min  输出: %s" %
          (tag, 模式, 过, 总, 过 * 100.0 / max(总, 1), 耗时 / 60, out), flush=True)


if __name__ == "__main__":
    main()
