# -*- coding: utf-8 -*-
"""守卫：ZHC-BRIDGE-EXT-1.12 C-10（数据件口径三态可观测）自证。

1.10 C-3 四分支可观测性断言集合整体继承（33 项原样保留 + 戊组 3 项锚定校验 = 36），本版 C-7 只改判定对象：
由 living 实现件 改锚定 1.11 改前冻结件（即 1.10 冻结态），使守卫不再被后续 living 改动带偏。

四组口径：
  甲组 四早退分支可观测 —— 不可读 / 超限 / 非 UTF-8 / 非合法 JSON，逐条断言
      实际目标路径、文件字节、指纹锚点、原因关键串、整体回落内置 8 条。
  乙组 结构非法与正常态 —— 结构非法补路径/字节/指纹；正常态路径 == _规则表路径 == 数据件，
      文件字节 == os.path.getsize，指纹 == 磁盘件 sha256[:16]。
  丙组 口径自证 —— 四分支状态键全集一致、来源恒为「内置」、表恒为内置 8 条、
      超限原因含应读下限、指纹仅在读全原始字节时给出、方法表 15 项且调用前后不变。
  丁组 只读性 —— 反复加载不改变模块级 _规则表状态 与 _漏洞规则 引用。

判定对象：验证\第6级\快照_1.12_前_zhc_bridge_ext.py（1.11 冻结态副本，SHA256 锚定校验）。
living 实现件 桥\zhc_bridge_ext.py 仅用于比对字节是否已发生变化，不参与任何功能断言。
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
锚定件 = os.path.join(根, "验证", "第6级", "快照_1.12_前_zhc_bridge_ext.py")
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")  # 仅比对，不参与功能断言
冻结1_11 = "2b4b781ac1c6c406d5e4f9373f2c67473a3a87bb7c86490e803fee81c5e55421"
数据件 = os.path.join(根, "数据", "漏洞规则.json")
证据目录 = os.path.join(根, "方案", "门禁数据")
临时目录 = os.path.join(根, "temp", "守卫_1.11_规则表降级")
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


def _不低(文, 下限):
    文 = str(文 or "")
    if not 文.startswith("ZHC-BRIDGE-EXT-1."):
        return False
    try:
        return int(文.rsplit(".", 1)[-1]) >= 下限
    except ValueError:
        return False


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
    ext = 载入(锚定件, "ext_1_11_guard")
    # C-7：锚定件位于 验证\第6级\，其自推根目录与工程根不同，载入后按工程真实路径复位
    ext._规则表路径 = 数据件
    ext._漏洞规则, ext._规则表状态 = ext._加载规则表(数据件)
    态锚 = dict(ext._规则表状态)
    建 = list(ext._漏洞规则内建)
    上限 = ext._读盘上限

    # ---------------- 甲组：四早退分支 ----------------
    无件 = os.path.join(临时目录, "不存在.json")
    if os.path.isfile(无件):
        os.remove(无件)
    t, s = ext._加载规则表(无件)
    记("甲", "不可读：回落内置 8 条", t == 建 and len(t) == 8, len(t), 8)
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
    记("甲", "超限：回落内置 8 条", t == 建, len(t), 8)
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
    记("甲", "非 UTF-8：回落内置 8 条", t == 建, len(t), 8)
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
    记("甲", "非 JSON：回落内置 8 条", t == 建, len(t), 8)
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
    记("乙", "正常态：锚定件口径常量自述为 ZHC-BRIDGE-EXT-1.11（快照冻结态）",
       "ZHC-BRIDGE-EXT-1.11" in io.open(锚定件, encoding="utf-8").read(),
       "锚定件自述命中", "含 1.11")
    件口 = str(口文.get("口径") or "")
    记("乙", "正常态：数据件口径随版升不降（≥1.11，C-9/1.12-C10 同源，现 %s）" % 件口,
       件口.startswith("ZHC-BRIDGE-EXT-1.") and 件口.rsplit(".", 1)[1].isdigit()
       and int(件口.rsplit(".", 1)[1]) >= 12, 件口, "≥1.11")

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
    记("丙", "内建条数 8（规则集未扩容）", len(ext._漏洞规则内建) == 8, len(ext._漏洞规则内建), 8)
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

    锚指纹 = hashlib.sha256(io.open(锚定件, "rb").read()).hexdigest()
    记("戊", "C-7 判定对象为冻结快照件，SHA256 == 1.11 冻结指纹",
       锚指纹 == 冻结1_11, 锚指纹[:16], 冻结1_11[:16])
    记("戊", "C-7 锚定件口径自述为 ZHC-BRIDGE-EXT-1.11（冻结态不可漂移）",
       "ZHC-BRIDGE-EXT-1.11" in io.open(锚定件, encoding="utf-8").read(),
       "自述命中", "含 1.11")
    活纹 = hashlib.sha256(io.open(实现件, "rb").read()).hexdigest()
    记("戊", "C-7 living 实现件已升 1.12，与锚定件不同指纹（守卫不受 living 漂移影响）",
       活纹 != 锚指纹, 活纹[:16], "≠ 锚定件")

    # ---------------- 己组：1.12 C-10 数据件口径三态（判定对象 living 实现件） ----------------
    liv = 载入(实现件, "ext_1_12_live")
    liv._规则表路径 = 数据件
    liv._漏洞规则, liv._规则表状态 = liv._加载规则表(数据件)
    记("己", "C-10 living 实现件口径常量随版升不降（≥ ZHC-BRIDGE-EXT-1.12）",
       _不低(getattr(liv, "口径", ""), 12), str(getattr(liv, "口径", "")), "≥1.12")
    记("己", "C-10 锚定件（1.11 冻结态）状态字典不含 数据件口径/口径匹配（纯增量，非篡改历史）",
       "数据件口径" not in 态锚 and "口径匹配" not in 态锚,
       sorted(态锚.keys())[:9], "无两键")
    记("己", "C-10 living 正常态：数据件口径与实现口径一致且判 True",
       liv._规则表状态.get("数据件口径") == str(liv.口径)
       and liv._规则表状态.get("口径匹配") is True,
       (liv._规则表状态.get("数据件口径"), liv._规则表状态.get("口径匹配")), "一致 / True")
    基文 = json.loads(io.open(数据件, encoding="utf-8").read())
    for 名, 期 in (("滞后", "ZHC-BRIDGE-EXT-1.9"), ("缺省", ""), ("乱填", "乱填")):
        文 = json.loads(json.dumps(基文))
        if 期 == "":
            文.pop("口径", None)
        else:
            文["口径"] = 期
        p = 写("己_口径%s.json" % 名, json.dumps(文, ensure_ascii=False, indent=1).encode("utf-8"))
        _, st = liv._加载规则表(p)
        记("己", "C-10 口径%s：照常采纳(来源=数据件/%d 条/原因空)且判 False" % (名, 当版),
           st.get("来源") == "数据件" and st.get("条数") == 当版 and str(st.get("原因") or "") == ""
           and st.get("数据件口径") == 期 and st.get("口径匹配") is False,
           (st.get("来源"), st.get("条数"), st.get("数据件口径"), st.get("口径匹配")),
           "数据件/%d/%s/False" % (当版, 期 or "空串"))
    无件2 = os.path.join(临时目录, "己_不存在_%s.json" % 时刻)
    _, st2 = liv._加载规则表(无件2)
    记("己", "C-10 未采纳降级：数据件口径空串且判 None（不得退化为 False）",
       st2.get("来源") == "内置" and st2.get("数据件口径") == "" and st2.get("口径匹配") is None,
       (st2.get("来源"), repr(st2.get("数据件口径")), repr(st2.get("口径匹配"))), "内置/空串/None")
    liv._加载规则表(数据件)

    过 = sum(1 for x in 记录 if x["通过"])
    总 = len(记录)
    失败 = [x for x in 记录 if not x["通过"]]
    结 = {"守卫": "守卫_1.12_规则表降级可观测", "时刻": 时刻, "断言总数": 总,
          "通过": 过, "失败": len(失败), "结论": "PASS" if not 失败 else "FAIL",
          "锚定件": {"路径": "验证\\第6级\\快照_1.12_前_zhc_bridge_ext.py",
                   "字节": os.path.getsize(锚定件),
                   "SHA256": hashlib.sha256(io.open(锚定件, "rb").read()).hexdigest()},
          "living": {"路径": "桥\\zhc_bridge_ext.py",
                     "字节": os.path.getsize(实现件),
                     "SHA256": hashlib.sha256(io.open(实现件, "rb").read()).hexdigest()},
          "明细": 记录}
    if not os.path.isdir(证据目录):
        os.makedirs(证据目录)
    出 = os.path.join(证据目录, "守卫_1.12_%s.json" % 时刻)
    io.open(出, "w", encoding="utf-8", newline="\n").write(
        json.dumps(结, ensure_ascii=False, indent=1) + "\n")
    print("[守卫1.12] %d/%d PASS  失败 %d" % (过, 总, len(失败)))
    for x in 失败:
        print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (x["组"], x["用例"], x["实测"][:120], x["期望"]))
    print("[证据] %s" % 出)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    sys.exit(main())
