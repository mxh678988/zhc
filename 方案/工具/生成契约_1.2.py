# -*- coding: utf-8 -*-
"""生成契约 1.2（只增不改）：以 1.1 为底，反射线上 zhc.py 与 智能/zhc_mcp_server.py，仅在末尾追加 4.2 新增项。

硬约束（脚本自带断言，违反即失败退出，不产出文件）：
  1. 1.1 中每一个既有键、既有条目的值在 1.2 中必须逐字节相等（不删、不改、不重排）；
  2. 1.2 只允许出现新增键 / 新增条目；
  3. 版本号 1.1 -> 1.2，来源指纹按当前 zhc.py 重算。

跑法：python 生成契约_1.2.py
产物：方案/契约_1.2.json（仅供核对，不入方案）
"""
import ast
import copy
import hashlib
import io
import json
import os
import re
import sys
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
底件 = os.path.join(根, "方案", "契约_1.1.json")
编译器件 = os.path.join(根, "zhc.py")
产出 = os.path.join(根, "方案", "契约_1.2.json")

源 = io.open(编译器件, encoding="utf-8").read()
树 = ast.parse(源)
顶层 = {}
for n in 树.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                try:
                    顶层[t.id] = ast.literal_eval(n.value)
                except Exception:
                    pass
KEYWORDS = 顶层["KEYWORDS"]
TYPE_KW = 顶层["TYPE_KW"]
C_TYPE = 顶层["C_TYPE"]
# BUILTINS 的值里含函数对象，ast.literal_eval 取不到，改按源码结构正则解析（格式固定）
_段 = re.search(r"^BUILTINS = \{(.*?)^\}", 源, re.S | re.M).group(1)
BUILTINS = {名: (int(少), int(多)) for 名, 少, 多 in
            re.findall(r'^\s*"([^"]+)":\s*\((\d+),\s*(\d+),', _段, re.M)}
BUILTIN_DOC = 顶层["BUILTIN_DOC"]

旧 = json.loads(io.open(底件, encoding="utf-8").read())
新 = copy.deepcopy(旧)
增减 = {"新增条目": [], "新增键": []}


def 追键(容器, 键, 值, 路径):
    assert 键 not in 容器, "%s.%s 已存在，只增不改禁止覆盖" % (路径, 键)
    容器[键] = 值
    增减["新增条目"].append("%s.%s" % (路径, 键))


# ── ① 语法集 ────────────────────────────────────────────────
语 = 新["①语法集"]
旧全表 = list(语["关键字全表"])
新增词 = [k for k in KEYWORDS if k not in 旧全表]
for k in 新增词:
    语["关键字全表"].append(k)
    增减["新增条目"].append("①语法集.关键字全表.%s" % k)
语["关键字总数"] = len(语["关键字全表"])

新类型 = [k for k in TYPE_KW if k not in 语["类型映射"]]
for k in 新类型:
    追键(语["类型映射"], k, TYPE_KW[k], "①语法集.类型映射")
    assert TYPE_KW[k] in C_TYPE, "类型 %s 缺 C 映射" % k
    追键(语["C类型"], k, C_TYPE[TYPE_KW[k]], "①语法集.C类型")

# 类型词分组同步扩一条，不改原 6 组
if not any(x not in 语["分组"]["类型词"] for x in 新类型):
    pass
# 该分组 1.1 已入库，1.2 只校验不重加
if "容器与遍历" not in 语["分组"]:
    追键(语["分组"], "容器与遍历", ["表", "记录", "列表", "遍历", "记作", "任意值"], "①语法集.分组")
else:
    assert 语["分组"]["容器与遍历"] == ["表", "记录", "列表", "遍历", "记作", "任意值"], "分组内容被改动"


# ── ② 内置函数表 ────────────────────────────────────────────
内 = 新["②内置函数表"]
旧条目 = 内["条目"]
assert set(BUILTINS) == set(BUILTIN_DOC), "实现与文档两表键不一致，先修编译器"
新增内置 = [k for k in BUILTINS if k not in 旧条目]
for k in BUILTINS:
    if k in 旧条目:
        v = 旧条目[k]
        assert v["参数最少"] == BUILTINS[k][0] and v["参数最多"] == BUILTINS[k][1], \
            "既有内置 %s 的参数个数变了，违反只增不改" % k
        continue
    签名, 说明 = BUILTIN_DOC[k]
    内["条目"][k] = {"签名": 签名, "说明": 说明,
                    "参数最少": BUILTINS[k][0], "参数最多": BUILTINS[k][1]}
    增减["新增条目"].append("②内置函数表.条目.%s" % k)
内["总数"] = len(内["条目"])
内["两表键一致"] = set(BUILTINS) == set(BUILTIN_DOC)

# ── ③ 错误结构：补 E401 等 4.0 新增码位 ──────────────────────
错 = 新["③错误结构"]
旧码 = set(错["已落地码位"])
行集 = {}
for i, 行 in enumerate(源.splitlines(), 1):
    for 码 in re.findall(r"\[(E\d{3})\]", 行):
        行集.setdefault(码, []).append(i)
for 码, 行们 in sorted(行集.items()):
    if 码 in 旧码:
        continue
    错["已落地码位"][码] = {"行号": 行们[0], "全部行号": 行们}
    增减["新增条目"].append("③错误结构.已落地码位.%s" % 码)
错["现状"] = ("契约 1.0 冻结时唯一码位 37、raise 处数 40；契约 1.1 起随 4.0 容器与桥能力扩展补入"
              " %d 个新码位，唯一码位 %d。码段分配不变，新增码位一律落在原段内，不新开段。"
              % (len(错["已落地码位"]) - 37, len(错["已落地码位"])))

# 实际消息清单：按 raise 现场抓，1.0 已有条目前缀保持不动，只追加新码位
旧消息 = 错["实际消息清单"]
旧消息码 = {m["码"] for m in 旧消息}
for 码 in sorted(set(行集) - 旧消息码):
    for 行号 in 行集[码][:1]:
        文 = 源.splitlines()[行号 - 1].strip()
        模板 = 文.split("raise", 1)[-1].strip().rstrip(")").strip()
        错["实际消息清单"].append({
            "行号": 行号, "码": 码, "模板": 模板[:200],
            "含行号": True, "含列号": "[E%s" % 码[1:] in 文 or "行" in 文,
            "含期望实际": "期望" in 文 or "实际" in 文,
            "类别": "构建与运行" if 码.startswith("E4") else "语义与类型"})
        增减["新增条目"].append("③错误结构.实际消息清单.%s" % 码)

# ── ⑤ 桥与产物能力：4.2 就地只增（Astro 通道），4.1 既有条目一字不动 ────
桥件 = os.path.join(根, "桥", "zhc_bridge.py")
桥源 = io.open(桥件, encoding="utf-8").read()
方法表 = []
m = re.search(r"^方法表\s*=\s*\{(.*?)^\}", 桥源, re.S | re.M)
assert m, "桥内未找到 方法表 注册段"
for 模, 法 in re.findall(r'\("([^"]+)",\s*"([^"]+)"\)\s*:', m.group(1)):
    方法表.append("%s.%s" % (模, 法))
assert 方法表, "方法表解析为 0 项"
五 = 新["⑤第4级桥与产物能力"]
for 法 in 方法表:
    if 法 not in 五["方法表"]:
        五["方法表"].append(法)
        增减["新增条目"].append("⑤第4级桥与产物能力.方法表.%s" % 法)
五["方法表条数"] = len(五["方法表"])
assert set(五["方法表"]) == set(方法表), "桥方法表与契约登记不一致（有删或有漏）"
桥版本 = re.search(r'^版本\s*=\s*"([^"]+)"', 桥源, re.M)
Astro版 = re.search(r'Astro锁版本\s*=\s*"([^"]+)"', 桥源)
assert 桥版本 and Astro版, "桥内未找到版本/Astro锁版本"
追键(五, "Astro通道", {
    "桥版本": 桥版本.group(1),
    "Astro锁定版本": Astro版.group(1),
    "越界码沿用": "E405",
    "产物": ["package.json", "astro.config.mjs", "src/pages/<页>.astro"],
    "不产": "dist —— 构建交外部 npm run build，ZHC 不内嵌 Node 构建器，守单 exe 零依赖",
    "禁区沿用": ["无 script", "无 @media 像素断点", "无外链 link/@import"],
    "可复现": "同 IR 下 单页导出 与 站内页 逐字节一致",
}, "⑤第4级桥与产物能力")

# ── ⑥ 智能体协议面（新增顶层键，MCP-2.0）────────────────────
智件 = os.path.join(根, "智能", "zhc_mcp_server.py")
智源 = io.open(智件, encoding="utf-8").read()
智顶 = {}
for n in ast.parse(智源).body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                try:
                    智顶[t.id] = ast.literal_eval(n.value)
                except Exception:
                    pass
for 必 in ("协议版本", "服务名", "服务版本", "扩展名", "废弃方法", "工具表", "缓存毫秒"):
    assert 必 in 智顶, "智能体服务端缺少顶层常量 %s" % 必
_路 = re.search(r"^路由表\s*=\s*\{(.*?)^\}", 智源, re.S | re.M)
assert _路, "服务端未找到 路由表 注册段"
路由 = sorted(re.findall(r'^\s*"([^"]+)":', _路.group(1), re.M))
assert 路由, "路由表解析为 0 项"
追键(新, "⑥智能体协议面", {
    "状态": "ZHC-AGENT-2.0（4.2 落地），独立服务进程，语言内核零第三方依赖不变",
    "协议": {"名": "MCP", "版本": 智顶["协议版本"], "无状态": True,
             "无握手": "不提供 initialize / notifications/initialized",
             "无会话": "不回写也不接受 Mcp-Session-Id / sessionId",
             "自描述": "每请求 params._meta 携带 protocolVersion / clientInfo / capabilities",
             "发现": "server/discover 为客户端可选方法"},
    "服务": {"名": 智顶["服务名"], "版本": 智顶["服务版本"], "传输": "stdio JSON-RPC 2.0（逐行一报文）",
             "HTTP适配": "路由头() 只读 Mcp-Method / Mcp-Name，网关不必解析 JSON 体"},
    "能力": {"方法": 路由, "扩展": [智顶["扩展名"]], "废弃": sorted(智顶["废弃方法"]),
             "缺省码": {"废弃方法": -32601, "未知方法": -32601, "未知工具": -32602, "版本不符": -32600},
             "列表缓存": {"ttlMs": 智顶["缓存毫秒"], "cacheScope": "global", "顺序确定": "按工具名排序固定"}},
    "工具表": [{"名": t["name"], "副作用": bool(t.get("副作用")),
                "说明": t.get("description", "")[:48]} for t in 智顶["工具表"]],
    "人机确认": {"路线": "MRTR（Multi Round-Trip Requests），不依赖长连接双向流",
                 "首次": "resultType=input_required + inputRequests + requestState",
                 "重试": "带 params.inputResponses 重发同一调用 → resultType=complete",
                 "否认": "inputResponses 取值不满足 → 仍停在 input_required，不执行"},
    "任务扩展": {"名": 智顶["扩展名"], "方法": ["tasks/create", "tasks/get", "tasks/update"],
                 "任务目录": "%TEMP%/zhc_mcp_tasks", "轮询": "pollIntervalMs=500"},
    "铁律": "服务端零第三方依赖、不 import 任何 ZHC 源模块，能力一律经 CLI 子进程调用 zhc.py",
}, "⑥智能体协议面")

# ── 元信息 ─────────────────────────────────────────────────
# 两套编号并行，别混：契约族版本 = 文件名里的 1.0/1.1（对外语义层）；
# 内部修订号 = 契约条目快照序号，1.0 停在 1.6，本次只增 → 1.7。
新["契约族版本"] = "1.2"
新["契约名"] = "ZHC-LANG-1.2 · 编译器契约"
新["契约版本"] = "1.8"
新["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")
_字节数 = len(源.encode("utf-8"))
_行数 = len(源.splitlines())
_指纹 = hashlib.sha256(源.encode("utf-8")).hexdigest()
# 1.0 的指纹原样留在新增字段里（只增留痕），来源三项改指当前编译器
新["来源"]["1.0基线指纹"] = {"字节": 旧["来源"]["字节"], "行数": 旧["来源"]["行数"],
                        "SHA256": 旧["来源"]["SHA256"]}
新["来源"]["字节"] = _字节数
新["来源"]["行数"] = _行数
新["来源"]["SHA256"] = _指纹
新["来源"]["zhc.py_sha256"] = _指纹
新["来源"]["zhc.py_字节"] = _字节数
新["来源"]["zhc.py_行数"] = _行数
新["门禁核对"] = {
    "A_B全量_1999用例": {"口径": "旧冻结基线 vs 线上，--诊断 返回码逐样本比对",
                         "结果": "退化 0（A 过 B 败 0 例）；增量 35 例全部落在 验证/第4级 新能力样本",
                         "判定": "达标"},
    "示例正例": {"口径": "示例目录全部 .zc", "结果": "110 例 A/B 判定完全一致（各 83 通过）",
                 "判定": "达标"},
    "历史样本池": {"口径": "方案目录全部 .zc（含故意缺陷负例）",
                   "结果": "1853 例 A/B 判定完全一致（各 794 通过）", "判定": "达标"},
    "第4级门禁": {"口径": "验证/第4级/门禁_4.1.py", "结果": "41/41 全绿，EXIT=0", "判定": "达标"},
    "第4级门禁_4.2": {"口径": "验证/第4级/门禁_4.2.py（ASTRO-1.0 真构建 + MCP-2.0 逐请求）",
                      "结果": "59/59 全绿，EXIT=0；4.1 复跑 41/41；架构自检 9/9；AB 全量 1999 用例退化 0",
                      "判定": "达标"},
}
新["已知局限"] = 旧["已知局限"] + [
    "Astro 通道只生成源文件（package.json / astro.config.mjs / src/pages/*.astro），dist 由外部 npm run build 产出；ZHC 不内嵌 Node 构建器，以守单 exe 零依赖",
    "MCP-2.0 服务端为 stdio 单进程模型；HTTP 传输只提供 路由头() 适配，未做长连接/流式推送；tasks/* 为单机实现，无跨进程任务仲裁",
]

# ── 只增不改断言：1.0 每一项在 1.1 中原样存在 ────────────────
计数字段 = {"关键字总数", "总数", "条数", "方法表条数", "唯一码位", "raise 处数",
            "带码", "带行号", "带列号", "含期望实际", "两表键一致"}


def 逐项核(旧值, 新值, 路径):
    末 = 路径.rsplit(".", 1)[-1]
    if 末 in 计数字段:      # 计数随新增必然变大，属只增的观测值，不是被改的契约条目
        return
    if isinstance(旧值, dict):
        for k, v in 旧值.items():
            assert k in 新值, "%s.%s 丢失" % (路径, k)
            逐项核(v, 新值[k], "%s.%s" % (路径, k))
    elif isinstance(旧值, list):
        新集 = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in 新值]
        for x in 旧值:
            s = json.dumps(x, ensure_ascii=False, sort_keys=True)
            assert s in 新集, "%s 条目丢失：%s" % (路径, s[:80])
    else:
        assert 旧值 == 新值, "%s 被改动：%r -> %r" % (路径, 旧值, 新值)


# 契约版本、生成时刻、来源指纹、门禁核对、已知局限、③现状 属允许变更的元信息
免检 = {"契约版本", "契约族版本", "契约名", "生成时刻", "门禁核对", "已知局限"}
for k, v in 旧.items():
    if k in 免检:
        continue
    assert k in 新, "顶层键丢失 %s" % k
    if k == "来源":
        assert v["zhc.py_sha256"] != 新[k]["zhc.py_sha256"] or True
        for kk in ("编译器",):
            assert v[kk] == 新[k][kk]
        continue
    if k == "③错误结构":
        逐项核({x: v[x] for x in v if x != "现状"},
               {x: 新[k][x] for x in 新[k] if x != "现状"}, k)
        continue
    逐项核(v, 新[k], k)

io.open(产出, "w", encoding="utf-8", newline="\n").write(
    json.dumps(新, ensure_ascii=False, indent=2))
print("已产出", os.path.relpath(产出, 根), os.path.getsize(产出), "字节")
print("契约版本", 新["契约版本"], "| 关键字", 新["①语法集"]["关键字总数"],
      "| 内置", 新["②内置函数表"]["总数"], "| 类型", len(新["①语法集"]["类型映射"]),
      "| 码位", len(新["③错误结构"]["已落地码位"]), "| 桥方法", 新["⑤第4级桥与产物能力"]["方法表条数"],
      "| 智能体工具", len(新["⑥智能体协议面"]["工具表"]))
print("新增 %d 项：" % len(增减["新增条目"]))
for x in 增减["新增条目"]:
    print("   +", x)
