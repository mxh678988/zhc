# -*- coding: utf-8 -*-
"""ZHC P3 · STRATA 分层推理模块（口径 P3-EVAL-1.1-STRATA / 推理侧落地）

设计依据（Training Strata：局部廉价判据决定样本下一跳，而非全局统一算力）：
    S0 主路由 → S1 次路由 → S2 多采样，逐级升级，命中即停。
    升级判据由调用方注入（ZHC 场景即 zhc.py --诊断 的 ok 字段），不含答案。

实测增益（评测集 100 条，见 级联_S0S1S2_sft_v13_v15.json）：
    v13 直跑 90.0% → 三级级联 97.0%（L1 40/40、L2 43/45、L3 14/15）

用法（编程）：
    from importlib import import_module
    mod = import_module("本地分层推理_1.0")          # 文件放在 智能\ 下
    eng = mod.分层推理()
    code, 记录 = eng.生成并升级(需求="写一个求和程序", 诊断=my_diagnose)

用法（命令行自测）：
    python 本地分层推理_1.0.py --需求 "写一个从1加到100的程序"
    python 本地分层推理_1.0.py --eval集 --only-ids 18,38,63,76,78,99

依赖：venv-train（torch 2.5.1 / transformers 4.46.3 / peft 0.13.2），4bit NF4，显存约 2.1 GB。
注意：智能体主程序当前跑在 D:\DevEnv\Python311（无 torch），故本模块作为独立推理后端提供，
未改动 zhc智能体.py 的默认链路。
"""
import os, sys, re, io, json, time, argparse, subprocess

os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
# 分配器策略（实测 2026-12-25 / RTX 3060，多批次）：expandable_segments 使模型加载
# 38.6s→16.5~19.5s、prefill 5.55s→1.39~1.57s，decode 持平；旧值 max_split_size_mb:128
# 会加剧小张量高频申请的碎片化，已弃用。
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

ZHC = r"D:\DevEnv\zhc"
BASE = r"D:\DevEnv\models\Qwen2.5-Coder-3B-Instruct-fresh"
LORA_MAIN = os.path.join(ZHC, "方案", "训练产物", "lora_coder3b_v13")
LORA_ALT = os.path.join(ZHC, "方案", "训练产物", "lora_coder3b_v15")
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")

# 路由序列：(adapter, seed)。前两跳对应 S0/S1 权重升级，其后为 S2 采样升级。
ROUTES = [("main", 42), ("alt", 42), ("main", 7), ("alt", 7), ("main", 13), ("alt", 13)]


def 语法摘要():
    s = io.open(os.path.join(ZHC, "智能", "zhc智能体.py"), encoding="utf-8").read()
    m = re.search(r'SYNTAX_BRIEF\s*=\s*("""|\'\'\')(.*?)\1', s, re.S)
    return m.group(2)


def 清洗代码(t):
    t = t.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = re.sub(r"\n```\s*$", "", t)
    return t.strip() + "\n"


def 编译诊断(代码或路径, 临时目录=None):
    """落地临时文件后调用 zhc.py --诊断，返回 (ok, 码)。判据与评测口径一致。"""
    p = 代码或路径
    if not os.path.isfile(p):
        d = 临时目录 or os.environ.get("TEMP") or "."
        p = os.path.join(d, "_zhc_probe_%d.zc" % int(time.time() * 1000))
        io.open(p, "w", encoding="utf-8", newline="\n").write(代码或路径)
    try:
        r = subprocess.run([sys.executable, "zhc.py", p, "--诊断"], cwd=ZHC,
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


class 分层推理:
    def __init__(self, 基座=BASE, 主路由=LORA_MAIN, 次路由=LORA_ALT, 设备="cuda"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        from peft import PeftModel
        self._torch = torch
        self.系统 = 语法摘要()
        bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                 bnb_4bit_use_double_quant=True,
                                 bnb_4bit_compute_dtype=torch.float16)
        self.tok = AutoTokenizer.from_pretrained(基座, trust_remote_code=True, use_fast=True)
        if self.tok.pad_token_id is None:
            self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        self.model = AutoModelForCausalLM.from_pretrained(
            基座, quantization_config=bnb, device_map={"": 0 if 设备 == "cuda" else "cpu"},
            trust_remote_code=True)
        self.model = PeftModel.from_pretrained(self.model, 主路由, adapter_name="main")
        self.可用路由 = ["main"]
        if 次路由 and os.path.isdir(次路由):
            self.model.load_adapter(次路由, adapter_name="alt")
            self.可用路由.append("alt")
        self.model.eval()
        self.上次需求 = None
        self.跳数 = 0

    def 生成(self, 需求, 路由=None, 轮次=None, 温度=0.2, 最长=1200):
        """单跳生成。路由=(adapter, seed)；轮次给定时按 ROUTES 自动取该跳。"""
        if 路由 is None:
            路由 = ROUTES[(轮次 or 0) % len(ROUTES)]
        adapter, seed = 路由
        if adapter not in self.可用路由:
            adapter = self.可用路由[0]
        self.model.set_adapter(adapter)
        self._torch.manual_seed(seed)
        msgs = [{"role": "system", "content": self.系统},
                {"role": "user", "content": 需求}]
        t = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = self.tok([t], return_tensors="pt").to(self.model.device)
        with self._torch.no_grad():
            out = self.model.generate(**enc, max_new_tokens=最长, do_sample=True,
                                      temperature=温度, top_p=1.0, top_k=0,
                                      repetition_penalty=1.0,
                                      pad_token_id=self.tok.pad_token_id)
        return 清洗代码(self.tok.decode(out[0][enc["input_ids"].shape[1]:],
                                    skip_special_tokens=True))

    def 生成并升级(self, 需求, 诊断=None, 最多=6, 温度=0.2, 最长=1200, 日志=None):
        """分层升级：逐跳生成并用诊断判据决定是否继续升级，命中即停。

        返回 (代码, 记录)。记录含每跳 adapter/seed/诊断结果，便于事后归因。
        """
        诊断 = 诊断 or 编译诊断
        记录 = []
        for 第 in range(min(最多, len(ROUTES))):
            码 = self.生成(需求, 轮次=第, 温度=温度, 最长=最长)
            ok, 错 = 诊断(码)
            记录.append({"跳": 第 + 1, "路由": list(ROUTES[第]), "ok": ok, "码": 错})
            if 日志:
                日志("  跳%d %s/seed%d -> %s" % (第 + 1, ROUTES[第][0], ROUTES[第][1],
                                                "OK" if ok else 错))
            if ok:
                return 码, 记录
        return 码, 记录


def _自测(args):
    数据 = json.load(io.open(EVALSET, encoding="utf-8"))
    if isinstance(数据, dict):
        数据 = 数据.get("样本") or list(数据.values())
    按号 = {int(x.get("i")): x for x in 数据}
    if args.only_ids.strip():
        题 = [按号[int(x)] for x in args.only_ids.split(",") if x.strip()]
    elif args.需求:
        题 = [{"i": 0, "需求": args.需求, "组": "自测", "层级": "-"}]
    else:
        题 = 数据[:args.limit]

    def log(m):
        print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)

    log("加载分层推理 ...")
    eng = 分层推理()
    log("就绪 | 路由 %s" % eng.可用路由)
    过 = 0
    for n, it in enumerate(题, 1):
        码, 记录 = eng.生成并升级(it["需求"], 日志=lambda m: log("[%d]%s" % (n, m)))
        ok = 记录[-1]["ok"]
        过 += 1 if ok else 0
        log("[%d/%d] 题%s 层级%s %s 用 %d 跳" % (
            n, len(题), it.get("i"), it.get("层级"), "通过" if ok else "失败",
            len(记录)))
    log("=== %d/%d = %.1f%%" % (过, len(题), 100.0 * 过 / max(1, len(题))))
    if args.需求:
        print("\n--- 生成结果 ---\n" + 码)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--需求", default="")
    ap.add_argument("--eval集", action="store_true")
    ap.add_argument("--only-ids", default="")
    ap.add_argument("--limit", type=int, default=5)
    sys.exit(_自测(ap.parse_args()))
