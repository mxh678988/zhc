# -*- coding: utf-8 -*-
"""第 2 级门禁分层消融（口径 L2-GAIN-1.7）。

问题背景：原门禁把「A 组＝裸 SYNTAX_BRIEF 单次」与「B 组＝SYNTAX_BRIEF+完整 API 手册
+全部预处理+多轮回灌」直接相减，差值里混了提示升级、预处理、机械兜底三件事，
测出来的不等于自愈增益。本工具把链路拆成逐层叠加，每层只加一件事：

  档 L0 = 裸 SYNTAX_BRIEF + 清洗代码，单次生成        （复用门禁_L2_A.json，27%）
  档 L1 = 生成提示（brief+API 手册）+ 清洗代码，单次    → 手册贡献
  档 L2 = L1 + 语法预处理（即择码默认路径），单次        → 预处理贡献
  档 L3 = L2 + 机械兜底（补缺失定义／机械修复／补输出）  → 机械兜底贡献
  档 L4 = 智能体全链路（多轮回灌自愈，门禁_L2_B_修2.json，50%）→ 自愈贡献

判定器与门禁完全同一把尺子：编译 rc==0 且 实跑 rc==0。

复算通道（L2-GAIN-1.7 增补）：
  --复算 只对 L2/L3 有效。不重新调用模型，直接取 样本_消融_L1 已落盘的 100 条原样代码
  作为生成输入（三档生成提示相同），再套现行 语法预处理（L3 另加机械兜底）后重判。
  用于隔离「预处理修复」这一件的单件效应，零生成漂移；结果/样本/日志统一加后缀 _复算。
  旧账（--复算 出现之前）为预处理定点化之前批次，含叠插类型词造成的 E203 伪错，
  结构解释见 方案\\门禁_第2级_消融复算_1.7.md。

用法：
  python 方案\\工具\\门禁_L2_分层消融.py --档 L1 [--limit N]
  python 方案\\工具\\门禁_L2_分层消融.py --汇总

手册口径（L2-GAIN-1.5 增补）：
  --手册 全文（默认，1.0 行为，API 手册全文内联）
  --手册 按需（打开智能体 手册按需开关，类型段+相关条目检索，上限 手册条目上限）
  按需臂的结果/样本/日志统一加后缀 _按需，绝不覆盖全文臂既有数据。
"""
import argparse
import importlib.util
import json
import os
import sys
import time

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ZHC, "智能"))
sys.path.insert(0, os.path.join(ZHC, "方案", "工具"))

import zhc智能体 as AG  # noqa: E402

# 采样种子必须固定：A 组基线与 B 组门禁均为 seed=42，随机采样会让三档不可比
AG.采样种子 = 42

# 统一判定器直接复用门禁工具，杜绝两套尺子
_规格 = importlib.util.spec_from_file_location(
    "门禁增益", os.path.join(ZHC, "方案", "工具", "门禁_L2_自愈增益.py"))
门禁 = importlib.util.module_from_spec(_规格)
_规格.loader.exec_module(门禁)
判定 = 门禁.判定

数据目录 = os.path.join(ZHC, "方案", "门禁数据")
集路径 = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
模型 = "qwen2.5:3b"
温度 = 0.2
种子 = 42


def 载集():
    """评测集顶层是元信息字典，样本在 "样本" 键下，按序号建索引。"""
    with open(集路径, encoding="utf-8") as f:
        原 = json.load(f)
    样本 = 原["样本"] if isinstance(原, dict) else 原
    return {str(s["i"]): s for s in 样本}


def 生成一次(ag, 需求):
    """单次生成，不自愈、不重试。返回 (源码, 择码说明)。"""
    raw = AG.call_ollama(ag.生成提示(需求), ag.model, ag.endpoint, temperature=温度)
    if not raw or not raw.strip():
        return "", "空响应"
    原样 = AG.清洗代码(raw)
    if not 原样.strip():
        return "", "清洗后为空"
    return 原样, ""


def 载L1样本(i):
    """复算通道：直接复用 L1 档落盘原样代码（三档生成提示相同），不重采样、不调模型。"""
    p = os.path.join(数据目录, "样本_消融_L1", "%s_L2.zc" % i)
    if not os.path.exists(p):
        return "", "缺 L1 样本"
    with open(p, encoding="utf-8") as f:
        return f.read(), ""


def 机械兜底(code, path, 需求):
    """把 生成并编译 里的无模型兜底段抽出来单独用（不含多轮回灌）。"""
    rc, log = AG.编译源码(path)
    if rc != 0:
        过 = AG._补缺失定义(code, log)
        if 过 != code:
            code, path = 过, ag_保存(code, path)
            rc, log = AG.编译源码(path)
    if rc != 0:
        修 = AG._机械修复(code, log)
        if 修 and 修 != code:
            code, path = 修, ag_保存(修, path)
            rc, log = AG.编译源码(path)
    if rc == 0 and AG._缺输出(需求, code):
        补 = AG._机械补输出(code)
        if 补 != code:
            code, path = 补, ag_保存(补, path)
            rc, log = AG.编译源码(path)
    return code, path


def ag_保存(code, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    return path


def 跑档(档, limit=None, 手册="全文", 复算=False):
    集 = 载集()
    后缀 = "_按需" if 手册 == "按需" else ""
    if 复算:
        if 档 not in ("L2", "L3"):
            raise SystemExit("--复算 只适用于 L2/L3（L1 即复算输入本身，L4 为全链路重采样）")
        if 手册 != "全文":
            raise SystemExit("--复算 与 --手册 按需 不可组合：复算臂固定复用 L1 全文臂样本")
        后缀 += "_复算"
    # 按需臂打开智能体开关；全文臂保持 False，与 1.0 行为逐位一致
    AG.手册按需开关 = (手册 == "按需")
    样本目录 = os.path.join(数据目录, ("样本_复算_%s" % 档) if 复算
                            else ("样本_消融_%s%s" % (档, 后缀)))
    日志目录 = os.path.join(数据目录, ("日志_复算_%s" % 档) if 复算
                            else ("日志_消融_%s%s" % (档, 后缀)))
    os.makedirs(样本目录, exist_ok=True)
    os.makedirs(日志目录, exist_ok=True)
    结果路径 = os.path.join(数据目录, "门禁_L2_消融_%s%s.json" % (档, 后缀))
    结果 = {}
    if os.path.exists(结果路径):
        with open(结果路径, encoding="utf-8") as f:
            结果 = json.load(f).get("结果", {})

    # 账本定向到消融目录，绝不读写线上轮账
    账路 = os.path.join(数据目录, "轮账_L2_消融.json")
    ag = AG.智能体(model=模型, rounds=3, run_after=False, 自愈=True, 轮账=账路)
    待跑 = [i for i in 集 if str(i) not in 结果]
    if limit:
        待跑 = 待跑[:limit]
    print("[档 %s] 待跑 %d 条（已完成 %d）" % (档, len(待跑), len(结果)))
    t0 = time.time()
    for i in 待跑:
        s = 集[i]
        t1 = time.time()
        缓冲 = []
        try:
            if 复算:
                code, 说明 = 载L1样本(i)
            else:
                code, 说明 = 生成一次(ag, s["需求"])
            if not code:
                raise RuntimeError(说明 or "空产物")
            path = ag_保存(code, os.path.join(样本目录, "%s_L2.zc" % i))
            if 档 in ("L2", "L3"):
                code = AG.语法预处理(code)
                path = ag_保存(code, path)
            if 档 == "L3":
                code, path = 机械兜底(code, path, s["需求"])
            通过, crc, rrc, 消 = 判定(path)
            # 复发抽样：留一份失败首版，便于事后归因
            if not 通过:
                open(os.path.join(日志目录, "%s.log" % i), "w", encoding="utf-8").write(
                    "%s\n---\n%s" % (消, code[:4000]))
        except Exception as e:
            通过, crc, rrc, 消 = False, None, None, "异常：%s" % e
        结果[str(i)] = {"组": s.get("组"), "层级": s.get("层级"), "需求": s["需求"],
                        "ok": 通过, "编译rc": crc, "实跑rc": rrc, "消息": (消 or "")[:200],
                        "耗时": round(time.time() - t1, 1)}
        # 非复算臂口径版本保持 1.3 原值不动（历史账不可改写）；复算臂单独标 1.7-复算
        口径 = {"口径版本": "L2-GAIN-1.7-复算" if 复算 else "L2-GAIN-1.3",
                "档": 档, "手册": 手册, "模型": 模型, "温度": 温度, "种子": 种子,
                "判定器": "编译rc==0 且 实跑rc==0"}
        if 复算:
            口径.update({"生成输入": "复用 L1 档落盘原样样本", "预处理": "现行（含定点化）",
                         "说明": "旧批次为定点化前，本臂隔离预处理修复的单件效应，不重复调用模型"})
        json.dump({"口径": 口径, "结果": 结果},
                  open(结果路径, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("[%s %s] %s (%.1fs) 累计 %d/%d" %
              (档, i, "通过" if 通过 else "失败", time.time() - t1, len(结果), len(集)),
              flush=True)
    print("[档 %s] 本轮 %d 条，用时 %.0f 分 → %s" % (档, len(待跑), (time.time() - t0) / 60.0, 结果路径))


def 汇总():
    def 率(候选):
        """按优先级取第一个存在的账本；返回 (过, 总, 实取文件, 是否回退旧账)。"""
        for n, 名 in enumerate(候选):
            p = os.path.join(数据目录, 名)
            if not os.path.exists(p):
                continue
            R = json.load(open(p, encoding="utf-8")).get("结果", {})
            if not R:
                continue
            return sum(1 for v in R.values() if v.get("ok")), len(R), 名, n > 0
        return None

    # (键, 显示名, 候选账本, 差值基准键)。按需臂是旁支，基准取 L1 全文而非上一行
    层 = [("L0", "L0 裸提示·清洗代码", ["门禁_L2_A.json"], None),
          ("L1", "L1 +API 手册", ["门禁_L2_消融_L1.json"], "L0"),
          ("L1-A", "L1 按需手册(旁支)", ["门禁_L2_消融_L1_按需.json"], "L1"),
          # L2/L3 以复算账本为准（现行预处理），缺账才回退定点化前的旧批次
          ("L2", "L2 +语法预处理", ["门禁_L2_消融_L2_复算.json", "门禁_L2_消融_L2.json"], "L1"),
          ("L3", "L3 +机械兜底", ["门禁_L2_消融_L3_复算.json", "门禁_L2_消融_L3.json"], "L2"),
          ("L4", "L4 全链路多轮回灌", ["门禁_L2_B_修2.json"], "L3")]
    值 = {}
    有回退 = False
    print("%-22s %10s %10s %14s" % ("档", "通过/总数", "通过率", "较基准"))
    for 键, 名, 候选, 父 in 层:
        r = 率(候选)
        if not r:
            print("%-22s %10s %10s %14s" % (名, "未跑", "—", "—"))
            continue
        过, 总, 文件, 回退 = r
        if 回退:
            有回退 = True
        率值 = 100.0 * 过 / 总
        基 = 值.get(父) if 父 else None
        差 = "—" if 基 is None else "%+.1fpp vs %s" % (率值 - 基, 父)
        标记 = " *旧账" if 回退 else ""
        print("%-22s %10s %9.1f%% %14s%s" % (名, "%d/%d" % (过, 总), 率值, 差, 标记))
        值[键] = 率值
    print("\n注：L2/L3 取 1.7 复算账（现行预处理，复用 L1 落盘样本、零生成漂移）；"
          "*旧账 为预处理定点化之前批次，含叠插类型词造成的 E203 伪错，仅存档参考。")
    if 有回退:
        print("    复算账缺失时回退旧账，需先跑 --档 L2/L3 --复算。")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--档", choices=["L1", "L2", "L3"])
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--手册", choices=["全文", "按需"], default="全文")
    p.add_argument("--复算", action="store_true",
                   help="L2/L3 不重新调用模型，复用 L1 落盘样本重判（隔离预处理修复单件效应）")
    p.add_argument("--汇总", action="store_true")
    a = p.parse_args()
    if a.汇总:
        汇总()
    elif a.档:
        跑档(a.档, a.limit, a.手册, a.复算)
    else:
        p.print_help()
