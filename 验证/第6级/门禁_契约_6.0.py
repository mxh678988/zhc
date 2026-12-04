# -*- coding: utf-8 -*-
"""门禁 契约_6.0 · 第6级能力扩展后端契约一致性

判定对象：方案\契约_6.0_能力扩展.json（+ 同名 .md） ↔ 桥\zhc_bridge_ext.py
判定方式：契约声明与实现双向核对 + 每条声明实测（缺参/边界/偏差现状）。
全部通过退出码 0，任一失败退出码 1。
证据落地：方案\门禁数据\门禁_契约_6.0_<时间戳>.json

设计原则：
  1. 只读断言，不改工程既有件；写盘只落 temp\门禁_契约_6.0\ 与 方案\门禁数据\。
  2. 契约优先：任何「契约说 A、实现做 B」都记 FAIL，不允许以实现为准静默改契约。
  3. 已修正缺陷（原 A-1~A-4）按「1.1 修正后行为」实测，验证契约如实登记修正确认，不做价值判断放水。
"""
import ast
import hashlib
import importlib.util
import io
import json
import os
import sys
import time
import traceback

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
扩展件 = os.path.join(根, "桥", "zhc_bridge_ext.py")
契约件 = os.path.join(根, "方案", "契约_6.0_能力扩展.json")
契约MD = os.path.join(根, "方案", "契约_6.0_能力扩展.md")
临时区 = os.path.join(根, "temp", "门禁_契约_6.0")
证据区 = os.path.join(根, "方案", "门禁数据")
时刻 = time.strftime("%Y%m%d_%H%M%S")

明细 = []


def 记(组, 用例, 通过, 实测, 期望=""):
    明细.append({"组": 组, "用例": 用例, "通过": bool(通过),
                 "实测": str(实测)[:300], "期望": str(期望)[:200]})


def 载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def 调(mod, 模块, 方法, 参数=None):
    return mod.处理({"版本": "1.0", "模块": 模块, "方法": 方法, "参数": 参数 or {}})


def 码(resp):
    return (resp.get("错误") or {}).get("码")


def 结果(resp):
    return resp.get("结果") if resp.get("成功") else None


def 顶层参数键(源码):
    """静态扫描每个方法体内 参数.get("键") 的键名集合。"""
    tree = ast.parse(源码)
    出 = {}
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in 实现名集:
            键 = set()
            for x in ast.walk(n):
                if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "get":
                    if isinstance(x.func.value, ast.Name) and x.func.value.id == "参数" and x.args:
                        a = x.args[0]
                        if isinstance(a, ast.Constant) and isinstance(a.value, str):
                            键.add(a.value)
            出[n.name] = 键
    return 出


实现名集 = set()


def 主流程():
    if not os.path.isfile(扩展件):
        print("[门禁契约6.0] 扩展件缺失：%s" % 扩展件)
        return 1
    ext = 载入(扩展件, "zhc_bridge_ext")
    os.makedirs(临时区, exist_ok=True)
    os.makedirs(证据区, exist_ok=True)

    # ---------- 组1 契约文件与来源指纹 ----------
    if not os.path.isfile(契约件):
        记("契约文件", "契约 JSON 存在", False, 契约件)
        return 收尾(ext)
    原文 = io.open(契约件, "r", encoding="utf-8").read()
    try:
        契约 = json.loads(原文)
        记("契约文件", "契约 JSON 可解析", True, "解析成功，%d 字符" % len(原文))
    except ValueError as e:
        记("契约文件", "契约 JSON 可解析", False, str(e))
        return 收尾(ext)

    必需键 = ["契约名", "口径", "生成时刻", "来源", "①协议面", "②写盘守卫", "③错误码表", "④方法表", "⑤已修正缺陷", "⑥冻结口径", "门禁核对"]
    缺 = [k for k in 必需键 if k not in 契约]
    记("契约文件", "顶层必需键齐备", not 缺, "缺 %s" % 缺 if 缺 else "11 键齐备", "缺项为空")

    raw = open(扩展件, "rb").read()
    基线件 = os.path.join(根, "验证", "第6级", "基线_契约_1.1_方法切片.json")
    基线 = json.load(io.open(基线件, encoding="utf-8")).get("来源", {}) if os.path.isfile(基线件) else {}
    真实 = {"字节": len(raw), "行数": raw.decode("utf-8").count("\n") + 1,
            "SHA256": hashlib.sha256(raw).hexdigest()}
    记("契约文件", "来源 SHA256 = 1.1 冻结基线",
     契约["来源"].get("SHA256") == 基线.get("SHA256"), 契约["来源"].get("SHA256"), 基线.get("SHA256"))
    记("契约文件", "来源字节/行数 = 1.1 冻结基线",
     (契约["来源"].get("字节"), 契约["来源"].get("行数")) == (基线.get("字节"), (基线.get("行数") or 0) + 1),
     "%s/%s" % (契约["来源"].get("字节"), 契约["来源"].get("行数")),
     "%s/%s" % (基线.get("字节"), (基线.get("行数") or 0) + 1))

    方法条 = 契约.get("④方法表") or []
    记("契约文件", "方法表项数 = 12", len(方法条) == 12, len(方法条), 12)
    记("契约文件", "第三方依赖 = 0", 契约["来源"].get("第三方依赖") == 0, 契约["来源"].get("第三方依赖"), 0)

    md = io.open(契约MD, "r", encoding="utf-8").read() if os.path.isfile(契约MD) else ""
    标题数 = md.count("\n### ")
    记("契约文件", "契约 MD 存在且 12 个方法小节", bool(md) and 标题数 >= 12, "MD 字节 %d，方法小节 %d" % (len(md.encode("utf-8")), 标题数), "≥12")

    # ---------- 组2 方法集合双向一致 ----------
    契集合 = {(m["模块"], m["方法"]) for m in 方法条}
    实集合 = set(ext.方法表.keys())
    记("方法集合", "契约 ⊆ 实现", 契集合.issubset(实集合), "契约多出 %s" % sorted(契集合 - 实集合), "无多出")
    多出 = 实集合 - 契集合
    # 1.8 起：后续契约改为自动扫描 方案\契约_*.json 全量并集，免去每版手工追加（口径升级见 1.8 台账）
    已登记 = set()
    登记来源 = []
    for 名 in sorted(os.listdir(os.path.join(根, "方案"))):
        if not (名.startswith("契约_") and 名.endswith(".json")):
            continue
        try:
            登记 = json.load(io.open(os.path.join(根, "方案", 名), encoding="utf-8")).get("④方法表") or []
        except (ValueError, OSError):
            continue
        for m in 登记:
            if m.get("模块") and m.get("方法"):
                已登记.add((m["模块"], m["方法"]))
        登记来源.append(名)
    记("方法集合", "实现 ⊆ 契约 ∪ 全部后续契约（自动扫描）", 多出.issubset(已登记),
       "实现多出未登记 %s" % sorted(多出 - 已登记), "无多出；已扫描 %d 份契约" % len(登记来源))

    名对 = all(ext.方法表[(m["模块"], m["方法"])].__name__ == m["实现"] for m in 方法条 if (m["模块"], m["方法"]) in ext.方法表)
    记("方法集合", "契约『实现』字段 = 真实函数名", 名对, "逐条比对 12 项", "全部一致")

    实现名集.update(m["实现"] for m in 方法条)
    源码 = 原文_源码 = io.open(扩展件, "r", encoding="utf-8").read()
    扫键 = 顶层参数键(源码)

    # ---------- 组3 参数名 ↔ 源码消费一致 ----------
    辅助消费 = {"表": "_取表", "路径": "_取路径"}
    增量参数 = {}

    def _增量名集(条):
        """契约参数占位：dict 列表取 名 首段；文本形态取 ``/ 追加段`` 与 repr 内的 名。"""
        出 = set()
        参 = 条.get("参数")
        if isinstance(参, list):
            for p in 参:
                if isinstance(p, dict):
                    出.add(str(p.get("名") or "").split(".")[0])
        elif isinstance(参, str):
            文 = 参
            if "/" in 文:
                for 片 in 文.split("/"):
                    片 = 片.strip()
                    if 片 and len(片) <= 12 and " " not in 片 and not all(ord(c) < 128 for c in 片):
                        出.add(片.split(".")[0])
            for 片 in 文.split("'名': '")[1:]:
                出.add(片.split("'", 1)[0].split(".")[0])
        return {x for x in 出 if x}

    for 增件名 in ("契约_6.1_能力扩展.json", "契约_6.2_能力扩展.json"):
        增件 = os.path.join(根, "方案", 增件名)
        if not os.path.isfile(增件):
            continue
        try:
            for m in json.load(io.open(增件, encoding="utf-8")).get("④方法表") or []:
                增量参数.setdefault((m["模块"], m["方法"]), set()).update(_增量名集(m))
        except ValueError:
            continue
    不符 = []
    for m in 方法条:
        契名 = {p["名"].split(".")[0] for p in m.get("参数") or []}
        契名 = 契名 | 增量参数.get((m["模块"], m["方法"]), set())
        实键 = 扫键.get(m["实现"], set())
        if not 实键.issubset(契名):
            不符.append("%s: 源码消费 %s 未被契约声明" % (m["方法"], sorted(实键 - 契名)))
    记("参数面", "每个方法：源码顶层消费键 ⊆ 契约参数名（含 6.1 增量）", not 不符,
       不符 or "12 项全部覆盖", "无未声明键")

    表方法 = [m["方法"] for m in 方法条 if any(p["名"] == "表" for p in m.get("参数") or [])]
    记("参数面", "『表』仅由 _取表 辅助消费且限于页面/办公",
     表方法 == ["导出交互", "报表汇总"] and "def _取表(" in 源码,
     "表方法=%s，_取表存在=%s" % (表方法, "def _取表(" in 源码), "['导出交互', '报表汇总'] 且存在")

    嵌套 = [p["名"] for m in 方法条 for p in (m.get("参数") or []) if "." in p["名"]]
    记("参数面", "嵌套参数以『父.子』命名且父键在源码出现",
     all(("交互.get(\"页大小\")" in 源码) for n in 嵌套 if n == "交互.页大小") or not 嵌套,
     "嵌套参数 %s" % 嵌套, "页大小 由 交互 承载")

    # ---------- 组4 错误码面 ----------
    契码 = set(契约.get("③错误码表") or {})
    记("错误码", "契约错误码表 6 码齐备", 契码 == {"B001", "B002", "B003", "B004", "B005", "B006"}, sorted(契码), "B001~B006")
    越界 = sorted({c for m in 方法条 for c in m.get("错误码") or [] if c not in 契码})
    记("错误码", "各方法声明码 ⊆ 契约码表", not 越界, 越界 or "无越界码", "无越界")

    记("错误码", "未知方法 → B001", 码(调(ext, "安全", "不存在的方法")) == "B001", 码(调(ext, "安全", "不存在的方法")), "B001")
    记("错误码", "版本不符 → B002", 码(ext.处理({"版本": "9.9", "模块": "扩展", "方法": "版本"})) == "B002",
     码(ext.处理({"版本": "9.9", "模块": "扩展", "方法": "版本"})), "B002")
    记("错误码", "请求非对象 → B002", 码(ext.处理([1, 2])) == "B002", 码(ext.处理([1, 2])), "B002")
    记("错误码", "参数非对象 → B004", 码(ext.处理({"版本": "1.0", "模块": "扩展", "方法": "版本", "参数": []})) == "B004",
     码(ext.处理({"版本": "1.0", "模块": "扩展", "方法": "版本", "参数": []})), "B004")
    记("错误码", "写系统保护区 → B006", 码(调(ext, "页面", "导出交互", {"表": {"列": ["A"], "行": [[1]]}, "路径": r"C:\Windows\a.html"})) == "B006",
     码(调(ext, "页面", "导出交互", {"表": {"列": ["A"], "行": [[1]]}, "路径": r"C:\Windows\a.html"})), "B006")
    记("错误码", "写凭据目录 → B006", 码(调(ext, "办公", "报表汇总", {"表": {"列": ["A", "B"], "行": [["x", 1]]}, "分组列": "A",
                                        "聚合": [{"列": "B", "方式": "合计"}], "路径": os.path.join(os.path.expanduser("~"), ".ssh", "a.csv")})) == "B006",
     "写入 .ssh 目录", "B006")

    # ---------- 组5 缺参实测（逐方法） ----------
    缺参键 = {1: "口令", 2: "口令", 3: "口令/盐/散列", 4: "行或路径", 5: "配置", 6: "依赖",
            7: "表", 8: "表", 9: "名称", 10: "清单或路径", 11: "入口", 12: None}
    for m in 方法条:
        r = 调(ext, m["模块"], m["方法"], {})
        if m["方法"] == "版本":
            记("缺参实测", "版本(空参数) → 成功", r.get("成功") is True, r.get("口径") or 码(r), "成功")
        else:
            应 = m.get("错误码") or ["B004"]
            期 = "B004" if "B004" in 应 else 应[0]
            记("缺参实测", "%s 空参数 → %s" % (m["方法"], 期), 码(r) == 期, 码(r), 期)

    # ---------- 组6 参数边界实测 ----------
    表好 = {"列": ["部门", "金额"], "行": [["A", 10], ["A", 20], ["B", 5]]}
    用例 = [
        ("口令评估 空串 → B004", ("安全", "口令评估", {"口令": ""}), "B004"),
        ("口令散列 轮数 9999 → B004", ("安全", "口令散列", {"口令": "Abc12345!", "轮数": 9999}), "B004"),
        ("口令散列 轮数 600001 → B004", ("安全", "口令散列", {"口令": "Abc12345!", "轮数": 600001}), "B004"),
        ("口令散列 轮数非整数 → B004", ("安全", "口令散列", {"口令": "Abc12345!", "轮数": "abc"}), "B004"),
        ("口令散列 盐奇数长度 → B004", ("安全", "口令散列", {"口令": "Abc12345!", "盐": "0123456789abcde"}), "B004"),
        ("口令核验 缺散列 → B004", ("安全", "口令核验", {"口令": "Abc12345!", "盐": "0011223344556677"}), "B004"),
        ("日志审计 行/路径皆缺 → B004", ("安全", "日志审计", {}), "B004"),
        ("日志审计 行非数组 → B004", ("安全", "日志审计", {"行": "abc"}), "B004"),
        ("配置基线 非对象 → B004", ("安全", "配置基线", {"配置": []}), "B004"),
        ("依赖核查 元素缺名 → B004", ("安全", "依赖核查", {"依赖": [{"版本": "1.0"}]}), "B004"),
        ("页面 表无行 → B004", ("页面", "导出交互", {"表": {"列": ["A"], "行": []}}), "B004"),
        ("页面 交互非对象 → B004", ("页面", "导出交互", {"表": 表好, "交互": "x"}), "B004"),
        ("页面 页大小非整数 → B004", ("页面", "导出交互", {"表": 表好, "交互": {"页大小": "x"}}), "B004"),
        ("办公 分组列不存在 → B004", ("办公", "报表汇总", {"表": 表好, "分组列": "不存在", "聚合": [{"列": "金额", "方式": "合计"}]}), "B004"),
        ("办公 聚合方式非法 → B004", ("办公", "报表汇总", {"表": 表好, "分组列": "部门", "聚合": [{"列": "金额", "方式": "中位数"}]}), "B004"),
        ("清单生成 版本非三段 → B004", ("应用", "清单生成", {"名称": "demo", "版本": "1.0", "文件": [扩展件]}), "B004"),
        ("清单生成 文件不存在 → B004", ("应用", "清单生成", {"名称": "demo", "版本": "1.0.0", "文件": [os.path.join(临时区, "不存在.bin")]}), "B004"),
        ("清单生成 依赖非数组 → B004", ("应用", "清单生成", {"名称": "demo", "版本": "1.0.0", "文件": [扩展件], "依赖": "x"}), "B004"),
        ("运行自检 入口位于系统保护区 → B006", ("应用", "运行自检", {"入口": r"C:\Windows\notepad.exe"}), "B006"),
    ]
    for 名, (模, 法, 参), 期 in 用例:
        got = 码(调(ext, 模, 法, 参))
        记("边界实测", 名, got == 期, got, 期)

    坏JSON = os.path.join(临时区, "坏清单.txt")
    io.open(坏JSON, "w", encoding="utf-8").write("这不是 JSON")
    got = 码(调(ext, "应用", "打包核查", {"路径": 坏JSON}))
    记("边界实测", "打包核查 清单非 JSON → B004", got == "B004", got, "B004")

    # ---------- 组7 正向路径 ----------
    r = 结果(调(ext, "安全", "口令散列", {"口令": "Abc12345!xyz"}))
    记("正向", "口令散列 结果字段齐备", bool(r) and len(r.get("散列") or "") == 64 and r.get("明文落盘") is False and r.get("轮数") == 120000,
     r and {"散列位数": r.get("散列位数"), "轮数": r.get("轮数"), "明文落盘": r.get("明文落盘")}, "64 位散列 / 120000 / False")
    验 = 结果(调(ext, "安全", "口令核验", {"口令": "Abc12345!xyz", "盐": r["盐"], "散列": r["散列"]})) if r else None
    记("正向", "口令核验 一致=true", bool(验) and 验.get("一致") is True, 验, "一致")
    验错 = 结果(调(ext, "安全", "口令核验", {"口令": "错的", "盐": r["盐"], "散列": r["散列"]})) if r else None
    记("正向", "口令核验 错口令 一致=false", bool(验错) and 验错.get("一致") is False, 验错, "不一致")

    页路径 = os.path.join(临时区, "契约_交互页.html")
    r = 结果(调(ext, "页面", "导出交互", {"表": 表好, "标题": "契约门禁", "路径": 页路径}))
    记("正向", "页面导出 写盘且零外链", bool(r) and r.get("外部依赖") == 0 and os.path.isfile(页路径) and r.get("行数") == 3,
     r and {"外部依赖": r.get("外部依赖"), "行数": r.get("行数"), "字节": r.get("字节")}, "外部依赖 0 / 行数 3")
    if os.path.isfile(页路径):
         页文本 = io.open(页路径, "r", encoding="utf-8").read()
         记("正向", "页面导出 无 http(s) 外链", "http://" not in 页文本 and "https://" not in 页文本,
          "外链计数 %d" % (页文本.count("http://") + 页文本.count("https://")), 0)

    r = 结果(调(ext, "办公", "报表汇总", {"表": 表好, "分组列": "部门", "聚合": [{"列": "金额", "方式": "合计"}, {"列": "金额", "方式": "均值"}]}))
    记("正向", "报表汇总 分组数=2 且列名合规",
     bool(r) and r.get("分组数") == 2 and [c["名"] for c in r["表"]["列"]] == ["部门", "金额_合计", "金额_均值"],
     r and {"分组数": r.get("分组数"), "列": [c["名"] for c in r["表"]["列"]]}, "2 组 / 部门+两聚合列")

    清 = 结果(调(ext, "应用", "清单生成", {"名称": "契约门禁", "版本": "1.2.3", "文件": [扩展件],
                                          "路径": os.path.join(临时区, "契约清单.json")}))
    记("正向", "清单生成 口径/摘要/总字节",
     bool(清) and 清.get("口径") == "ZHC-APP-1.0" and 清.get("总字节") == 真实["字节"] and len(清["文件"][0]["摘要"]) == 64,
     清 and {"口径": 清.get("口径"), "总字节": 清.get("总字节"), "摘要长": len(清["文件"][0]["摘要"])}, "ZHC-APP-1.0 / 总字节=扩展件字节 / 64 位摘要")
    核 = 结果(调(ext, "应用", "打包核查", {"清单": 清})) if 清 else None
    记("正向", "打包核查 7 项且未签名如实未通过",
     bool(核) and 核.get("检查项数") == 7 and "已签名" in (核.get("未通过") or []),
     核 and {"项数": 核.get("检查项数"), "未通过": 核.get("未通过"), "结论": 核.get("结论")}, "7 项 / 未通过含已签名")

    r = 结果(调(ext, "应用", "运行自检", {"入口": 扩展件}))
    记("正向", "运行自检 存在且非空 → 通过", bool(r) and r.get("存在") is True and r.get("结论") == "通过" and r.get("空文件") is False,
     r and {"存在": r.get("存在"), "结论": r.get("结论"), "形态": r.get("形态")}, "通过")

    r = 结果(调(ext, "安全", "配置基线", {"配置": {"调试模式": False, "默认口令": False, "明文密钥": False, "目录列举": False,
                                                 "允许来源": "https://a.com", "最低TLS": "1.2", "日志留存天": 30, "最小权限": True}}))
    记("正向", "配置基线 全合规 → 通过", bool(r) and r.get("结论") == "通过" and not r.get("未通过"), r and r.get("结论"), "通过")

    # ---------- 组8 原已知偏差：1.1 修正后行为实测 ----------
    r = 调(ext, "安全", "口令核验", {"口令": "x1234567", "盐": "0011223344556677", "散列": "00", "轮数": 5000})
    记("修正A-1", "口令核验 轮数 5000 越界 → B004（与 散列 对称）", 码(r) == "B004",
     结果(r) and 结果(r).get("一致"), "B004")
    r = 调(ext, "安全", "口令核验", {"口令": "x1234567", "盐": "0011223344556677", "散列": "00", "轮数": 600001})
    记("修正A-1", "口令核验 轮数 600001 越界 → B004", 码(r) == "B004", 结果(r) and 结果(r).get("一致"), "B004")
    r = 调(ext, "安全", "口令核验", {"口令": "x1234567", "盐": "0011223344556677", "散列": "00", "轮数": 120000})
    记("修正A-1", "口令核验 轮数 120000 区间内 → 正常返回一致字段",
     r.get("成功") is True and "一致" in (结果(r) or {}), 结果(r) and 结果(r).get("一致"), "成功且有『一致』")

    二进 = os.path.join(临时区, "随机样本.bin")
    open(二进, "wb").write(bytes([0x89, 0x50, 0x4E, 0x47, 0xF0, 0x00]))
    r = 结果(调(ext, "应用", "运行自检", {"入口": 二进}))
    记("修正A-2", "非文本二进制 → 形态『未知』（不再误判文本源码）", bool(r) and r.get("形态") == "未知",
     r and r.get("形态"), "未知")
    文本件 = os.path.join(临时区, "纯文本样本.txt")
    io.open(文本件, "w", encoding="utf-8").write("中文文本行\n")
    r = 结果(调(ext, "应用", "运行自检", {"入口": 文本件}))
    记("修正A-2", "UTF-8 纯文本 → 仍判『文本源码』", bool(r) and r.get("形态") == "文本源码",
     r and r.get("形态"), "文本源码")

    r = 调(ext, "安全", "日志审计", {"行": ["failed login"], "阈值": 0})
    记("修正A-3", "日志审计 阈值 0 越界 → B004（不再回落 3）", 码(r) == "B004", 结果(r) and 结果(r).get("阈值"), "B004")
    r = 调(ext, "安全", "日志审计", {"行": ["failed login"], "阈值": 100000})
    记("修正A-3", "日志审计 阈值 100000 越界 → B004", 码(r) == "B004", 结果(r) and 结果(r).get("阈值"), "B004")

    r = 调(ext, "安全", "口令散列", {"口令": "Abc12345!", "轮数": 0})
    记("修正A-4", "口令散列 轮数 0 → B004（不再回落 120000）", 码(r) == "B004", 结果(r) and 结果(r).get("轮数"), "B004")
    r = 结果(调(ext, "页面", "导出交互", {"表": {"列": ["A"], "行": [[1]]}, "交互": {"页大小": 0}}))
    记("修正A-4", "页面 页大小显式 0 → 钳制为 1（不再回落 20）", bool(r) and r.get("页大小") == 1,
     r and r.get("页大小"), 1)
    r = 结果(调(ext, "页面", "导出交互", {"表": {"列": ["A"], "行": [[1]]}, "交互": {"页大小": 500}}))
    记("修正A-4", "页面 页大小 500 → 钳制为 200", bool(r) and r.get("页大小") == 200, r and r.get("页大小"), 200)

    修 = {a["编号"] for a in 契约.get("⑤已修正缺陷") or []}
    记("缺陷登记", "契约登记 A-1~A-4 四项修正",修 == {"A-1", "A-2", "A-3", "A-4"}, sorted(修), "A-1~A-4")

    # ---------- 组9 台账登记 ----------
    台账件 = os.path.join(根, "方案", "台账条目_ZHC-BRIDGE-EXT-1.1.json")
    if os.path.isfile(台账件):
        台 = json.loads(io.open(台账件, "r", encoding="utf-8").read())
        记("台账", "台账条目与 1.1 冻结基线一致",
         台.get("实现", {}).get("SHA256") == 基线.get("SHA256") and 台.get("实现", {}).get("字节") == 基线.get("字节"),
         台.get("实现", {}).get("SHA256"), 基线.get("SHA256"))
        台12件 = os.path.join(根, "方案", "台账条目_ZHC-BRIDGE-EXT-1.2.json")
        台最新 = None
        台最新名 = ""
        # 1.7 起：候选版本改为自动扫描方案目录取最高版本，免去每版手工扩元组（口径升级见 1.7 台账）
        候选表 = []
        for 名 in os.listdir(os.path.join(根, "方案")):
            if not (名.startswith("台账条目_ZHC-BRIDGE-EXT-") and 名.endswith(".json")):
                continue
            版 = 名[len("台账条目_ZHC-BRIDGE-EXT-"):-len(".json")]
            try:
                键 = tuple(int(x) for x in 版.split("."))
            except ValueError:
                键 = (0,)
            候选表.append((键, 版))
        for 键, 版 in sorted(候选表, reverse=True):
            候选件 = os.path.join(根, "方案", "台账条目_ZHC-BRIDGE-EXT-%s.json" % 版)
            if os.path.isfile(候选件):
                台最新 = json.loads(io.open(候选件, "r", encoding="utf-8").read())
                台最新名 = 版
                break
        if 台最新 is not None:
            锚对 = set()
            锚签 = []
            for 名 in sorted(os.listdir(os.path.join(根, "验证", "第6级"))):
                if not (名.startswith("快照_") and 名.endswith("_前_zhc_bridge_ext.py")):
                    continue
                件 = os.path.join(根, "验证", "第6级", 名)
                锚对.add((hashlib.sha256(io.open(件, "rb").read()).hexdigest(), os.path.getsize(件)))
                锚签.append(名.split("_")[1])
            声纹 = 台最新.get("实现", {}).get("SHA256")
            声节 = 台最新.get("实现", {}).get("字节")
            记("台账", "%s 台账实现指纹 = 当前实现实算 或 任一版前冻结快照实算（锚 %s）"
             % (台最新名, "/".join(锚签) or "无"),
             (声纹, 声节) in (锚对 | set([(真实["SHA256"], 真实["字节"])])),
             声纹, "%s | 锚%s" % (真实["SHA256"][:16], ",".join(sorted(x[0][:8] for x in 锚对))))
        else:
            记("台账", "1.2 台账条目尚不存在（未冻结，允许）", True, "缺省跳过", "未冻结")
        记("台账", "状态为『已冻结』且指向 1.1 冻结公告",
         台.get("状态") == "已冻结" and "ZHC-BRIDGE-EXT-1.1" in str(台.get("冻结公告") or ""),
         台.get("状态"), "已冻结")
        记("台账", "契约指纹与磁盘一致",
         台.get("契约", {}).get("JSON", {}).get("SHA256") == hashlib.sha256(open(契约件, "rb").read()).hexdigest(),
         "契约 JSON SHA256 比对", "一致")
    else:
        记("台账", "台账条目存在", False, 台账件, "存在")

    return 收尾(ext)


def 收尾(ext):
    总 = len(明细)
    过 = sum(1 for d in 明细 if d["通过"])
    失败 = [d for d in 明细 if not d["通过"]]
    证据 = {
        "门禁": "契约_6.0 · 第6级能力扩展后端契约一致性",
        "时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "断言总数": 总, "通过": 过, "失败": len(失败),
        "结论": "PASS" if not 失败 else "FAIL",
        "契约": 契约件, "实现": 扩展件,
        "明细": 明细,
    }
    出 = os.path.join(证据区, "门禁_契约_6.0_%s.json" % 时刻)
    io.open(出, "w", encoding="utf-8", newline="\n").write(json.dumps(证据, ensure_ascii=False, indent=1) + "\n")
    print("[门禁契约6.0] %d/%d PASS  失败 %d" % (过, 总, len(失败)))
    for d in 失败:
        print("  FAIL [%s] %s | 实测=%s | 期望=%s" % (d["组"], d["用例"], d["实测"], d["期望"]))
    print("[证据] %s" % 出)
    return 0 if not 失败 else 1


if __name__ == "__main__":
    try:
        sys.exit(主流程())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
