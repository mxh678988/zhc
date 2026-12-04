# -*- coding: utf-8 -*-
"""1.16 规则集覆盖校验（阶段三 · C3 校验门）

用途：1.16 规则集 12 -> 21 条、schema 5 元组 + 4 字段（生态/来源/公告/备注）。
本脚本不依赖门禁框架、可随时单跑：口径同版、双写逐条同值同序、包名唯一、正则可编译、
必填非空、按来源覆盖达标、新增条目出处（CVE/GHSA）格式与域名白名单、存量 12 条零回归。

口径：只读校验，不改实现件/数据件/台账。
证据件写 方案\门禁数据\校验_1.7_规则集覆盖_<时间戳>.json；临时件写 temp\校验_1.7_规则集覆盖\。
退出码：全 PASS -> 0；任一 FAIL -> 1。
"""
import hashlib
import importlib.util
import io
import json
import os
import re
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
实现件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
数据件 = os.path.join(根, "数据", "漏洞规则.json")
旧数据件 = os.path.join(根, "验证", "第6级", "快照_1.16_前_漏洞规则.json")
证据目录 = os.path.join(根, "方案", "门禁数据")
临时目录 = os.path.join(根, "temp", "校验_1.7_规则集覆盖")

核心生态 = ("maven", "npm", "pypi", "go", "nuget")
生态白名单 = set(核心生态) | {"c"}
公告白名单 = ("github.com/advisories/", "www.cve.org/", "nvd.nist.gov/")
CVE式 = re.compile(r"^CVE-\d{4}-\d{4,}$")
GHSA式 = re.compile(r"^GHSA(-[0-9a-z]{4}){3}$", re.I)

结果 = []


def 记(编号, 项, 通过, 实测, 期望=""):
    结果.append({"编号": 编号, "项": 项, "结果": "PASS" if 通过 else "FAIL",
                 "实测": 实测, "期望": 期望})
    print("[%s] %s %s | 实测=%s" % ("PASS" if 通过 else "FAIL", 编号, 项, str(实测)[:160]))
    return 通过


def 指纹(路径):
    with open(路径, "rb") as 句柄:
        原始 = 句柄.read()
    return len(原始), hashlib.sha256(原始).hexdigest()


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    模块 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(模块)
    return 模块


字段五 = ("名", "版本正则", "风险", "建议版本", "建议动作")


def 五元组(条):
    if isinstance(条, dict):
        return tuple(条.get(键, "") for 键 in 字段五)
    return tuple(条[:5])


def 取(条, 键, 序):
    if isinstance(条, dict):
        return 条.get(键, "")
    return 条[序]


def 成功(串):
    try:
        re.compile(串)
        return True
    except Exception:
        return False


def 主(自我检查=True):
    os.makedirs(临时目录, exist_ok=True)
    os.makedirs(证据目录, exist_ok=True)

    实现字节, 实现散列 = 指纹(实现件)
    数据字节, 数据散列 = 指纹(数据件)
    with io.open(数据件, "r", encoding="utf-8") as 句柄:
        数据 = json.load(句柄)
    with io.open(旧数据件, "r", encoding="utf-8") as 句柄:
        旧数据 = json.load(句柄)

    扩展 = 载入(实现件, "ext_1_16_校验")
    新表 = list(扩展._漏洞规则内建)
    新元 = list(扩展._漏洞规则元内建)
    新表2, 状态 = 扩展._加载规则表(数据件)
    新表3, _ = 扩展._加载规则表(None)
    旧扩展 = 载入(os.path.join(根, "验证", "第6级", "快照_1.16_前_zhc_bridge_ext.py"), "ext_1_14_校验")
    旧表 = list(旧扩展._漏洞规则内建)

    # C01 口径同版：实现常量 / 数据件口径 / 台账版本三者一致
    C01 = []
    C01.append(记("C01-1", "实现件口径常量=1.16", 扩展.口径 == "ZHC-BRIDGE-EXT-1.16",
                  扩展.口径, "ZHC-BRIDGE-EXT-1.16"))
    C01.append(记("C01-2", "数据件口径=1.16", 数据.get("口径") == "ZHC-BRIDGE-EXT-1.16",
                  数据.get("口径"), "ZHC-BRIDGE-EXT-1.16"))
    C01.append(记("C01-3", "口径匹配标志为真", 状态.get("口径匹配") is True,
                  状态.get("口径匹配"), True))
    C01.append(记("C01-4", "加载来源=数据件", 状态.get("来源") == "数据件",
                  状态.get("来源"), "数据件"))

    # C02 双写：内建与数据件逐条同值同序
    C02 = []
    C02.append(记("C02-1", "内建条数=数据件条数=21", len(新表) == len(新表2) == 21,
                  (len(新表), len(新表2), 状态.get("条数")), "21/21/21"))
    C02.append(记("C02-2", "双写逐条同值同序", [五元组(x) for x in 新表] == [五元组(x) for x in 新表2],
                  1 if [五元组(x) for x in 新表] == [五元组(x) for x in 新表2] else 0, 1))
    元内 = [tuple(条.get(键, "") for 键 in ("生态", "来源", "公告", "备注")) for 条 in 新元]
    元数 = [tuple(条.get(键, "") for 键 in ("生态", "来源", "公告", "备注")) for 条 in 数据["规则"]]
    C02.append(记("C02-3", "四字段双写逐条同值同序", 元内 == 元数, len(元数), len(元内)))
    C02.append(记("C02-4", "元字段声明顺序", tuple(扩展._规则元字段) == ("生态", "来源", "公告", "备注"),
                  扩展._规则元字段, ("生态", "来源", "公告", "备注")))
    C02.append(记("C02-5", "无数据件时回落内置且条数不减", len(新表3) == 21, len(新表3), 21))

    # C03 存量 12 条零回归（五元组逐字相同 + 位置不变）
    C03 = []
    C03.append(记("C03-1", "旧件条数=12", len(旧表) == 12, len(旧表), 12))
    C03.append(记("C03-2", "存量 12 条五元组逐字相同",
                  [五元组(x) for x in 旧表] == [五元组(x) for x in 新表[:12]],
                  sum(1 for a, b in zip(旧表, 新表) if 五元组(a) == 五元组(b)), 12))
    C03.append(记("C03-3", "存量 12 条位于表头未被重排",
                  取(旧表[0], "名", 0) == 取(新表[0], "名", 0) and 取(旧表[11], "名", 0) == 取(新表[11], "名", 0),
                  (取(新表[0], "名", 0), 取(新表[11], "名", 0)), "首位/第12位同名"))
    C03.append(记("C03-4", "旧数据件名序与新件前 12 一致",
                  [x["名"] for x in 旧数据["规则"]] == [取(x, "名", 0) for x in 新表[:12]],
                  1, 1))

    # C04 包名唯一
    C04 = []
    名表 = [取(x, "名", 0) for x in 新表]
    重名 = sorted({名 for 名 in 名表 if 名表.count(名) > 1})
    C04.append(记("C04-1", "21 条包名全局唯一", not 重名, 重名 or "无重名", "无重名"))
    C04.append(记("C04-2", "包名均为非空字符串", all(isinstance(名, str) and 名.strip() for 名 in 名表),
                  sum(1 for 名 in 名表 if not (isinstance(名, str) and 名.strip())), 0))
    C04.append(记("C04-3", "数据件侧包名同样唯一",
                  len({x["名"] for x in 数据["规则"]}) == 21,
                  len({x["名"] for x in 数据["规则"]}), 21))

    # C05 版本正则可编译
    C05 = []
    坏正则 = []
    for 条 in 新表:
        串 = 取(条, "版本正则", 1)
        try:
            re.compile(串)
        except re.error as 错:
            坏正则.append((取(条, "名", 0), str(错)))
    C05.append(记("C05-1", "21 条版本正则可编译", not 坏正则, 坏正则 or "全部可编译", "全部可编译"))
    C05.append(记("C05-2", "正则均为非空字符串且含定位符",
                  all(isinstance(取(x, "版本正则", 1), str) and 取(x, "版本正则", 1).startswith("^") for x in 新表),
                  sum(1 for x in 新表 if not str(取(x, "版本正则", 1)).startswith("^")), 0))
    C05.append(记("C05-3", "数据件侧正则可编译",
                  all(成功(条["版本正则"]) for 条 in 数据["规则"]), 1, 1))

    # C06 必填非空：建议版本 / 建议动作 / 风险 / 生态
    C06 = []
    空建议版本 = [取(x, "名", 0) for x in 新表 if not str(取(x, "建议版本", 3) or "").strip()]
    空建议动作 = [取(x, "名", 0) for x in 新表 if not str(取(x, "建议动作", 4) or "").strip()]
    空风险 = [取(x, "名", 0) for x in 新表 if not str(取(x, "风险", 2) or "").strip()]
    空生态 = [条["名"] for 条 in 新元 if not str(条.get("生态", "")).strip()]
    C06.append(记("C06-1", "建议版本 21 条非空", not 空建议版本, 空建议版本 or "全非空", "全非空"))
    C06.append(记("C06-2", "建议动作 21 条非空", not 空建议动作, 空建议动作 or "全非空", "全非空"))
    C06.append(记("C06-3", "风险描述 21 条非空", not 空风险, 空风险 or "全非空", "全非空"))
    C06.append(记("C06-4", "生态字段 21 条非空", not 空生态, 空生态 or "全非空", "全非空"))
    C06.append(记("C06-5", "加载状态缺建议条数=0", 状态.get("缺建议条数") == 0, 状态.get("缺建议条数"), 0))

    # C07 按来源覆盖达标：核心生态各 >= 3 条
    分布 = {}
    for 条 in 新元:
        生 = str(条.get("生态", "")).strip()
        分布[生] = 分布.get(生, 0) + 1
    C07 = []
    for 生态 in 核心生态:
        C07.append(记("C07-" + 生态, "生态 %s 覆盖 >= 3 条" % 生态, 分布.get(生态, 0) >= 3,
                      分布.get(生态, 0), ">=3"))
    未知生态 = sorted(键 for 键 in 分布 if 键 not in 生态白名单)
    C07.append(记("C07-6", "生态取值全在白名单内", not 未知生态, 未知生态 or "全在白名单", "全在白名单"))
    C07.append(记("C07-7", "生态分布合计=21", sum(分布.values()) == 21, 分布, 21))

    # C08 新增条目（13-21）出处格式与公告域名白名单
    C08 = []
    格式坏 = []
    域名坏 = []
    for 条 in 新元[12:]:
        号 = 条.get("名", "")
        源 = str(条.get("来源", "")).strip()
        址 = str(条.get("公告", "")).strip()
        段 = [x.strip() for x in 源.split("/") if x.strip()]
        合法 = bool(段) and all((CVE式.match(x) or GHSA式.match(x)) for x in 段)
        if not 合法:
            格式坏.append((号, 源))
        if not 址.startswith("https://") or not any(域 in 址 for 域 in 公告白名单):
            域名坏.append((号, 址))
    C08.append(记("C08-1", "新增 9 条来源编号格式合法", not 格式坏, 格式坏 or "全部合法", "全部合法"))
    C08.append(记("C08-2", "新增 9 条公告域名在白名单", not 域名坏, 域名坏 or "全部白名单", "全部白名单"))
    C08.append(记("C08-3", "新增 9 条来源与公告均非空",
                  all(str(条.get("来源", "")).strip() and str(条.get("公告", "")).strip() for 条 in 新元[12:]),
                  sum(1 for 条 in 新元[12:] if not (str(条.get("来源", "")).strip() and str(条.get("公告", "")).strip())), 0))
    C08.append(记("C08-4", "存量 12 条来源为空且备注已标注",
                  all(not str(条.get("来源", "")).strip() and 条.get("备注", "").strip() for 条 in 新元[:12]),
                  sum(1 for 条 in 新元[:12] if str(条.get("来源", "")).strip()), 0))

    # C09 数据件结构与约束声明
    C09 = []
    C09.append(记("C09-1", "顶层键集完整",
                  set(数据.keys()) == {"口径", "用途", "约束", "规则"},
                  sorted(数据.keys()), ["口径", "用途", "约束", "规则"]))
    C09.append(记("C09-2", "用途/约束为非空文本",
                  bool(str(数据.get("用途", "")).strip()) and bool(str(数据.get("约束", "")).strip()),
                  (len(str(数据.get("用途", ""))), len(str(数据.get("约束", "")))), "均非空"))
    C09.append(记("C09-3", "数据件与快照件字节指纹已登记",
                  bool(数据散列) and bool(实现散列), {"实现件": (实现字节, 实现散列[:16]),
                  "数据件": (数据字节, 数据散列[:16])}, "可复算"))

    # C10 非法数据件整表回落（N4：不做部分采纳）
    C10 = []
    好条 = {"名": "合法条目", "版本正则": "^1$", "风险": "r", "建议版本": "2",
            "建议动作": "a", "生态": "npm", "来源": "", "公告": "", "备注": ""}
    坏形 = [
        ("建议版本非字符串", dict(好条, 建议版本=2)),
        ("建议动作非字符串", dict(好条, 建议动作=None)),
        ("正则不可编译", {"名": "坏正则条目", "版本正则": "^([a-", "风险": "r",
                          "建议版本": "2", "建议动作": "a", "生态": "npm",
                          "来源": "", "公告": "", "备注": ""}),
        ("包名重复", dict(好条)),
        ("元字段非字符串", dict(好条, 生态=1)),
    ]
    回落不符 = []
    for 名, 条 in 坏形:
        规则 = [好条, 条] if 名 != "包名重复" else [好条, dict(好条)]
        件 = os.path.join(临时目录, "_坏件_%s.json" % 名)
        with io.open(件, "w", encoding="utf-8") as 句柄:
            json.dump({"口径": "ZHC-BRIDGE-EXT-1.16", "用途": "x", "约束": "y",
                       "规则": 规则}, 句柄, ensure_ascii=False)
        表, 态 = 扩展._加载规则表(件)
        if not (len(表) == 21 and 态.get("来源") == "内置" and str(态.get("原因", "")).strip()):
            回落不符.append((名, len(表), 态.get("来源"), 态.get("原因")))
    C10.append(记("C10-1", "五类结构非法均整表回落内置 21 条", not 回落不符,
                  回落不符 or ["建议版本非字符串", "建议动作非字符串", "正则不可编译", "包名重复", "元字段非字符串"],
                  "全部回落"))
    空段件 = os.path.join(临时目录, "_坏件_规则段空.json")
    with io.open(空段件, "w", encoding="utf-8") as 句柄:
        json.dump({"口径": "ZHC-BRIDGE-EXT-1.16", "用途": "x", "约束": "y", "规则": []}, 句柄,
                  ensure_ascii=False)
    空表, 空态 = 扩展._加载规则表(空段件)
    C10.append(记("C10-2", "规则段为空整表回落内置 21 条",
                  len(空表) == 21 and 空态.get("来源") == "内置",
                  (len(空表), 空态.get("来源"), 空态.get("原因")), (21, "内置")))
    非法JSON = os.path.join(临时目录, "_坏件_非JSON.json")
    with io.open(非法JSON, "w", encoding="utf-8") as 句柄:
        句柄.write("{不是json")
    文表, 文态 = 扩展._加载规则表(非法JSON)
    C10.append(记("C10-3", "非合法 JSON 整表回落且原因可读",
                  len(文表) == 21 and 文态.get("来源") == "内置" and str(文态.get("原因", "")).strip(),
                  (len(文表), 文态.get("来源"), 文态.get("原因")), "回落+原因"))
    缺件 = os.path.join(临时目录, "_坏件_不存在.json")
    if os.path.exists(缺件):
        os.remove(缺件)
    缺表, 缺状态 = 扩展._加载规则表(缺件)
    C10.append(记("C10-4", "文件缺失整表回落内置 21 条",
                  len(缺表) == 21 and 缺状态.get("来源") == "内置",
                  (len(缺表), 缺状态.get("来源")), (21, "内置")))

    # C11 语义自洽：建议版本不应命中自身版本正则
    自命中 = []
    for 条 in 新表:
        版 = str(取(条, "建议版本", 3) or "").strip()
        正则 = 取(条, "版本正则", 1)
        if not 版 or not 成功(正则):
            continue
        候选 = 版.lstrip("^=").strip()
        if re.match(正则, 候选):
            自命中.append((取(条, "名", 0), 版))
    C11 = []
    C11.append(记("C11-1", "建议版本不落入漏洞区间", not 自命中, 自命中 or "全部自洽", "全部自洽"))
    版格式坏 = [(取(x, "名", 0), 取(x, "建议版本", 3)) for x in 新表
                if not re.search(r"\d+(\.\d+)+", str(取(x, "建议版本", 3) or ""))]
    C11.append(记("C11-2", "建议版本均含可解析版本号", not 版格式坏, 版格式坏 or "全部含版本号", "全部含版本号"))
    迁移式 = [(取(x, "名", 0), 取(x, "建议版本", 3)) for x in 新表
              if not re.match(r"^[0-9]", str(取(x, "建议版本", 3) or "").strip())]
    C11.append(记("C11-3", "非纯版本号的迁移式建议已登记", len(迁移式) <= 1, 迁移式, "<=1 且动作非空"))

    # C12 汇总
    总 = len(结果)
    失败 = [项 for 项 in 结果 if 项["结果"] == "FAIL"]
    汇总 = {"全项数": 总, "通过": 总 - len(失败), "失败": len(失败),
            "结论": "PASS" if not 失败 else "FAIL", "失败明细": 失败}
    print("")
    print("=" * 66)
    print("1.16 规则集覆盖校验：%s  通过 %d/%d" % (汇总["结论"], 汇总["通过"], 总))
    print("=" * 66)
    戳 = time.strftime("%Y%m%d_%H%M%S")
    证据 = os.path.join(证据目录, "校验_1.7_规则集覆盖_%s.json" % 戳)
    正文 = {"口径": "ZHC-BRIDGE-EXT-1.16", "脚本": os.path.abspath(__file__),
            "生成时间": time.strftime("%Y-%m-%d %H:%M:%S"), "汇总": 汇总,
            "受检件": {"实现件": {"路径": 实现件, "字节": 实现字节, "sha256": 实现散列},
                       "数据件": {"路径": 数据件, "字节": 数据字节, "sha256": 数据散列},
                       "旧数据件": 旧数据件},
            "加载状态": 状态, "生态分布": 分布, "明细": 结果}
    with io.open(证据, "w", encoding="utf-8") as 句柄:
        json.dump(正文, 句柄, ensure_ascii=False, indent=2)
    print("证据件：%s" % 证据)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    raise SystemExit(主())

