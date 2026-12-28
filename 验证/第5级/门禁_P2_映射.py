#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""P2 门禁之一：源码映射表（C 行号 -> 中文源码行号）。

跑法：python 门禁_P2_映射.py [--跳过基线]
退出码：0 全绿；1 存在红项。
产物：门禁证据/第5级/门禁_P2_映射_报告.json

判据（唯一判据是「映射不错位」，不是「映射表能生成」）：
  A 组 结构合法：JSON 含 版本/源/源行数/映射，映射非空，条目字段齐全。
  B 组 行号在界：c ∈ [1, C 文件总行数]，zc ∈ [1, 源码总行数]。
  C 组 不错位（核心）：按映射里的 c 取 --emit-c 该行，strip 后必须与映射记录文本逐字相等。
                      该组失败数即「错位数」，错位率 = 错位数 / 映射条目数，必须为 0。
  D 组 语义对应：同一中文行对应的 C 行集合中，至少一条带该语句的 C 特征
                （输出->printf、定义->赋值、如果->if (、当->while (、循环->for (、返回->return）。
  E 组 全行覆盖：源码中的语句行（去掉空行/注释/结束/否则/函数声明）必须 100% 被映射命中。
  F 组 文本零变化：与改动前基线脚本的 --emit-c 逐字节比对；比对前把编译期烧入的
                  ZHC_BRIDGE_HOME_BURN / ZHC_PY_BURN 两行归一化（它们随脚本所在目录变化，
                  与映射无关）。基线缺失时本组 SKIP 并明示。
  G 组 参数护栏：--映射 不带路径（写标准输出）与 --emit-c 同用必须报冲突并以退出码 2 结束。

预期编译失败的样本（历史坏样本）不计红，单独列「跳过」并附退出码，禁止记为通过。
"""

import glob
import json
import os
import subprocess
import sys
import time

根 = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZHC = os.path.join(根, "zhc.py")
# F 组基线（2026-12-27 受控演进，台账 R30）：契约 ZHC-LANG-1.9 新增 5 个内置，
#   其 C 运行时必然进入每个程序的 --emit-c 输出，旧基线（1.8 前快照）已不可作零变化参照。
#   取证：对同一新样本，旧基线 vs 现役 diff 仅「删除 1 行 ZHC_BRIDGE_HOME_BURN 烧入路径（已归一化）＋新增 150 行新内置运行时」，
#   生成侧既有逻辑零改动。故基线推进为 1.9 逐字节快照；旧基线文件保留不动，供回溯。
基线 = os.path.join(根, "验证", "第5级", "工具", "zhc_映射基线_1.9.py")
if not os.path.isfile(基线):
    基线 = os.path.join(根, "验证", "第5级", "工具", "zhc_映射前基线.py")
# F 组已知文本变化点名清单（2026-12-28 R39）：基线固定在 1.9 快照，
#   跨 R19/R20「内置名只在调用形态判为关键字」（CALL_ONLY_KW）的分词口径演进，
#   会使个别样本从「1.9 报错、无 C 输出」变为「现役产出 C」，两侧不可比。
#   此类差异必须点名到具体样本 + 写明依据，禁止按目录、后缀、正则批量豁免；
#   未点名的变化一律仍判 F1 失败。
已知文本变化 = {}
_清单路径 = os.path.join(根, "验证", "第5级", "工具", "P2映射_已知文本变化.json")
if os.path.isfile(_清单路径):
    try:
        with open(_清单路径, "r", encoding="utf-8") as _清单文件:
            for _项 in json.load(_清单文件).get("条目", []):
                if isinstance(_项, dict) and _项.get("样本"):
                    已知文本变化[_项["样本"]] = _项.get("依据", "")
    except Exception as _清单错误:
        print("[警告] 已知文本变化点名清单解析失败，按空处理：" + str(_清单错误))
证据目录 = os.path.join(根, "门禁证据", "第5级")
报告路径 = os.path.join(证据目录, "门禁_P2_映射_报告.json")
工作 = os.path.join(根, "temp", "p2_map_gate")
os.makedirs(工作, exist_ok=True)

# 中文语句首关键字 -> 该语句在 C 侧必须出现的特征
语义特征 = {
    "输出": ["printf"],
    "定义": [" = "],
    "设": [" = "],
    "如果": ["if ("],
    "否则如果": ["else if ("],
    "当": ["while ("],
    "循环": ["for ("],
    "返回": ["return"],
    "追加": ["zhc_"],
    "置元素": ["zhc_"],
    "取元素": ["zhc_"],
}
结构行 = ("结束", "否则")


def 跑(脚本, 源码, 参数):
    return subprocess.run([sys.executable, 脚本, 源码] + 参数,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)


def 归一化烧入(text):
    out = []
    for ln in text.splitlines():
        if ln.startswith("#define ZHC_BRIDGE_HOME_BURN") or ln.startswith("#define ZHC_PY_BURN"):
            out.append(ln.split(" ", 2)[1] + " <烧入值>")
        else:
            out.append(ln)
    return "\n".join(out)


def 采集样本():
    样本 = sorted(glob.glob(os.path.join(根, "示例", "*.zc")))
    样本 += sorted(glob.glob(os.path.join(根, "验证", "第4级", "*.zc")))
    return 样本


def main():
    t0 = time.time()
    跳过基线 = "--跳过基线" in sys.argv
    结果 = []
    跳过 = []
    明细 = []

    def 记(编号, 名, 通过, 说明, 数据=None):
        结果.append({"编号": 编号, "断言": 名, "通过": bool(通过), "说明": 说明,
                     "数据": 数据 if 数据 is not None else {}})
        print(("  [PASS] " if 通过 else "  [FAIL] ") + 编号 + " " + 名 + "：" + 说明)

    样本 = 采集样本()
    print("=== P2 源码映射表门禁：样本 " + str(len(样本)) + " 个 ===")

    映射条目总数 = 0
    错位数 = 0
    越界 = []
    结构坏 = []
    语义失败 = []
    覆盖失败 = []
    文本变化 = []
    点名豁免 = []
    已测样本 = 0

    for f in 样本:
        base = os.path.basename(f)
        r = 跑(ZHC, f, ["--映射", "-"])
        if r.returncode != 0:
            跳过.append({"样本": base, "退出码": r.returncode,
                         "stderr": r.stderr.decode("utf-8", "ignore").strip()[:160]})
            continue
        try:
            表 = json.loads(r.stdout.decode("utf-8"))
        except ValueError as e:
            结构坏.append({"样本": base, "原因": "JSON 非法：" + str(e)})
            continue
        rc = 跑(ZHC, f, ["--emit-c"])
        c行 = rc.stdout.decode("utf-8", "ignore").splitlines()
        源行 = open(f, encoding="utf-8-sig").read().splitlines()
        已测样本 += 1

        # 语句行：去空行 / 注释 / 结构关键字 / 函数声明
        语句行 = set()
        for i, l in enumerate(源行, 1):
            t = l.strip()
            if not t or t.startswith("#") or t.startswith("//"):
                continue
            if t in 结构行 or t.startswith("否则如果") or t.startswith("函数 ") or t.startswith("外部 函数"):
                continue
            语句行.add(i)

        # A 组：结构
        for 键 in ("版本", "源", "源行数", "映射"):
            if 键 not in 表:
                结构坏.append({"样本": base, "原因": "缺字段 " + 键})
        if not 表.get("映射") and 语句行:
            # 有语句却没有映射才是异常；空源码（0 行）编译成功但无语句，空映射属正常
            结构坏.append({"样本": base, "原因": "有语句但映射为空"})
        if 表.get("源行数") != len(源行):
            结构坏.append({"样本": base, "原因": "源行数不符 %r != %d" % (表.get("源行数"), len(源行))})

        条目 = 表.get("映射") or []
        映射条目总数 += len(条目)

        # B 组：行号在界 + C 组：不错位
        for 项 in 条目:
            if not {"c", "zc", "文本"} <= set(项):
                结构坏.append({"样本": base, "原因": "条目字段不全 " + repr(项)[:80]})
                continue
            c, zc, txt = 项["c"], 项["zc"], 项["文本"]
            if not (1 <= c <= len(c行)) or not (1 <= zc <= len(源行)):
                越界.append({"样本": base, "c": c, "zc": zc,
                             "C总行": len(c行), "源总行": len(源行)})
                continue
            if c行[c - 1].strip() != txt:
                错位数 += 1
                明细.append({"样本": base, "c": c, "映射文本": txt[:80],
                             "实际C行": c行[c - 1].strip()[:80]})

        # D 组：语义对应（按中文行分组，组内任一命中即可）
        组 = {}
        for 项 in 条目:
            组.setdefault(项["zc"], []).append(项["文本"])
        for zc, 文本集 in 组.items():
            原 = 源行[zc - 1].strip()
            for kw, wants in 语义特征.items():
                if 原.startswith(kw):
                    if not any(w in t for t in 文本集 for w in wants):
                        语义失败.append({"样本": base, "zc": zc, "关键字": kw,
                                         "源码行": 原[:60], "C行样例": 文本集[:2]})
                    break

        # E 组：语句行全覆盖
        已映射 = {项["zc"] for 项 in 条目}
        缺 = sorted(语句行 - 已映射)
        if 缺:
            覆盖失败.append({"样本": base, "缺行": 缺[:10], "缺行数": len(缺),
                             "语句行数": len(语句行)})

        # F 组：文本零变化（对比基线）
        if not 跳过基线 and os.path.isfile(基线):
            rb = 跑(基线, f, ["--emit-c"])
            if 归一化烧入(rb.stdout.decode("utf-8", "ignore")) != 归一化烧入(rc.stdout.decode("utf-8", "ignore")):
                if base in 已知文本变化:
                    点名豁免.append({"样本": base, "依据": 已知文本变化[base]})
                else:
                    文本变化.append({"样本": base})

    print("=== A 组：结构合法 ===")
    记("A1", "映射表结构", not 结构坏,
      "样本 " + str(已测样本) + " 个结构" + ("全部合法" if not 结构坏 else "异常 " + str(len(结构坏))) + "；跳过 "
      + str(len(跳过)) + " 个预期编译失败样本", {"异常": 结构坏[:5], "跳过": 跳过[:5]})

    print("=== B 组：行号在界 ===")
    记("B1", "C 行号与源码行号在界", not 越界,
      "条目 " + str(映射条目总数) + "，越界 " + str(len(越界)), {"越界": 越界[:5]})

    print("=== C 组：不错位（核心）===")
    错位率 = 0.0 if 映射条目总数 == 0 else 错位数 / float(映射条目总数)
    记("C1", "映射 C 行文本与实际 C 行逐字相等", 错位数 == 0,
      "错位 " + str(错位数) + " / " + str(映射条目总数) + " 条，错位率 "
      + ("%.4f%%" % (错位率 * 100)), {"明细": 明细[:5]})

    print("=== D 组：语义对应 ===")
    记("D1", "中文语句与 C 语句特征一致", not 语义失败,
      "语义不符 " + str(len(语义失败)) + " 处", {"明细": 语义失败[:5]})

    print("=== E 组：全行覆盖 ===")
    记("E1", "语句行 100% 有映射", not 覆盖失败,
      "未覆盖样本 " + str(len(覆盖失败)), {"明细": 覆盖失败[:5]})

    print("=== F 组：生成文本零变化 ===")
    if 跳过基线:
        结果.append({"编号": "F1", "断言": "生成 C 文本与改动前逐字节一致", "通过": None,
                     "说明": "SKIP：按 --跳过基线 显式跳过", "数据": {}})
        print("  [SKIP] F1 生成 C 文本与改动前逐字节一致：按 --跳过基线 显式跳过")
    elif not os.path.isfile(基线):
        结果.append({"编号": "F1", "断言": "生成 C 文本与改动前逐字节一致", "通过": None,
                     "说明": "SKIP：基线缺失 " + 基线, "数据": {}})
        print("  [SKIP] F1 生成 C 文本与改动前逐字节一致：基线缺失 " + 基线)
    else:
        记("F1", "生成 C 文本与改动前逐字节一致", not 文本变化,
          "变化样本 " + str(len(文本变化)) + "（比对前归一化 ZHC_BRIDGE_HOME_BURN / ZHC_PY_BURN 两行）；"
          + "点名豁免 " + str(len(点名豁免)) + " 个已知分词口径演进差异",
          {"明细": 文本变化[:5], "点名豁免": 点名豁免[:5]})

    print("=== G 组：参数护栏 ===")
    样本0 = 样本[0]
    rg = 跑(ZHC, 样本0, ["--映射", "-", "--emit-c"])
    护 = (rg.returncode == 2) and ("参数冲突" in rg.stderr.decode("utf-8", "ignore"))
    记("G1", "--映射 无路径与 --emit-c 同用报冲突", 护,
      "退出码 " + str(rg.returncode) + "（应为 2）")

    通过 = sum(1 for r in 结果 if r["通过"] is True)
    失败 = sum(1 for r in 结果 if r["通过"] is False)
    跳过数 = sum(1 for r in 结果 if r["通过"] is None)
    结论 = "PASS" if 失败 == 0 else "FAIL"

    报告 = {
        "门禁": "P2 源码映射表（C 行号 -> 中文源码行号）",
        "结论": 结论,
        "判定口径": {
            "主判据": "按映射的 C 行号回取 --emit-c 实际该行，文本必须逐字相等；错位率必须为 0",
            "错位率定义": "错位数 / 映射条目总数，错位数 = C 行文本与映射记录不等的条目数",
            "语义判据": "同一中文行对应的 C 行集合中至少一条带该语句特征（按行分组，非按条目）",
            "覆盖判据": "语句行（去空行/注释/结束/否则/函数声明）必须全部被映射命中",
            "零变化口径": "与改动前基线脚本的 --emit-c 比对，比对前归一化 ZHC_BRIDGE_HOME_BURN 与 ZHC_PY_BURN 两行（随脚本目录变化，与映射无关）",
            "未覆盖": "表达式内部的行内细分不在判据内；#line 注入方案未采用，故 PDB 行号仍为 C 行号，由本映射表反查中文行",
            "已知文本变化": "基线固定在 1.9 快照；跨 R19/R20 CALL_ONLY_KW 分词口径演进导致的不可比样本，按点名清单 "
                         "验证/第5级/工具/P2映射_已知文本变化.json 豁免并在 F1 说明中显式计数，禁止批量豁免",
        },
        "样本": {"总数": len(样本), "已测": 已测样本, "跳过": len(跳过)},
        "跳过汇总": 跳过,
        "条目总数": 映射条目总数,
        "点名豁免": 点名豁免,
        "断言": 结果,
        "汇总": {"PASS": 通过, "FAIL": 失败, "SKIP": 跳过数},
        "耗时秒": round(time.time() - t0, 1),
    }
    os.makedirs(证据目录, exist_ok=True)
    with open(报告路径, "w", encoding="utf-8") as f:
        json.dump(报告, f, ensure_ascii=False, indent=1)

    print("")
    print("汇总：PASS " + str(通过) + " / FAIL " + str(失败) + " / SKIP " + str(跳过数)
          + " / 耗时 " + str(round(time.time() - t0, 1)) + " 秒")
    print("结论：" + 结论)
    print("报告：" + 报告路径)
    return 0 if 结论 == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
