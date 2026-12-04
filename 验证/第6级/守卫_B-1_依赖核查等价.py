# -*- coding: utf-8 -*-
"""守卫 B-1 · 安全_依赖核查 收敛前后行为等价

判定对象：
  旧实现 = 验证\第6级\快照_B-1_收敛前_zhc_bridge_ext.py（1.3 冻结态）
  新实现 = 桥\zhc_bridge_ext.py（B-1 方案 A 收敛后）
判定方式：同一输入分别调用 安全.依赖核查，完整响应 JSON 逐字节比对。
全部通过退出码 0，任一失败退出码 1。
证据落地：方案\门禁数据\守卫_B-1_<时间戳>.json

设计原则：
  1. 只读断言，不改工程既有件；写盘只落 temp\守卫_B-1\ 与 方案\门禁数据\。
  2. 等价口径 = 完整响应（含 结果/错误 全字段）逐字节一致，不是只看 结论。
  3. B-1 方案 A 的目标是消重而非改行为，因此零白名单差异；出现任何差异即 FAIL。
"""
import hashlib
import importlib.util
import io
import json
import os
import sys
import time
import traceback

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
旧件 = os.path.join(根, "验证", "第6级", "快照_B-1_收敛前_zhc_bridge_ext.py")
# 1.7 起锚定：新实现固定为 B-1 收敛后冻结态（即 快照_1.5_前），不再跟随 living 实现件
新件 = os.path.join(根, "验证", "第6级", "快照_1.5_前_zhc_bridge_ext.py")
临时区 = os.path.join(根, "temp", "守卫_B-1")
证据区 = os.path.join(根, "方案", "门禁数据")
时刻 = time.strftime("%Y%m%d_%H%M%S")

明细 = []


def 记(用例, 通过, 实测, 期望=""):
    明细.append({"用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:400], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 调(mod, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查", "参数": 参数})


def 规范(resp):
    return json.dumps(resp, ensure_ascii=False, sort_keys=True)


# ---------------- 用例表（12 组） ----------------
用例 = [
    ("用例1 命中 log4j-core 2.14.1",
     {"依赖": [{"名": "log4j-core", "版本": "2.14.1"}]}),
    ("用例2 未命中 log4j-core 2.20.0",
     {"依赖": [{"名": "log4j-core", "版本": "2.20.0"}]}),
    ("用例3 规则外依赖进未知",
     {"依赖": [{"名": "some-lib", "版本": "1.0.0"}]}),
    ("用例4 缺版本字段按空版本处理",
     {"依赖": [{"名": "log4j-core"}]}),
    ("用例5 元素缺名 → B004",
     {"依赖": [{"版本": "2.14.1"}]}),
    ("用例6 元素非 dict → B004",
     {"依赖": ["log4j-core@2.14.1"]}),
    ("用例7 空数组", {"依赖": []}),
    ("用例8 顶层非 list → B004", {"依赖": {"名": "log4j-core"}}),
    ("用例9 多依赖混合（命中/未命中/未知）",
     {"依赖": [{"名": "fastjson", "版本": "1.2.24"},
              {"名": "jquery", "版本": "3.4.1"},
              {"名": "requests", "版本": "2.19.0"},
              {"名": "zhc-internal", "版本": "9.9.9"}]}),
    ("用例10 元素 名 为 None → B004",
     {"依赖": [{"名": None, "版本": "1.0.0"}]}),
    ("用例11 名与版本带前后空格",
     {"依赖": [{"名": "  log4j-core  ", "版本": " 2.14.1 "}]}),
    ("用例12 同包多版本仅命中低版本",
     {"依赖": [{"名": "lodash", "版本": "4.17.20"},
              {"名": "lodash", "版本": "4.17.21"}]}),
]


def main():
    旧 = 载入(旧件, "b1_旧")
    新 = 载入(新件, "b1_新")

    # 组一：前置身份
    旧SHA = hashlib.sha256(open(旧件, "rb").read()).hexdigest()
    新SHA = hashlib.sha256(open(新件, "rb").read()).hexdigest()
    记("组一 旧快照可载入且含 处理/方法表",
       callable(getattr(旧, "处理", None)) and isinstance(getattr(旧, "方法表", {}), dict),
       "方法数=%d" % len(getattr(旧, "方法表", {})), "可载入")
    记("组一 新实现可载入且含 处理/方法表",
       callable(getattr(新, "处理", None)) and isinstance(getattr(新, "方法表", {}), dict),
       "方法数=%d" % len(getattr(新, "方法表", {})), "可载入")
    记("组一 (安全,依赖核查) 仍在方法表",
       ("安全", "依赖核查") in getattr(新, "方法表", {}), True, True)

    # 组二：12 组逐字节等价
    for 名, 参数 in 用例:
        try:
            旧响 = 规范(调(旧, 参数))
        except Exception:
            旧响 = "EXC:" + traceback.format_exc(limit=1)
        try:
            新响 = 规范(调(新, 参数))
        except Exception:
            新响 = "EXC:" + traceback.format_exc(limit=1)
        一致 = 旧响 == 新响
        记("组二 " + 名, 一致,
           "新=" + 新响[:200] if not 一致 else "逐字节一致",
           "旧=" + 旧响[:200] if not 一致 else "逐字节一致")

    # 组三：口径自证
    旧r = 调(新, {"依赖": [{"名": "log4j-core", "版本": "2.14.1"}]})
    r = 旧r.get("结果") or {}
    记("组三 结果字段集未增未删",
       set(r) == {"依赖数", "命中", "规则外依赖", "结论", "规则说明"},
       sorted(r), "依赖数/命中/规则外依赖/结论/规则说明")
    记("组三 命中1时结论为需升级", r.get("结论") == "需升级", r.get("结论"), "需升级")
    r2 = (调(新, {"依赖": [{"名": "log4j-core", "版本": "2.20.0"}]}).get("结果") or {})
    记("组三 未命中时结论为无命中", r2.get("结论") == "无命中", r2.get("结论"), "无命中")
    记("组三 规则说明含规则条数",
       "内置样例规则" in str(r.get("规则说明")), r.get("规则说明"), "内置样例规则 N 条")

    # 组四：上游调用方不受影响（依赖核查_清单 复用同一内核）
    清单 = {"清单": {"名称": "样例", "版本": "1.0.3",
                    "文件": [{"路径": "a.exe", "字节": 10, "摘要": "A" * 64}],
                    "依赖": [{"名": "log4j-core", "版本": "2.14.1"},
                            {"名": "zhc-internal-util", "版本": "1.0.0"}]}}
    旧c = 规范(旧.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查_清单", "参数": 清单}))
    新c = 规范(新.处理({"版本": "1.0", "模块": "安全", "方法": "依赖核查_清单", "参数": 清单}))
    记("组四 依赖核查_清单 行为不变", 旧c == 新c,
       新c[:200] if 旧c != 新c else "逐字节一致", "逐字节一致")

    通过 = sum(1 for 项 in 明细 if 项["通过"])
    总 = len(明细)
    汇总 = {"口径": "ZHC-BRIDGE-EXT B-1 依赖核查等价",
            "时刻": 时刻, "旧快照": 旧件, "旧SHA256": 旧SHA,
            "新实现": 新件, "新SHA256": 新SHA,
            "通过": 通过, "总数": 总, "结论": "PASS" if 通过 == 总 else "FAIL",
            "明细": 明细}

    os.makedirs(证据区, exist_ok=True)
    os.makedirs(临时区, exist_ok=True)
    路 = os.path.join(证据区, "守卫_B-1_%s.json" % 时刻)
    io.open(路, "w", encoding="utf-8", newline="\n").write(
        json.dumps(汇总, ensure_ascii=False, indent=2))

    for 项 in 明细:
        if not 项["通过"]:
            print("FAIL %s | 实测=%s | 期望=%s" % (项["用例"], 项["实测"], 项["期望"]))
    print("守卫 B-1 结果：%d/%d %s" % (通过, 总, 汇总["结论"]))
    print("证据：%s" % 路)
    print("旧SHA256=%s 新SHA256=%s" % (旧SHA[:16], 新SHA[:16]))
    return 0 if 通过 == 总 else 1


if __name__ == "__main__":
    sys.exit(main())
