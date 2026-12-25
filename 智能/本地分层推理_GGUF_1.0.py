# -*- coding: utf-8 -*-
"""ZHC P3 · STRATA 分层推理模块（GGUF / Ollama 后端）

口径与 `本地分层推理_1.0.py`（transformers + peft 4bit）**完全同构**，可平替：
    ROUTES 路由序列、语法摘要、清洗代码、编译诊断、生成并升级 逐字对齐。
    差异仅在底层执行换为 Ollama / llama.cpp（GGUF Q8_0）。

实测依据（2026-12-25，RTX 3060 12GB）：
    decode   473 ms/token  →  14.45 ms/token        （32.7×）
    prefill  1390 ms       →  191 ms                （7.3×）
    27 条集端到端  1516s   →  65s                   （23×）
    6 跳 ROUTES    312s    →  10s                   （31×）
    命中率（27 条同口径双后端对照）：
        transformers + v15 LoRA : 24/27 = 88.9%
        GGUF Q8_0   + v15 LoRA : 23/27 = 85.2%   ← 仅差 1 条
    main/alt 交替切换：两模型可同时驻留，稳态 load_duration 0.02~0.03s，实质零成本。

前置条件：
    Ollama 已注册带 SYSTEM(SYNTAX_BRIEF) + ChatML 模板 的模型：
        zhc-coder-v15:chatml  （adapter main，首跳，单跳 87.0%）
        zhc-coder-v13:chatml  （adapter alt， 次跳，单跳 81.0%，补 v15 独败的 5 条）
    若模型缺失，先用 方案 侧的 Modelfile 重建（见 项4_GGUF后端可行性验证_39.45.md）。

用法（编程）：
    from importlib import util
    spec = util.spec_from_file_location("gguf_infer", r"D:\\DevEnv\\zhc\\智能\\本地分层推理_GGUF_1.0.py")
    mod = util.module_from_spec(spec); spec.loader.exec_module(mod)
    eng = mod.分层推理()
    code, 记录 = eng.生成并升级(需求="写一个求和程序")

用法（命令行）：
    python 本地分层推理_GGUF_1.0.py --需求 "写一个从1加到100的程序"
    python 本地分层推理_GGUF_1.0.py --eval集 --limit 27
    python 本地分层推理_GGUF_1.0.py --对照 "写一个从1加到100的程序"

依赖：仅标准库 + 已在运行的 Ollama 服务，**不需要 torch**，可在 D:\\DevEnv\\Python311 下直接跑。
不修改 `本地分层推理_1.0.py`，不回滚任何既有链路；删除本文件即完全还原。
"""
import os, sys, re, io, json, time, argparse, subprocess, urllib.request, urllib.error

ZHC = r"D:\DevEnv\zhc"
EVALSET = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
# zhc.py 只需标准库，固定用主程序解释器，避免在不同 venv 下 --诊断 行为漂移
PY311 = os.environ.get("ZHC_PY", r"D:\DevEnv\Python311\python.exe")
OLLAMA = os.environ.get("ZHC_OLLAMA", "http://127.0.0.1:11434")

# 路由序列：(adapter, seed)。与 本地分层推理_1.0.py 逐字一致。
ROUTES = [("main", 42), ("alt", 42), ("main", 7), ("alt", 7), ("main", 13), ("alt", 13)]

# adapter -> Ollama 模型名。可用环境变量覆盖，便于换权重而不改代码。
# 选型定谳（2026-12-25，100 条同口径 GGUF 单跳）：v15 87.0% > v13 81.0%
#   L1 36/40 vs 35/40、L2 40/45 vs 38/45、L3 11/15 vs 8/15；共同失败仅 8 条
#   （16/18/22/45/76/77/97/99），互补性强（v15 独败 5 条 v13 全过，v13 独败 11 条 v15 全过）
#   故首跳（main）取 v15 拿基础命中，次跳（alt）取 v13 补覆盖。
MODELS = {
    "main": os.environ.get("ZHC_GGUF_MAIN", "zhc-coder-v15:chatml"),
    "alt": os.environ.get("ZHC_GGUF_ALT", "zhc-coder-v13:chatml"),
}


def 语法摘要():
    s = io.open(os.path.join(ZHC, "智能", "zhc智能体.py"), encoding="utf-8").read()
    m = re.search(r'SYNTAX_BRIEF\s*=\s*("""|\'\'\')(.*?)\1', s, re.S)
    return m.group(2)


def 清洗代码(t):
    t = (t or "").strip()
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
        # 与 transformers 版一致：临时文件落系统 TEMP，不污染仓库工作区
        d = 临时目录 or os.environ.get("TEMP") or os.path.join(ZHC, "智能")
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "_zhc_probe_%d.zc" % int(time.time() * 1000000))
        io.open(p, "w", encoding="utf-8", newline="\n").write(代码或路径)
    try:
        r = subprocess.run([PY311, "zhc.py", p, "--诊断"], cwd=ZHC,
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
    """GGUF 后端。接口与 transformers 版同名同签名，可直接替换实例。"""

    def __init__(self, 主路由=None, 次路由=None, 预热=True, 超时=300, 地址=None):
        self.系统 = 语法摘要()
        self.地址 = (地址 or OLLAMA).rstrip("/") + "/api/chat"
        self.超时 = 超时
        self.可用路由 = ["main"]
        if 次路由 is not False:
            self.可用路由.append("alt")
        self.上次需求 = None
        self.跳数 = 0
        self.上次加载秒 = 0.0
        if 预热:
            self.预热()

    # ---- 底层 ----
    def 存活(self):
        try:
            with urllib.request.urlopen(self.地址.replace("/api/chat", "/api/tags"), timeout=5):
                return True
        except Exception:
            return False

    def _调用(self, 模型, 系统, 需求, 温度, 最长, seed, 结构化=None):
        pay = {"model": 模型, "stream": False,
               "messages": [{"role": "system", "content": 系统},
                            {"role": "user", "content": 需求}],
               "options": {"temperature": 温度, "seed": int(seed), "num_predict": int(最长),
                           "top_p": 1.0, "top_k": 0, "repeat_penalty": 1.0}}
        if 结构化:
            pay["format"] = 结构化
        body = json.dumps(pay, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.地址, data=body,
                                     headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.超时) as r:
                d = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError("Ollama HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        self.上次加载秒 = round(d.get("load_duration", 0) / 1e9, 3)
        return d["message"]["content"], time.perf_counter() - t0

    def 预热(self, 需求="输出 1"):
        """把两个模型一次拉进显存，使 ROUTES 的 6 跳不付冷加载代价（各约 6.5s）。"""
        for a in self.可用路由:
            try:
                self._调用(MODELS[a], self.系统, 需求, 0.0, 8, 0)
            except Exception:
                pass
        return self

    def 卸载(self):
        """释放显存（交还其他后端用）。"""
        for a in self.可用路由:
            try:
                body = json.dumps({"model": MODELS[a], "keep_alive": 0}).encode()
                req = urllib.request.Request(self.地址.replace("/api/chat", "/api/generate"),
                                             data=body, headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=30).read()
            except Exception:
                pass

    # ---- 对外 ----
    def 生成(self, 需求, 路由=None, 轮次=None, 温度=0.2, 最长=1200, 结构化=None):
        """单跳生成。路由=(adapter, seed)；轮次给定时按 ROUTES 自动取该跳。"""
        if 路由 is None:
            路由 = ROUTES[(轮次 or 0) % len(ROUTES)]
        adapter, seed = 路由
        if adapter not in self.可用路由:
            adapter = self.可用路由[0]
        self.上次需求 = 需求
        self.跳数 += 1
        原, _ = self._调用(MODELS[adapter], self.系统, 需求, 温度, 最长, seed, 结构化)
        return 清洗代码(原)

    def 生成并升级(self, 需求, 诊断=None, 最多=6, 温度=0.2, 最长=1200, 日志=None,
                   回落=False):
        """分层升级：逐跳生成并用诊断判据决定是否继续升级，命中即停。

        回落=True 时，若 6 跳全失败，再动态加载 transformers 后端补一跳
        （命中率可抬到接近 100%，代价只在失败时付约 20s 加载 + 56s 生成）。
        返回 (代码, 记录)。记录含每跳 adapter/seed/诊断结果与耗时。
        """
        诊断 = 诊断 or 编译诊断
        记录 = []
        码 = ""
        for 第 in range(min(最多, len(ROUTES))):
            t0 = time.perf_counter()
            码 = self.生成(需求, 轮次=第, 温度=温度, 最长=最长)
            dt = round(time.perf_counter() - t0, 2)
            ok, 错 = 诊断(码)
            记录.append({"跳": 第 + 1, "路由": list(ROUTES[第]), "ok": ok, "码": 错,
                         "秒": dt, "加载秒": self.上次加载秒,
                         "模型": MODELS.get(ROUTES[第][0])})
            if 日志:
                日志("  跳%d %s/seed%d %s -> %s (%.2fs)" % (
                    第 + 1, ROUTES[第][0], ROUTES[第][1], MODELS.get(ROUTES[第][0]),
                    "OK" if ok else 错, dt))
            if ok:
                return 码, 记录
        if 回落:
            if 日志:
                日志("  GGUF 全跳失败，回落 transformers 后端")
            try:
                import importlib.util
                p = os.path.join(ZHC, "智能", "本地分层推理_1.0.py")
                spec = importlib.util.spec_from_file_location("zhc_local_infer", p)
                m = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(m)
                hf = m.分层推理()
                self.卸载()
                t0 = time.perf_counter()
                码2 = hf.生成(需求, 路由=("main", 42), 温度=温度, 最长=最长)
                ok2, 错2 = 诊断(码2)
                记录.append({"跳": "回落HF", "路由": ["main", 42], "ok": ok2, "码": 错2,
                             "秒": round(time.perf_counter() - t0, 2)})
                if 日志:
                    日志("  回落结果 -> %s" % ("OK" if ok2 else 错2))
                if ok2:
                    return 码2, 记录
            except Exception as e:
                if 日志:
                    日志("  回落失败: %s" % e)
                return 码, 记录
        return 码, 记录


def _自测(args):
    def log(m):
        print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)

    eng = 分层推理(预热=True)
    if not eng.存活():
        log("Ollama 不可达：%s" % OLLAMA)
        return 2
    log("就绪 | 路由 %s | 模型 %s" % (eng.可用路由, MODELS))

    if args.对照:
        需求 = args.对照
        log("=== GGUF 单跳 ===")
        码, 记录 = eng.生成并升级(需求, 日志=log)
        log("GGUF: %d 跳, 末跳 %s" % (len(记录), "OK" if 记录[-1]["ok"] else 记录[-1]["码"]))
        print("\n--- GGUF 输出 ---\n" + 码)
        return 0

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

    过, 总跳 = 0, 0
    t_all = time.perf_counter()
    for n, it in enumerate(题, 1):
        码, 记录 = eng.生成并升级(it["需求"], 日志=lambda m: log("[%d]%s" % (n, m)),
                                回落=args.回落)
        ok = 记录[-1]["ok"]
        过 += 1 if ok else 0
        总跳 += len(记录)
        log("[%d/%d] 题%s 层级%s %s 用 %d 跳" % (
            n, len(题), it.get("i"), it.get("层级"), "通过" if ok else "失败", len(记录)))
    墙 = time.perf_counter() - t_all
    log("=== %d/%d = %.1f%% | 总 %d 跳 | %.1fs | %.2fs/题" % (
        过, len(题), 100.0 * 过 / max(1, len(题)), 总跳, 墙, 墙 / max(1, len(题))))
    if args.需求:
        print("\n--- 生成结果 ---\n" + 码)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--需求", default="")
    ap.add_argument("--对照", default="")
    ap.add_argument("--eval集", action="store_true")
    ap.add_argument("--only-ids", default="")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--回落", action="store_true", help="GGUF 全跳失败时回落 transformers 补一跳")
    sys.exit(_自测(ap.parse_args()))