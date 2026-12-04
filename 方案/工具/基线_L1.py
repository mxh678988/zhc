# -*- coding: utf-8 -*-
"""ZHC 第 1 级门禁 · 一次编译通过率基线工具（正式资产）

口径版本: BASELINE-L1-1.0（冻结于 2026-11-06，见 方案/基线_一次通过率_L1.md 第一节）
冻结值: 模型 qwen2.5:3b / 温度 0.2 / seed 42 / num_predict 1200 / 单次生成不经智能体链路 / --诊断 ok=true
正式基线: 30.0% (30/100)

用法（在任意目录执行均可，路径由脚本自身位置推导）:
  python 方案/工具/基线_L1.py --show口径            打印当前口径，不跑评测
  python 方案/工具/基线_L1.py                       全量 100 条，断点续跑，输出 方案/基线数据/基线_L1_base.json
  python 方案/工具/基线_L1.py --limit 3             冒烟（前 3 条）
  python 方案/工具/基线_L1.py --tag v11             换 tag = 换文件，用于版本对比
  python 方案/工具/基线_L1.py --brief 某提示.txt    提示词 A/B（零侵入，不改 智能/zhc智能体.py）

口径漂移拦截: 只有「模型 / 温度 / seed / num_predict / 评测集 / 提示词来源」六项与 1.0 完全一致，
             结果才允许与 30.0% 直接比较；任一不同即打印「口径漂移」告警，必须另立基准版本号。
"""
import os
import sys
import json
import time
import re
import subprocess
import urllib.request

# ---------------- 路径（自 __file__ 推导，禁止硬编码用户目录） ----------------
ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # .../output/zhc
COMP = os.path.join(ZHC, "zhc.py")
AGENT = os.path.join(ZHC, "智能", "zhc智能体.py")
集默认 = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
数据目录 = os.path.join(ZHC, "方案", "基线数据")
EP = "http://127.0.0.1:11434"

# ---------------- 冻结口径（改动即视为新基准版本） ----------------
口径_1_0 = {
    "口径版本": "BASELINE-L1-1.0",
    "模型": "qwen2.5:3b",
    "温度": 0.2,
    "seed": 42,
    "num_predict": 1200,
    "评测集": "评测集_100条_1.0.json",
    "提示词来源": "智能/zhc智能体.py · SYNTAX_BRIEF",
    "判定": "--诊断 ok=true",
    "生成方式": "单次生成，不经智能体链路，不自愈",
    "正式基线": "30.0% (30/100)",
}
比对键 = ["模型", "温度", "seed", "num_predict", "评测集", "提示词来源"]


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    if "--show口径" in sys.argv or "--show-koujing" in sys.argv:
        print(json.dumps(口径_1_0, ensure_ascii=False, indent=2))
        return

    tag = _arg("--tag", "base")
    model = _arg("--model", 口径_1_0["模型"])
    集路径 = _arg("--set", 集默认)
    limit = int(_arg("--limit", 0))
    brief文件 = _arg("--brief")
    out = os.path.join(数据目录, "基线_L1_%s.json" % tag)
    样本目录 = os.path.join(数据目录, "样本_%s" % tag)

    # ---- 口径漂移拦截 ----
    本次 = dict(口径_1_0)
    本次.update({"模型": model, "评测集": os.path.basename(集路径),
               "提示词来源": ("外部文件:" + os.path.basename(brief文件)) if brief文件 else 口径_1_0["提示词来源"]})
    if tag != "base" or brief文件 or model != 口径_1_0["模型"] or os.path.basename(集路径) != 口径_1_0["评测集"]:
        漂移 = [k for k in 比对键 if 本次[k] != 口径_1_0[k]]
        if 漂移:
            print("⚠ 口径漂移：%s 与 %s 不一致（%s）。本结果不得与 %s 直接比较，须另立基准版本号。" %
                  ("/".join(漂移), 口径_1_0["口径版本"], "、".join("%s=%s" % (k, 本次[k]) for k in 漂移),
                   口径_1_0["正式基线"]), flush=True)

    集 = json.load(open(集路径, encoding="utf-8"))["样本"]
    os.makedirs(数据目录, exist_ok=True)
    os.makedirs(样本目录, exist_ok=True)

    if brief文件:
        brief = open(brief文件, encoding="utf-8").read()
    else:
        s = open(AGENT, encoding="utf-8").read()
        brief = re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S).group(2)

    D = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {"口径": 本次, "结果": {}}
    if "结果" not in D:
        D = {"口径": 本次, "结果": D}

    def 生成(需求):
        body = json.dumps({"model": model,
                           "prompt": brief + "\n\n需求：" + 需求 + "\n\n只输出代码。",
                           "stream": False,
                           "options": {"temperature": 口径_1_0["温度"],
                                       "num_predict": 口径_1_0["num_predict"],
                                       "seed": 口径_1_0["seed"]}}).encode()
        req = urllib.request.Request(EP + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1800) as r:
            return json.load(r)["response"]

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

    n, t0 = 0, time.time()
    for s in 集:
        i = str(s["i"])
        if i in D["结果"]:
            continue
        if limit and n >= limit:
            break
        t1 = time.time()
        try:
            码 = 清洗(生成(s["需求"]))
        except Exception as e:
            D["结果"][i] = {"组": s["组"], "层级": s["层级"], "需求": s["需求"], "ok": False,
                            "码": None, "消息": "生成失败:" + str(e)[:120],
                            "耗时": round(time.time() - t1, 1)}
            json.dump(D, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            n += 1
            continue
        f = os.path.join(样本目录, "%s_%d.zc" % (i, 口径_1_0["seed"]))
        open(f, "w", encoding="utf-8", newline="\n").write(码)
        ok, j = 诊断(f)
        D["结果"][i] = {"组": s["组"], "层级": s["层级"], "需求": s["需求"], "ok": ok,
                        "码": j.get("码"), "行": j.get("行"), "列": j.get("列"),
                        "消息": str(j.get("消息", ""))[:200], "耗时": round(time.time() - t1, 1)}
        json.dump(D, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        n += 1
        print("[%d/%d] %s %s %s (%.1fs)" % (len(D["结果"]), len(集), i, "通过" if ok else "失败",
              j.get("码") or "-", time.time() - t1), flush=True)

    总 = len(D["结果"])
    过 = sum(1 for v in D["结果"].values() if v["ok"])
    print("tag=%s 累计 %d/%d 通过 = %.1f%%   输出: %s" % (tag, 过, 总, 过 * 100.0 / max(总, 1), out))


if __name__ == "__main__":
    main()
