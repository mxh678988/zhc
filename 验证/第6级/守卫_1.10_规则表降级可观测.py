# -*- coding: utf-8 -*-
"""守卫：ZHC-BRIDGE-EXT-1.10 C-3（规则表加载四分支可观测性）降级自证。

四组口径：
  甲组 四早退分支可观测 —— 不可读 / 超限 / 非 UTF-8 / 非合法 JSON，逐条断言
      实际目标路径、文件字节、指纹锚点、原因关键串、整体回落内置 8 条。
  乙组 结构非法与正常态 —— 结构非法补路径/字节/指纹；正常态路径 == _规则表路径 == 数据件，
      文件字节 == os.path.getsize，指纹 == 磁盘件 sha256[:16]。
  丙组 口径自证 —— 四分支状态键全集一致、来源恒为「内置」、表恒为内置 8 条、
      超限原因含应读下限、指纹仅在读全原始字节时给出、方法表 15 项且调用前后不变。
  丁组 只读性 —— 反复加载不改变模块级 _规则表状态 与 _漏洞规则 引用。

判定对象：桥\zhc_bridge_ext.py（living 实现件；1.11 起改锚定 快照_1.11_前 件）。
退出码：0 = 全通过；1 = 任一失败。证据落 方案\门禁数据\守卫_1.10_<时刻>.json。
"""
import hashlib
import importlib.util
import io
import json
import os
import sys
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
证据目录 = os.path.join(根, "方案", "门禁数据")
临时目录 = os.path.join(根, "temp", "守卫_1.10_规则表降级")
时刻 = time.strftime("%Y%m%d_%H%M%S")
记录 = []
def _当版条数():
    try:
        return len(json.loads(io.open(数据件, encoding="utf-8").read()).get("规则") or [])
    except Exception:
        return -1
当版 = _当版条数()


def 记(组, 用例, 通过, 实测, 期望=""):
    记录.append({"组": 组, "用例": 用例, "通过": bool(通过),
               "实测": str(实测)[:400], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 同径(a, b):
    return os.path.abspath(str(a or "")) == os.path.abspath(str(b or ""))


def 写(名, 字节):
    if not os.path.isdir(临时目录):
        os.makedirs(临时目录)
    p = os.path.join(临时目录, 名)
    with io.open(p, "wb") as f:
        f.write(字节)
    return p


def main():
    ext = 载入(实现件, "ext_1_10_guard")
    建 = list(ext._漏洞规则内建)
    上限 = ext._读盘上限

    # ---------------- 甲组：四早退分支 ----------------
    无件 = os.path.join(临时目录, "不存在.json")
    if os.path.isfile(无件):
        os.remove(无件)
    t, s = ext._加载规则表(无件)
    记("甲", "不可读：回落内置 8 条", t == 建 and len(t) == len(建), len(t), len(建))
    记("甲", "不可读：路径 == 本次实际目标（不回落默认件）", 同径(s.get("路径"), 无件),
       str(s.get("路径") or "")[-30:], 无件[-30:])
    记("甲", "不可读：文件字节 0 / 指纹空串",
       s.get("文件字节") == 0 and str(s.get("指纹") or "") == "",
       (s.get("文件字节"), repr(s.get("指纹"))), "0 / ''")
    记("甲", "不可读：原因含「不可读」与异常类型名 FileNotFoundError",
       "不可读" in str(s.get("原因") or "") and "FileNotFoundError" in str(s.get("原因") or ""),
       str(s.get("原因") or "")[:60], "含不可读 + 类型名")

    超件 = 写("超限.json", b" " * (上限 + 1))
    t, s = ext._加载规则表(超件)
    记("甲", "超限：回落内置 条数随版", t == 建 and len(t) == len(建), len(t), len(建))
    记("甲", "超限：路径 == 本次实际目标", 同径(s.get("路径"), 超件),
       str(s.get("路径") or "")[-30:], 超件[-30:])
    记("甲", "超限：文件字节 == 已读字节数（读盘上限+1）", s.get("文件字节") == 上限 + 1,
       (s.get("文件字节"), 上限 + 1), 上限 + 1)
    记("甲", "超限：指纹置空（未读全原始字节）", str(s.get("指纹") or "") == "",
       repr(s.get("指纹")), "''")
    记("甲", "超限：原因含实读字节数、读盘上限与应读下限",
       all(x in str(s.get("原因") or "") for x in (str(上限 + 1), str(上限), "应读")),
       str(s.get("原因") or "")[:80], "含 8388609 / 8388608 / 应读")

    原3 = '{"口径": "x", "规则": [{"名": "a"}]}'.encode("gbk")
    非件 = 写("非utf8.json", 原3)
    t, s = ext._加载规则表(非件)
    记("甲", "非 UTF-8：回落内置 条数随版", t == 建 and len(t) == len(建), len(t), len(建))
    记("甲", "非 UTF-8：路径 == 本次实际目标", 同径(s.get("路径"), 非件),
       str(s.get("路径") or "")[-30:], 非件[-30:])
    记("甲", "非 UTF-8：文件字节 == 全量原始字节数", s.get("文件字节") == len(原3),
       (s.get("文件字节"), len(原3)), len(原3))
    记("甲", "非 UTF-8：指纹 == sha256(原始)[:16] 实算一致",
       str(s.get("指纹") or "") == hashlib.sha256(原3).hexdigest()[:16],
       (s.get("指纹"), hashlib.sha256(原3).hexdigest()[:16]), "一致")
    记("甲", "非 UTF-8：原因含「UTF-8」", "UTF-8" in str(s.get("原因") or ""),
       str(s.get("原因") or "")[:60], "含 UTF-8")

    原4 = b'{"rule": ['
    坏J = 写("坏json.json", 原4)
    t, s = ext._加载规则表(坏J)
    记("甲", "非 JSON：回落内置 条数随版", t == 建 and len(t) == len(建), len(t), len(建))
    记("甲", "非 JSON：路径 == 本次实际目标", 同径(s.get("路径"), 坏J),
       str(s.get("路径") or "")[-30:], 坏J[-30:])
    记("甲", "非 JSON：文件字节 == 全量原始字节数", s.get("文件字节") == len(原4),
       (s.get("文件字节"), len(原4)), len(原4))
    记("甲", "非 JSON：指纹 == sha256(原始)[:16] 实算一致",
       str(s.get("指纹") or "") == hashlib.sha256(原4).hexdigest()[:16],
       (s.get("指纹"), hashlib.sha256(原4).hexdigest()[:16]), "一致")
    记("甲", "非 JSON：原因含「JSON」", "JSON" in str(s.get("原因") or ""),
       str(s.get("原因") or "")[:60], "含 JSON")

    # ---------------- 乙组：结构非法与正常态 ----------------
    原5 = json.dumps({"口径": "ZHC-BRIDGE-EXT-1.10", "用途": "守卫用非法件",
                      "约束": "版本正则不可编译，须整体回落",
                      "规则": [{"名": "x", "版本正则": "(", "风险": "r",
                              "建议版本": "", "建议动作": ""}]},
                     ensure_ascii=False, indent=1).encode("utf-8")
    结件 = 写("结构非法.json", 原5)
    t, s = ext._加载规则表(结件)
    记("乙", "结构非法：回落内置 8 条且原因非空",
       t == 建 and bool(str(s.get("原因") or "")), (len(t), str(s.get("原因") or "")[:40]), "8 + 原因非空")
    记("乙", "结构非法：路径/字节/指纹三者与目标件一致",
       同径(s.get("路径"), 结件) and s.get("文件字节") == len(原5)
       and str(s.get("指纹") or "") == hashlib.sha256(原5).hexdigest()[:16],
       (str(s.get("路径") or "")[-24:], s.get("文件字节"), s.get("指纹")), "路径/字节/指纹齐")

    r = ext.处理({"版本": "1.0", "模块": "安全", "方法": "规则表自检", "参数": {}}).get("结果") or {}
    口文 = json.loads(io.open(数据件, encoding="utf-8").read())
    记("乙", "正常态：来源=数据件 / 条数与当版一致(%d) / 缺建议 0" % 当版,
       r.get("来源") == "数据件" and r.get("条数") == 当版 and r.get("缺建议条数") == 0,
       (r.get("来源"), r.get("条数"), r.get("缺建议条数")), "数据件/%d/0" % 当版)
    记("乙", "正常态：路径 == _规则表路径 == 数据件绝对路径",
       同径(r.get("路径"), ext._规则表路径) and 同径(r.get("路径"), 数据件),
       str(r.get("路径") or "")[-30:], 数据件[-30:])
    记("乙", "正常态：文件字节 == os.path.getsize（含 CRLF）",
       r.get("文件字节") == os.path.getsize(数据件), (r.get("文件字节"), os.path.getsize(数据件)), "相等")
    记("乙", "正常态：指纹 == 磁盘件 sha256[:16]",
       str(r.get("指纹") or "") == hashlib.sha256(io.open(数据件, "rb").read()).hexdigest()[:16],
       r.get("指纹"), "一致")
    口值 = str(口文.get("口径") or "")
    记("乙", "正常态：数据件口径自述 ≥ZHC-BRIDGE-EXT-1.10（C-4，随版升不降）",
       口值.startswith("ZHC-BRIDGE-EXT-1.") and 口值.rsplit(".", 1)[1].isdigit()
       and int(口值.rsplit(".", 1)[1]) >= 10, 口值, "≥1.10")

    # ---------------- 丙组：口径自证 ----------------
    键们 = set()
    for p in (无件, 超件, 非件, 坏J, 结件):
        _, st = ext._加载规则表(p)
        键们.add(tuple(sorted(st.keys())))
    记("丙", "四分支与结构非法状态键全集一致", len(键们) == 1,
       [list(k) for k in 键们][:1], "键集唯一")
    全键 = list(键们)[0] if 键们 else ()
    记("丙", "状态键必含 来源/条数/原因/路径/文件字节/指纹/缺建议条数",
       set(["来源", "条数", "原因", "路径", "文件字节", "指纹", "缺建议条数"]).issubset(set(全键)),
       list(全键), "≥7 键")
    来 = set()
    for p in (无件, 超件, 非件, 坏J, 结件):
        _, st = ext._加载规则表(p)
        来.add(st.get("来源"))
    记("丙", "四分支来源恒为内置（整体回落口径不变）", 来 == {"内置"}, list(来), "{内置}")
    记("丙", "内建条数随版（1.10 基线 8，1.14 起 12）", len(ext._漏洞规则内建) >= 8, len(ext._漏洞规则内建), ">=8")
    记("丙", "方法表 15 项且本守卫调用前后不变",
       len(ext.方法表) == 15, len(ext.方法表), 15)

    # ---------------- 丁组：只读性 ----------------
    前态 = json.dumps(ext._规则表状态, ensure_ascii=False, sort_keys=True)
    前表 = sorted(ext.方法表)
    前规 = id(ext._漏洞规则)
    for p in (无件, 超件, 非件, 坏J, 结件):
        ext._加载规则表(p)
    后态 = json.dumps(ext._规则表状态, ensure_ascii=False, sort_keys=True)
    记("丁", "反复加载不改模块级 _规则表状态", 前态 == 后态,
       "%d→%d 字节" % (len(前态), len(后态)), "不变")
    记("丁", "反复加载不改 _漏洞规则 引用与方法表",
       前规 == id(ext._漏洞规则) and 前表 == sorted(ext.方法表), "引用/表一致", "不变")

    过 = sum(1 for x in 记录 if x["通过"])
    总 = len(记录)
    失败 = [x for x in 记录 if not x["通过"]]
    结 = {"守卫": "守卫_1.10_规则表降级可观测", "时刻": 时刻, "断言总数": 总,
          "通过": 过, "失败": len(失败), "结论": "PASS" if not 失败 else "FAIL",
          "实现": {"路径": "桥\\zhc_bridge_ext.py",
                   "字节": os.path.getsize(实现件),
                   "SHA256": hashlib.sha256(io.open(实现件, "rb").read()).hexdigest()},
          "明细": 记录}
    if not os.path.isdir(证据目录):
        os.makedirs(证据目录)
    出 = os.path.join(证据目录, "守卫_1.10_%s.json" % 时刻)
    io.open(出, "w", encoding="utf-8", newline="\n").write(
        json.dumps(结, ensure_ascii=False, indent=1) + "\n")
    print("[守卫1.10] %d/%d PASS  失败 %d" % (过, 总, len(失败)))
    for x in 失败:
        print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"][:120], x["期望"]))
    print("[证据] %s" % 出)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    sys.exit(main())
