# -*- coding: utf-8 -*-
"""ZHC 第 3 级门禁 · 候选筛选（pass@N）评测工具（正式资产）

口径版本: P3-CANDIDATE-1.0（2026-11-16 立）
依据: 方案/可行性评估与路线图.md §3.2 路线 C「生成 N 候选 → 编译筛选 → 取首个通过者」

与 BASELINE-L1-1.0 的关系（必须分清，不可混比）:
  · 一次通过率 pass@1  = 只取第 1 个候选，口径与 BASELINE-L1-1.0 完全一致（seed=42），用于交叉校验。
  · 筛选后通过率 pass@N = 前 N 个候选中任一通过即记通过（算力换正确率，属第 3 级门禁指标）。

冻结口径:
  模型 qwen2.5:3b / 温度 0.2 / num_predict 1200 / 提示词取自 智能/zhc智能体.py·SYNTAX_BRIEF
  候选 k (0-based) 的 seed = 42 + k，其余参数与 1.0 完全一致。
  判定: python zhc.py <样本> --诊断，最后一行 JSON ok == true。
  评测集: 方案/评测集_100条_1.0.json（100 条，L1:40/L2:45/L3:15）

用法:
  python 方案/工具/候选筛选_P3.py --n 5             全量 100 条 × 5 候选，断点续跑
  python 方案/工具/候选筛选_P3.py --n 5 --limit 10  冒烟
  输出: 方案/基线数据/候选筛选_P3_n{N}.json
"""
import os
import sys
import json
import time
import re
import subprocess
import urllib.request

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMP = os.path.join(ZHC, "zhc.py")
AGENT = os.path.join(ZHC, "智能", "zhc智能体.py")
集默认 = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
数据目录 = os.path.join(ZHC, "方案", "基线数据")
EP = "http://127.0.0.1:11434"

口径 = {
    "口径版本": "P3-CANDIDATE-1.0",
    "模型": "qwen2.5:3b",
    "温度": 0.2,
    "seed基": 42,
    "num_predict": 1200,
    "评测集": "评测集_100条_1.0.json",
    "提示词来源": "智能/zhc智能体.py · SYNTAX_BRIEF",
    "判定": "--诊断 ok=true",
    "参照基线": "BASELINE-L1-1.0 = 30.0% (30/100)",
}


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    N = int(_arg("--n", 5))
    limit = int(_arg("--limit", 0))
    model = _arg("--model", 口径["模型"])
    集路径 = _arg("--set", 集默认)
    out = os.path.join(数据目录, "候选筛选_P3_n%d.json" % N)
    样本目录 = os.path.join(数据目录, "样本_P3_n%d" % N)
    os.makedirs(数据目录, exist_ok=True)
    os.makedirs(样本目录, exist_ok=True)

    集 = json.load(open(集路径, encoding="utf-8"))["样本"]
    s = open(AGENT, encoding="utf-8").read()
    brief = re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S).group(2)

    D = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {"口径": dict(口径, 候选数=N), "结果": {}}
    if "结果" not in D:
        D = {"口径": dict(口径, 候选数=N), "结果": D}

    def 生成(需求, seed):
        body = json.dumps({"model": model,
                           "prompt": brief + "\n\n需求：" + 需求 + "\n\n只输出代码。",
                           "stream": False,
                           "options": {"temperature": 口径["温度"],
                                       "num_predict": 口径["num_predict"],
                                       "seed": seed}}).encode()
        req = urllib.request.Request(EP + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1800) as r:
            return json.load(r)["response"]

    def 清洗(t):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", (t or "").strip())
        t = re.sub(r"\s*```$", "", t)
        return t.strip() + "\n"

    def 诊断(路径):
        try:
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
        except Exception as e:
            return False, {"ok": False, "码": None, "消息": str(e)[:120]}

    n, t0 = 0, time.time()
    for it in 集:
        i = str(it["i"])
        if i in D["结果"]:
            continue
        if limit and n >= limit:
            break
        t1 = time.time()
        记录 = {"组": it["组"], "层级": it["层级"], "需求": it["需求"],
                "候选": [], "命中": 0, "码": None, "消息": ""}
        for k in range(N):
            seed = 口径["seed基"] + k
            try:
                码 = 清洗(生成(it["需求"], seed))
            except Exception as e:
                记录["候选"].append({"k": k + 1, "seed": seed, "ok": False, "码": None, "消息": "生成失败:" + str(e)[:100]})
                continue
            f = os.path.join(样本目录, "%s_k%d_s%d.zc" % (i, k + 1, seed))
            open(f, "w", encoding="utf-8", newline="\n").write(码)
            ok, j = 诊断(f)
            记录["候选"].append({"k": k + 1, "seed": seed, "ok": ok, "码": j.get("码"),
                                "行": j.get("行"), "消息": str(j.get("消息", ""))[:160], "文件": os.path.basename(f)})
            if ok:
                记录["命中"] = k + 1
                记录["码"] = j.get("码")
                break
        if 记录["命中"] == 0:
            记录["消息"] = "全部 %d 候选失败；首个码=%s" % (N, (记录["候选"][0]["码"] if 记录["候选"] else None))
        记录["耗时"] = round(time.time() - t1, 1)
        D["结果"][i] = 记录
        json.dump(D, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        n += 1
        print("[%d/%d] %s %s 命中k=%s (%.1fs)" % (len(D["结果"]), len(集), i,
              "通过" if 记录["命中"] else "失败", 记录["命中"] or "-", time.time() - t1), flush=True)

    # ---- 统计 ----
    总 = len(D["结果"])
    过1 = sum(1 for v in D["结果"].values() if v["命中"] == 1)
    过N = sum(1 for v in D["结果"].values() if v["命中"] > 0)
    消耗 = sum(len(v["候选"]) for v in D["结果"].values())
    print("=" * 60)
    print("N=%d  样本 %d 条" % (N, 总))
    print("pass@1（一次通过率，口径同 BASELINE-L1-1.0）: %d/%d = %.1f%%" % (过1, 总, 过1 * 100.0 / max(总, 1)))
    print("pass@%d（筛选后通过率，第 3 级门禁指标）      : %d/%d = %.1f%%" % (N, 过N, 总, 过N * 100.0 / max(总, 1)))
    print("生成次数 %d  平均每条 %.2f 次  总耗时 %.0fs" % (消耗, 消耗 / max(总, 1), time.time() - t0))
    print("输出: %s" % out)


if __name__ == "__main__":
    main()
