# -*- coding: utf-8 -*-
"""守卫 1.15 · 依赖核查结论组装单点与结论三态行为等价

判定对象：
  A = D:\\DevEnv\\zhc\\桥\\zhc_bridge_ext.py            （1.15 结构收敛版）
  B = D:\\DevEnv\\zhc\\验证\\第6级\\快照_1.15_前_zhc_bridge_ext.py （1.14 冻结态）
口径：命中/无命中两种既有情形，A 与 B 除「结论」外逐字段逐字节相同；
      未覆盖情形为 1.15 声明新增值（1.14 输出「无命中」），差异仅限该字段。
不做：不比对方法切片（由门禁_契约_6.11 G1 负责），不改任何被测文件。
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import time

根 = r"D:\DevEnv\zhc"
新件 = os.path.join(根, "验证", "第6级", "快照_1.16_前_zhc_bridge_ext.py")  # 1.16 起判定对象下沉 1.15 冻结态；living 当版态由守卫 1.16 承担
旧件 = os.path.join(根, "验证", "第6级", "快照_1.15_前_zhc_bridge_ext.py")
临时区 = os.path.join(根, "temp", "守卫_1.15_依赖核查组装单点")

明细 = []


def 记(组, 用例, 通过, 实测="", 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:300], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 调(mod, 方法, 参数):
    return mod.处理({"版本": "1.0", "模块": "安全", "方法": 方法, "参数": 参数 or {}})


def 结果(resp):
    if resp.get("成功") is False:
        return {"__错误__": (resp.get("错误") or {}).get("信息")}
    return resp.get("结果") or {}


def 剔(结):
    return dict((k, v) for k, v in 结.items() if k != "结论")


def 字节(结):
    return json.dumps(结, ensure_ascii=False, sort_keys=False)


def 造目录(名, 内容文件, 内容):
    路 = os.path.join(临时区, 名)
    if os.path.isdir(路):
        shutil.rmtree(路, ignore_errors=True)
    os.makedirs(路, exist_ok=True)
    if 内容文件:
        io.open(os.path.join(路, 内容文件), "w", encoding="utf-8", newline="\n").write(内容)
    return 路


def main():
    if not (os.path.isfile(新件) and os.path.isfile(旧件)):
        print("[守卫1.15] 缺件：%s / %s" % (新件, 旧件))
        return 2
    新 = 载入(新件, "ext_1_15")
    旧 = 载入(旧件, "ext_1_14")
    os.makedirs(临时区, exist_ok=True)

    # 组一 单点内核存在性与幂等
    记("组一 内核", "01 _规则说明 存在且两次调用同值",
       callable(getattr(新, "_规则说明", None)) and 新._规则说明() == 新._规则说明(),
        新._规则说明() if callable(getattr(新, "_规则说明", None)) else "缺失",
        "内置样例规则 12 条，正式交付须接 CVE 库复核")
    记("组一 内核", "02 _结论 存在且两次调用同值（无隐藏状态）",
       callable(getattr(新, "_结论", None))
       and 新._结论(["x"], []) == 新._结论(["x"], []) == "需升级",
       "幂等", "幂等")
    记("组一 内核", "03 1.14 冻结态无 _结论 / _规则说明（确认为本版新增）",
       not hasattr(旧, "_结论") and not hasattr(旧, "_规则说明"),
       "旧件无此二者", "旧件无此二者")

    # 组二 三态判定（直接调用内核）
    记("组二 三态", "04 命中非空 → 需升级",
       新._结论([1], []) == "需升级", 新._结论([1], []), "需升级")
    记("组二 三态", "05 命中为空且规则外非空 → 未覆盖",
       新._结论([], ["a", "b"]) == "未覆盖", 新._结论([], ["a"]), "未覆盖")
    记("组二 三态", "06 两者皆空 → 无命中",
       新._结论([], []) == "无命中", 新._结论([], []), "无命中")
    记("组二 三态", "07 命中与规则外同时非空 → 需升级（命中优先）",
       新._结论(["h"], ["u"]) == "需升级", 新._结论(["h"], ["u"]), "需升级")

    # 组三 清单模式三态实测
    def 件(依赖):
        return {"清单口径": "ZHC-APP-1.0", "应用": "guardApp", "版本": "1.0.0", "依赖": 依赖}

    命中件 = 件([{"名": "log4j-core", "版本": "2.14.1"}, {"名": "未收录甲", "版本": "1.0"}])
    未知件 = 件([{"名": "未收录甲", "版本": "1.0"}, {"名": "未收录乙", "版本": "2.0"}])
    空件 = 件([])
    新命, 新未, 新空 = (结果(调(新, "依赖核查_清单", {"清单": x})) for x in (命中件, 未知件, 空件))
    旧命, 旧未, 旧空 = (结果(调(旧, "依赖核查_清单", {"清单": x})) for x in (命中件, 未知件, 空件))
    记("组三 清单", "08 清单模式三态取值正确",
       (新命.get("结论"), 新未.get("结论"), 新空.get("结论")) == ("需升级", "未覆盖", "无命中"),
       (新命.get("结论"), 新未.get("结论"), 新空.get("结论")), ("需升级", "未覆盖", "无命中"))
    记("组三 清单", "09 1.14 同三情形结论为二元（未覆盖与无命中同值的缺陷已复现）",
       (旧命.get("结论"), 旧未.get("结论"), 旧空.get("结论")) == ("需升级", "无命中", "无命中"),
       (旧命.get("结论"), 旧未.get("结论"), 旧空.get("结论")), ("需升级", "无命中", "无命中"))
    记("组三 清单", "10 命中情形除结论外逐字段逐字节相同",
       字节(剔(新命)) == 字节(剔(旧命)) and 新命.get("结论") == 旧命.get("结论") == "需升级",
       "同=%s" % (字节(剔(新命)) == 字节(剔(旧命))), "同=True")
    记("组三 清单", "11 无命中情形除结论外逐字段逐字节相同",
       字节(剔(新空)) == 字节(剔(旧空)) and 新空.get("结论") == 旧空.get("结论") == "无命中",
       "同=%s" % (字节(剔(新空)) == 字节(剔(旧空))), "同=True")
    记("组三 清单", "12 未覆盖情形差异仅限结论字段（其余逐字节相同）",
       字节(剔(新未)) == 字节(剔(旧未))
       and 旧未.get("结论") == "无命中" and 新未.get("结论") == "未覆盖",
       "其余同=%s 旧=%s 新=%s" % (字节(剔(新未)) == 字节(剔(旧未)),
                             旧未.get("结论"), 新未.get("结论")),
       "其余同=True 旧=无命中 新=未覆盖")

    # 组四 键名与键序零变更
    键旧, 键新 = list(旧命.keys()), list(新命.keys())
    记("组四 键序", "13 清单模式结果键名键序与 1.14 逐项相同",
       键新 == 键旧, 键新, 键旧)
    记("组四 键序", "14 键集合不增不减（十元）",
       set(键新) == set(键旧) and len(键新) == len(键旧) == 10, len(键新), 10)

    # 组五 目录模式（1.3 通道）
    目录命 = 造目录("目录命中", "pom.xml",
                '<project><dependencies><dependency><artifactId>log4j-core'
                '</artifactId><version>2.14.1</version></dependency></dependencies></project>')
    目录未 = 造目录("目录未覆盖", "pom.xml",
                '<project><dependencies><dependency><artifactId>未收录甲'
                '</artifactId><version>2.0.0</version></dependency></dependencies></project>')
    目录空 = 造目录("目录无命中", "readme.txt", "无依赖声明\n")
    目新 = [结果(调(新, "依赖核查_清单", {"目录": d})) for d in (目录命, 目录未, 目录空)]
    目旧 = [结果(调(旧, "依赖核查_清单", {"目录": d})) for d in (目录命, 目录未, 目录空)]
    记("组五 目录", "15 目录模式同样走单点：三态取值与清单模式一致",
       [r.get("结论") for r in 目新] == ["需升级", "未覆盖", "无命中"],
       [r.get("结论") for r in 目新], ["需升级", "未覆盖", "无命中"])
    记("组五 目录", "16 目录模式 1.14→1.15 除结论外逐字段逐字节相同（三情形）",
       all(字节(剔(a)) == 字节(剔(b)) for a, b in zip(目新, 目旧)),
       "全同=%s" % all(字节(剔(a)) == 字节(剔(b)) for a, b in zip(目新, 目旧)), "全同=True")
    记("组五 目录", "17 目录模式结果键名键序与 1.14 逐项相同",
       list(目新[0].keys()) == list(目旧[0].keys()), list(目新[0].keys()), list(目旧[0].keys()))

    # 组六 1.1 冻结方法零影响
    冻结参 = [{"依赖": [{"名": "log4j-core", "版本": "2.14.1"}]},
           {"依赖": [{"名": "未收录甲", "版本": "1.0"}]},
           {"依赖": []},
           {"依赖": [{"名": "openssl", "版本": "1.1.1l"}]}]
    冻新 = [结果(调(新, "依赖核查", p)) for p in 冻结参]
    冻旧 = [结果(调(旧, "依赖核查", p)) for p in 冻结参]
    记("组六 冻结方法", "18 安全_依赖核查 四情形响应整包逐字节相同（冻结方法零影响）",
       [字节(a) for a in 冻新] == [字节(b) for b in 冻旧],
       "同=%s" % ([字节(a) for a in 冻新] == [字节(b) for b in 冻旧]), "同=True")
    记("组六 冻结方法", "19 安全_依赖核查 仍为二元结论（需升级/无命中，口径未改）",
       [r.get("结论") for r in 冻新] == ["需升级", "无命中", "无命中", "无命中"],
       [r.get("结论") for r in 冻新], ["需升级", "无命中", "无命中", "无命中"])

    总 = len(明细)
    过 = sum(1 for x in 明细 if x["通过"])
    失 = 总 - 过
    for x in 明细:
        if not x["通过"]:
            print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"], x["期望"]))
    print("[守卫1.15] %d/%d PASS  失败 %d" % (过, 总, 失))
    证 = os.path.join(根, "方案", "门禁数据", "守卫_1.15_依赖核查组装单点_%s.json"
                      % time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(os.path.dirname(证), exist_ok=True)
    io.open(证, "w", encoding="utf-8", newline="\n").write(json.dumps(
        {"守卫": "1.15 依赖核查结论组装单点", "断言数": 总, "通过": 过, "失败": 失,
         "结论": "%d/%d PASS" % (过, 总), "明细": 明细}, ensure_ascii=False, indent=1) + "\n")
    print("[证据] %s" % 证)
    return 0 if 失 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
