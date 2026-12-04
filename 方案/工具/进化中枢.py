# -*- coding: utf-8 -*-
"""
ZHC 进化中枢（Evolution Hub）v1.0
=================================
把 语料 -> 转SFT -> 训练 -> 评测 -> 对比 -> 判收敛 -> 补语料 固化为
可调度、可复核、可自证的引擎，供后续每个版本迭代复用。

设计原则
  1. 只读为主：默认不改动任何存量产物；写操作仅限「进化账本.json」与 -o 显式指定的文件。
  2. 真值现算：健康度、口径一致性、通过率一律从磁盘实物现算，不信任历史结论。
  3. 可解释：每个判定都带证据（文件路径 / 评测明细 / 样本代码行）。
  4. 零依赖：纯标准库，不加载 torch，不占 GPU，可随时调度。

子命令
  状态                六层健康 + 最新版本成绩 + 账本摘要
  口径                训练口径 / 评测口径 与实物逐项比对，检测漂移
  归因 <tag>          与上一版逐条对比，判病灶、出处方
  记账 <tag>          把该版实测结果写入进化账本
  趋势                读取账本输出迭代曲线与收敛判定
  巡检                状态+口径+趋势 合一，供守护脚本调用

通用参数
  --json              机器可读输出
  --root <dir>        覆盖工程根（默认按本文件位置推断）
  -o <file>           显式写盘（巡检报告等）
  -q                  安静模式，只输出最终结论

退出码
  0  正常
  1  存在口径漂移 / 非零亏损 / 层健康 FAIL
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]          # 方案/工具/进化中枢.py -> zhc 根
if not (ROOT / "zhc.py").exists():
    ROOT = HERE.parent

LEDGER_VER = "1.0"

# ---------------------------------------------------------------- 口径注册表
TRAIN_SPEC = {
    "口径": "P3-QLORA-1.1",
    "基座": "Qwen2.5-Coder-3B-Instruct-fresh",
    "epochs": 1.0,
    "lr": 0.0002,
    "seq": 896,
    "accum": 8,
    "ckpt": True,
}

EVAL_SPEC = {
    "口径": "P3-EVAL-1.0",
    "模型": "qwen2.5:3b",
    "温度": 0.2,
    "seed": 42,
    "num_predict": 1200,
    "评测集": "评测集_100条_1.0.json",
    "提示词来源": "SYNTAX_BRIEF",
    "推理后端": "本地基座+LoRA",
}

# ---------------------------------------------------------------- 六层注册表
# 型：file=必须存在的文件 / dir=必须存在的目录 / api=运行 zhc.py --api 现算
LAYERS = [
    {
        "层": "1 引擎层",
        "职责": "语言内核与内置函数手册，一切产物的语义真值来源",
        "条目": [
            {"名": "编译器内核", "路径": "zhc.py", "型": "file"},
            {"名": "内置函数手册", "路径": "zhc.py", "型": "api"},
            {"名": "语言面契约", "路径": "方案/契约_1.8.json", "型": "file"},
        ],
    },
    {
        "层": "2 算法层",
        "职责": "错误码定义、架构自检规则，判定标准所在",
        "条目": [
            {"名": "错误码库", "路径": "方案/错误码库", "型": "dir"},
            {"名": "架构自检", "路径": "方案/工具/架构自检.py", "型": "file"},
            {"名": "语言面契约", "路径": "方案/契约_1.8.json", "型": "file"},
        ],
    },
    {
        "层": "3 框架层",
        "职责": "工具脚本与训练语料，产能与原料",
        "条目": [
            {"名": "工具脚本目录", "路径": "方案/工具", "型": "dir"},
            {"名": "语料目录", "路径": "方案/语料", "型": "dir"},
            {"名": "评测驱动", "路径": "方案/工具/评测SFT_P3.py", "型": "file"},
        ],
    },
    {
        "层": "4 模型创建层",
        "职责": "训练产物、训练报告与 LoRA 适配器",
        "条目": [
            {"名": "训练产物目录", "路径": "方案/训练产物", "型": "dir"},
            {"名": "训练链(任一)", "路径": "temp/chain_*.py", "型": "glob"},
            {"名": "LoRA适配器", "路径": "方案/训练产物/lora_coder3b_*", "型": "glob"},
        ],
    },
    {
        "层": "5 模型调用层",
        "职责": "评测、智能体、桥、MCP 四类调用入口",
        "条目": [
            {"名": "评测入口", "路径": "方案/工具/评测SFT_P3.py", "型": "file"},
            {"名": "智能体", "路径": "智能/zhc智能体.py", "型": "file"},
            {"名": "桥", "路径": "桥/zhc_bridge.py", "型": "file"},
            {"名": "MCP 服务", "路径": "智能/zhc_mcp_server.py", "型": "file"},
        ],
    },
    {
        "层": "6 调度层",
        "职责": "串联脚本与本中枢，负责把流水线跑起来",
        "条目": [
            {"名": "本中枢", "路径": "方案/工具/进化中枢.py", "型": "file"},
            {"名": "门禁数据", "路径": "方案/门禁数据", "型": "dir"},
        ],
    },
    {
        "层": "7 自进化层",
        "职责": "知识库与进化账本，沉淀可复用的判断",
        "条目": [
            {"名": "知识库内核", "路径": "知识库/知识库.py", "型": "file"},
            {"名": "知识库索引", "路径": "知识库/知识库索引.json", "型": "file"},
        ],
    },
]


# ---------------------------------------------------------------- 通用工具
def P(*parts):
    return ROOT.joinpath(*parts)


def human(n):
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.1f%s" % (n, unit)) if unit != "B" else ("%d%s" % (n, unit))
        n /= 1024.0
    return "%.1fGB" % n


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json_atomic(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def natkey(tag):
    """把 v1s / v3 / v10 之类版本号转成可排序的键。"""
    m = re.match(r"^([a-zA-Z]*)_?([a-zA-Z]*)_?v(\d+)([a-z]*)$", tag)
    if m:
        return (m.group(1), m.group(3) and int(m.group(3)), m.group(4))
    m = re.search(r"v(\d+)", tag)
    if m:
        return ("", int(m.group(1)), "")
    return ("", 0, tag)


def shafile(path, limit=None):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- 六层探测
_API_CACHE = {}


def probe_api():
    """运行 python zhc.py --api，现算内置函数数量。"""
    if "api" in _API_CACHE:
        return _API_CACHE["api"]
    exe = sys.executable or "python"
    try:
        r = subprocess.run(
            [exe, "-X", "utf8", str(P("zhc.py")), "--api"],
            cwd=str(ROOT), capture_output=True, timeout=120,
        )
        out = (r.stdout or b"").decode("utf-8", "replace")
    except Exception as e:
        _API_CACHE["api"] = {"ok": False, "count": None, "note": "调用失败: %s" % e}
        return _API_CACHE["api"]
    names, in_sec = [], False
    for line in out.splitlines():
        if "系统级内置函数" in line:
            in_sec = True
            continue
        if in_sec and line.strip().startswith("ZHC"):
            in_sec = False
        if in_sec:
            m = re.match(r"^\s{2}([\u4e00-\u9fa5A-Za-z_][\u4e00-\u9fa5A-Za-z0-9_]*)\s*\(", line)
            if m:
                names.append(m.group(1))
    _API_CACHE["api"] = {
        "ok": len(names) > 0,
        "count": len(names),
        "names": names,
        "note": "内置函数 %d 个" % len(names) if names else "未能从 --api 输出解析到函数条目",
    }
    return _API_CACHE["api"]


def probe_item(item):
    rec = {"名": item["名"], "路径": item["路径"], "型": item["型"]}
    target = P(item["路径"])
    if item["型"] == "glob":
        hits = sorted(ROOT.glob(item["路径"]))
        rec["存在"] = bool(hits)
        rec["规模"] = len(hits)
        rec["附注"] = "、".join(h.name for h in hits[:6]) if hits else "无匹配"
        rec["状态"] = "OK" if hits else "WARN"
        return rec
    if item["型"] == "api":
        a = probe_api()
        rec["存在"] = bool(a["ok"])
        rec["规模"] = a["count"]
        rec["附注"] = a["note"]
        rec["状态"] = "OK" if a["ok"] else "FAIL"
        return rec
    exists = target.exists()
    rec["存在"] = exists
    if not exists:
        rec["规模"] = None
        rec["附注"] = "缺失"
        rec["状态"] = "FAIL"
        return rec
    if target.is_dir():
        try:
            rec["规模"] = sum(1 for p in target.rglob("*") if p.is_file())
        except Exception:
            rec["规模"] = None
        rec["附注"] = "%d 个文件" % (rec["规模"] or 0)
        rec["状态"] = "OK" if (rec["规模"] or 0) > 0 else "WARN"
    else:
        rec["规模"] = target.stat().st_size
        rec["附注"] = human(rec["规模"])
        rec["状态"] = "OK" if rec["规模"] > 0 else "WARN"
    return rec


def probe_layers():
    out = []
    for lay in LAYERS:
        items = [probe_item(it) for it in lay["条目"]]
        sts = [i["状态"] for i in items]
        if "FAIL" in sts:
            st = "FAIL"
        elif "WARN" in sts:
            st = "WARN"
        else:
            st = "OK"
        out.append({"层": lay["层"], "职责": lay["职责"], "状态": st, "条目": items})
    return out


# ---------------------------------------------------------------- 版本发现
BASE_DIR = ("方案", "基线数据")
TRAIN_DIR = ("方案", "训练产物")


def base_path(tag):
    return P(*BASE_DIR) / ("基线_L1_sft_%s.json" % tag)


def report_path(tag):
    return P(*TRAIN_DIR) / ("训练报告_%s.json" % tag)


def sample_dir(tag):
    """样本目录：优先 样本_sft_<tag>，回退 样本_<tag>。"""
    d1 = P(*BASE_DIR) / ("样本_sft_%s" % tag)
    if d1.is_dir():
        return d1
    d2 = P(*BASE_DIR) / ("样本_%s" % tag)
    return d2 if d2.is_dir() else d1


def adapter_dir(tag):
    return P(*TRAIN_DIR) / ("lora_coder3b_%s" % tag)


DEBUG_TAG_PREFIX = ("smoke", "test", "tmp", "dbg", "debug", "demo", "try")


def is_debug_tag(tag):
    t = str(tag).lower()
    return any(t.startswith(p) for p in DEBUG_TAG_PREFIX)


def all_tags(include_debug=False):
    d = P(*BASE_DIR)
    tags = []
    if d.is_dir():
        for f in d.iterdir():
            m = re.match(r"^基线_L1_sft_(.+)\.json$", f.name)
            if m:
                if not include_debug and is_debug_tag(m.group(1)):
                    continue
                tags.append(m.group(1))
    tags.sort(key=natkey)
    return tags


def prev_tag(tag):
    tags = all_tags()
    if tag not in tags:
        return None
    i = tags.index(tag)
    return tags[i - 1] if i > 0 else None


def latest_tag():
    tags = all_tags()
    return tags[-1] if tags else None


def load_base(tag):
    if not tag:
        return None
    return read_json(base_path(tag))


def load_report(tag):
    if not tag:
        return None
    return read_json(report_path(tag))


def summarize(base):
    """从基线 JSON 提取成绩与结构。"""
    if not base:
        return None
    detail = base.get("明细") or []
    ok = [d for d in detail if d.get("ok")]
    return {
        "口径": base.get("口径"),
        "适配器": base.get("适配器"),
        "温度": base.get("温度"),
        "seed": base.get("seed"),
        "num_predict": base.get("num_predict"),
        "评测集": base.get("评测集"),
        "总数": base.get("总数", len(detail)),
        "通过": base.get("通过", len(ok)),
        "一次通过率": base.get("一次通过率"),
        "分层": base.get("分层") or {},
        "分组": base.get("分组") or {},
        "失败码": base.get("失败码") or {},
        "明细": detail,
    }


def ratio(s):
    """把 0.88 / 88.0 / '88.0%' 统一成百分数浮点。"""
    if s is None:
        return None
    if isinstance(s, str):
        s = s.strip().rstrip("%")
        try:
            s = float(s)
        except Exception:
            return None
    s = float(s)
    return round(s * 100, 1) if s <= 1.0 else round(s, 1)


# ---------------------------------------------------------------- 口径校验
def _grab(text, pats):
    for p in pats:
        m = re.search(p, text)
        if m:
            return m.group(1)
    return None


def _to_float(v):
    try:
        return float(str(v).strip())
    except Exception:
        return None


def _cmp(exp, got):
    """统一比较：数值按容差，字符串按 相等/包含。返回 None 表示实测缺失。"""
    if got is None:
        return None
    if isinstance(exp, bool):
        return bool(got) == exp
    if isinstance(exp, (int, float)):
        g = _to_float(got)
        return g is not None and abs(g - float(exp)) < 1e-9
    e, g = str(exp), str(got)
    return (e == g) or (e in g) or (g in e)


def _row(name, exp, got):
    ok = _cmp(exp, got)
    if ok is None:
        return {"项": name, "期望": exp, "实测": "缺失", "结论": "WARN"}
    return {"项": name, "期望": exp, "实测": got, "结论": "OK" if ok else "漂移"}


def spec_check_train(tag):
    """训练口径：报告实物 vs TRAIN_SPEC。"""
    rep = load_report(tag)
    if not rep:
        return [{"项": "训练报告", "期望": str(report_path(tag)), "实测": "缺失", "结论": "FAIL"}]
    rows = []
    pairs = [
        ("口径", TRAIN_SPEC["口径"], rep.get("口径"), str),
        ("基座", TRAIN_SPEC["基座"], rep.get("基座"), str),
        ("epochs", TRAIN_SPEC["epochs"], rep.get("epochs"), _to_float),
        ("lr", TRAIN_SPEC["lr"], rep.get("lr"), _to_float),
        ("seq", TRAIN_SPEC["seq"], rep.get("seq"), _to_float),
        ("accum", TRAIN_SPEC["accum"], rep.get("accum"), _to_float),
        ("ckpt", TRAIN_SPEC["ckpt"], rep.get("ckpt"), lambda x: bool(x)),
    ]
    for name, exp, got, cast in pairs:
        rows.append(_row(name, exp, got))
    return rows


def spec_check_eval_script():
    """评测口径：直接解析评测驱动脚本里的默认参数，防脚本被悄悄改动。"""
    f = P("方案", "工具", "评测SFT_P3.py")
    if not f.exists():
        return [{"项": "评测驱动", "期望": str(f), "实测": "缺失", "结论": "FAIL"}]
    txt = f.read_text(encoding="utf-8", errors="replace")
    # argparse 形如 --temp, type=float, default=0.2
    def default_of(flag):
        return _grab(txt, [
            flag + r'["\']?\s*,[^\)\n]{0,90}?default\s*=\s*([0-9.]+)',
            flag + r"\D{0,6}([0-9.]+)",
        ])

    temp = default_of("--temp")
    seed = default_of("--seed")
    maxnew = default_of("--maxnew")
    bs = default_of("--bs")
    cands = re.findall(r'"([^"\n]*评测集[^"\n]*)"', txt)
    evalset = next((c for c in cands if c.endswith(".json")), cands[0] if cands else None)
    backend = "本地基座+LoRA" if "PeftModel" in txt else ("ollama" if "ollama" in txt else None)
    prompt = "SYNTAX_BRIEF" if "SYNTAX_BRIEF" in txt else None
    rows = []
    pairs = [
        ("温度", EVAL_SPEC["温度"], temp),
        ("seed", EVAL_SPEC["seed"], seed),
        ("num_predict", EVAL_SPEC["num_predict"], maxnew),
        ("bs", 4, bs),
        ("评测集", EVAL_SPEC["评测集"], evalset),
        ("提示词来源", EVAL_SPEC["提示词来源"], prompt),
        ("推理后端", EVAL_SPEC["推理后端"], backend),
    ]
    for name, exp, got in pairs:
        rows.append(_row(name, exp, got))
    return rows


def spec_check_eval_record(tag):
    """评测口径：基线 JSON 记录的实测口径 vs EVAL_SPEC。"""
    b = load_base(tag)
    if not b:
        return [{"项": "基线记录", "期望": str(base_path(tag)), "实测": "缺失", "结论": "FAIL"}]
    rows = []
    for name, exp, got in [
        ("温度", EVAL_SPEC["温度"], b.get("温度")),
        ("seed", EVAL_SPEC["seed"], b.get("seed")),
        ("num_predict", EVAL_SPEC["num_predict"], b.get("num_predict")),
        ("评测集", EVAL_SPEC["评测集"], b.get("评测集")),
    ]:
        rows.append(_row(name, exp, got))
    return rows


# ---------------------------------------------------------------- 版本对比
def diff(cur, prev):
    """逐条对比两版基线，输出 修复 / 退化 / 持续失败 / 新增。"""
    c = summarize(load_base(cur))
    p = summarize(load_base(prev)) if prev else None
    if not c:
        return None
    cmap = {d.get("i"): d for d in c["明细"]}
    pmap = {d.get("i"): d for d in p["明细"]} if p else {}
    fixed, broke, stay_bad, fresh = [], [], [], []
    for i in sorted([k for k in cmap if isinstance(k, int)]):
        cd = cmap[i]
        pd = pmap.get(i)
        c_ok = bool(cd.get("ok"))
        p_ok = bool(pd.get("ok")) if pd else None
        row = {
            "i": i, "组": cd.get("组"), "层级": cd.get("层级"),
            "码": cd.get("码"), "消息": (cd.get("消息") or "").strip()[:120],
        }
        if p_ok is None:
            (fresh if not c_ok else fresh).append(row)
        elif c_ok and not p_ok:
            fixed.append(row)
        elif (not c_ok) and p_ok:
            broke.append(row)
        elif (not c_ok) and (not p_ok):
            stay_bad.append(row)
    solved = [k for k in pmap if isinstance(k, int) and not pmap[k].get("ok") and i_not_in(cmap, k)] if p else []
    return {
        "当前": cur, "上版": prev,
        "当前率": ratio(c["一次通过率"]), "上版率": ratio(p["一次通过率"]) if p else None,
        "修复": fixed, "退化": broke, "持续失败": stay_bad, "新增": fresh,
        "已消失条目": solved,
        "分层": c["分层"], "分组": c["分组"], "失败码": c["失败码"],
    }


def i_not_in(cmap, k):
    return k not in cmap


# ---------------------------------------------------------------- 病灶特征库
# 每类：正则特征 / 说明 / 修复方向 / 语料处方
LESION_RULES = [
    {
        "类": "位运算/非法运算符",
        "模式": [r"<<", r">>", r"\^", r"(?<![=<>!])&(?![&])", r"(?<![\|\=])\|(?!\|)"],
        "说明": "ZHC 语言面无位运算符，模型沿用宿主语言写法",
        "处方": "补「等价移位/异或」正向示范：乘 2 的幂、交换变量用临时量；并给负例纠错对",
    },
    {
        "类": "文本加法拼接",
        "模式": [r"文本[^\n]{0,30}\+", r"[\"'][^\n]{0,40}[\"']\s*\+"],
        "说明": "文本拼接必须用 连接(a,b)，+ 仅限数值",
        "处方": "补「连接()」正向示范与 + 拼接的反例对，覆盖 2~4 个变量拼接",
    },
    {
        "类": "自造函数",
        "模式": [r"^\s*定义\s+[^\n]{0,10}函数", r"^\s*(函数|子程序|def|func)\s"],
        "说明": "ZHC 无用户自定义函数，须用内置函数或内联展开",
        "处方": "补「无自定义函数下的等价内联」示范：平方根/取整等以 内置函数或循环近似替代",
    },
    {
        "类": "关键字当标识符",
        "模式": [r"定义\s+(与|或|非|设|若|则|否则|循环|结束|返回|文本|整数|函数|外部)\s+为",
               r"设\s+(与|或|非|若|则|否则|循环|结束|返回)\s+为"],
        "说明": "把语言关键字用作变量名",
        "处方": "补命名规范示范：规避全部保留字，语料侧给出保留字黑名单负例",
    },
    {
        "类": "内存操作块未闭合",
        "模式": [r"新建[^\n]*\n(?![\s\S]{0,400}结束)"],
        "说明": "内存块缺少 结束",
        "处方": "补「新建…结束」成对出现的完整示范，含嵌套与提前返回路径",
    },
    {
        "类": "循环未步进",
        "模式": [r"(?m)^\s*循环\s+(?![^\n]*从[^\n]*到)[^\n]{0,60}\n(?:(?!设\s+\S+\s+为)[\s\S]){0,160}?(?=^\s*结束)"],
        "说明": "循环体内没有 设 变量 为 … 的推进语句，或漏写 步",
        "处方": "补「循环 + 设 变量 为 加」的标准步进示范，覆盖 从/到/步 与 当型 两种写法",
    },
    {
        "类": "内置函数名幻觉",
        "模式": [r"整数平方根|取平方根|求平方根|平方根\(|取绝对值|求绝对值|绝对值\(|系统进程编号|系统睡眠|取进程编号|取命令行|根值"],
        "说明": "调用了语言面不存在的内置函数名",
        "处方": "以 --api 权威清单生成「合法内置函数 vs 幻觉名」对照语料，并补无内置时的循环近似实现",
    },
    {
        "类": "尾部裸输出",
        "模式": [r"(?m)^\s*输出\s*$"],
        "说明": "末尾残留无参数的 输出 语句，触发 E203 文件结束错误",
        "处方": "补「块收尾即止」示范：输出 必须带实参，文件末尾不得残留裸语句",
    },
    {
        "类": "重复崩溃串",
        "模式": [r"(\S{1,12})\1{2,}"],
        "说明": "同名长变量重复堆叠诱发崩溃",
        "处方": "补长变量名去重、短名复用示范，抑制重复序列",
    },
    {
        "类": "输出()当变量",
        "模式": [r"^\s*定义\s+输出\s+为", r"设\s+输出\s+为"],
        "说明": "把 输出 当变量名",
        "处方": "补 输出 为语句关键字的示范与反例",
    },
]


def locate_sample(tag, i):
    d = sample_dir(tag)
    if not d.is_dir():
        return None
    for f in d.glob("%d_*.zc" % i):
        return f
    for f in d.glob("%d*.zc" % i):
        return f
    return None


def read_sample(tag, i):
    f = locate_sample(tag, i)
    if not f or not f.exists():
        return None, None
    try:
        return f, f.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return f, None


BLOCK_OPEN = ("如果", "当", "循环", "函数", "新建")


def _struct_defects(code):
    """结构化检测：块闭合数量与尾部残留语句。"""
    out = []
    opens = closes = 0
    for line in code.splitlines():
        s = line.strip()
        if not s:
            continue
        head = s.split(" ")[0]
        if head in BLOCK_OPEN or head == "否则如果":
            if head == "否则如果":
                continue
            opens += 1
        elif head == "结束":
            closes += 1
    if closes < opens:
        out.append({"类": "块结束符丢失", "命中": "块开口 %d / 结束 %d" % (opens, closes),
                    "处方": "补「如果/否则/循环 块成对闭合」完整示范，含嵌套与提前退出路径；语料侧给出缺 结束 的负例对"})
    return out


MSG_RULES = [
    (r"需要 (\d+) 个参数，实际 (\d+) 个", "内置函数参数个数",
     "按 --api 逐一固化每个内置函数的形参个数，补「正确实参数量」对照语料，覆盖 写文件/读文件/连接 等常用项"),
    (r"未定义的函数「([^」]+)」", "内置函数名幻觉",
     "以 --api 权威清单生成「合法内置函数 vs 幻觉名」对照语料，并补无内置时的循环近似实现"),
    (r"变量名不能与内置函数「([^」]+)」相同", "变量名与内置函数重名",
     "以 --api 权威清单生成「内置函数名不可作标识符」的命名示范（长度/参数个数/文件大小 等一律加后缀），并给重名负例对"),
    (r"未定义的变量「([^」]+)」", "未定义变量先使用",
     "补「先 定义 再使用」示范：循环上界与条件表达式不得引用尚未声明的变量，覆盖计数循环与当型循环"),
    (r"无法识别的语句起始\s*'([^']+)'", "非法语句起始",
     "补语句白名单示范：循环退出/跳过需用 终止/继续 等合法关键字，禁用 退出/break/return 等跨语言写法，并给负例对"),
    (r"此处应为「\(」，实际是", "内置函数调用缺括号",
     "补「内置函数一律带括号传参」示范：睡眠(300)、取参数(0) 等，给出缺括号负例对"),
]


def _msg_defects(row):
    """按编译器错误消息判定病灶，比源码正则更贴近真实病因。"""
    msg = str(row.get("消息") or "")
    out = []
    for pat, cls, fix in MSG_RULES:
        m = re.search(pat, msg)
        if m:
            out.append({"类": cls, "命中": m.group(0)[:60], "处方": fix})
    return out


def diagnose(tag, row):
    """对失败条目做特征扫描，返回病灶候选与处方。"""
    f, code = read_sample(tag, row.get("i"))
    hits = list(_msg_defects(row))
    if code:
        hits += _struct_defects(code)
    if code:
        for r in LESION_RULES:
            for pat in r["模式"]:
                m = re.search(pat, code, re.M)
                if m:
                    hits.append({"类": r["类"], "命中": m.group(0)[:40], "处方": r["处方"]})
                    break
    seen, uniq = set(), []
    for h in hits:
        if h["类"] in seen:
            continue
        seen.add(h["类"])
        uniq.append(h)
    hits = uniq
    if not hits:
        hits.append({
            "类": "未匹配已知特征",
            "命中": None,
            "处方": "需人工看样本：%s" % (str(f) if f else "样本缺失"),
        })
    return {
        "i": row.get("i"), "组": row.get("组"), "层级": row.get("层级"),
        "码": row.get("码"), "消息": row.get("消息"),
        "样本": str(f) if f else None,
        "片段": (code.strip().splitlines()[-3:] if code else None),
        "病灶": hits,
    }


def attribute(tag, base_tag=None):
    """归因主流程：定位失败条目 -> 特征判定 -> 汇总处方。"""
    prev = base_tag or prev_tag(tag)
    d = diff(tag, prev)
    if not d:
        return None
    bad = d["退化"] + d["持续失败"]
    rows = [diagnose(tag, r) for r in bad]
    classes = {}
    for r in rows:
        for h in r["病灶"]:
            classes.setdefault(h["类"], {"条数": 0, "条目": [], "处方": h["处方"]})
            classes[h["类"]]["条数"] += 1
            classes[h["类"]]["条目"].append(r["i"])
    for k in classes:
        classes[k]["条目"].sort()
    return {"对比": d, "明细": rows, "处方台账": classes}


# ---------------------------------------------------------------- 进化账本
LEDGER = ("方案", "门禁数据", "进化账本.json")

# 收敛判据（可被 --min-gain / --max-regress 覆盖）
JUDGE = {
    "最小增益": 0.0,     # 通过率较上版至少提升多少个百分点
    "允许退化": 3,       # 允许的退化条目数上限
    "要求口径一致": True,
}


def ledger_path():
    return P(*LEDGER)


def ledger_load():
    obj = read_json(ledger_path(), None)
    if not isinstance(obj, dict):
        obj = {"版本": LEDGER_VER, "生成": now_str(), "条目": []}
    obj.setdefault("条目", [])
    return obj


def ledger_upsert(rec):
    lg = ledger_load()
    items = [x for x in lg["条目"] if x.get("tag") != rec["tag"]]
    items.append(rec)
    items.sort(key=lambda x: natkey(x.get("tag", "")))
    lg["条目"] = items
    lg["版本"] = LEDGER_VER
    lg["生成"] = now_str()
    write_json_atomic(ledger_path(), lg)
    return lg


def build_record(tag, judge=None):
    """把一版实测结果压成一条账本记录（真值现算，不抄历史）。"""
    judge = judge or JUDGE
    s = summarize(load_base(tag))
    if not s:
        return None
    rep = load_report(tag) or {}
    prev = prev_tag(tag)
    d = diff(tag, prev) if prev else None
    pain = ratio(s["一次通过率"])
    gain = None
    if d and d["上版率"] is not None:
        gain = round(pain - d["上版率"], 1)
    n_broke = len(d["退化"]) if d else 0
    n_fixed = len(d["修复"]) if d else 0
    train_rows = spec_check_train(tag)
    eval_rows = spec_check_eval_script() + spec_check_eval_record(tag)
    drift = [r for r in train_rows + eval_rows if r["结论"] in ("漂移", "FAIL")]

    verdict, why = "PASS", []
    if prev is None:
        verdict, why = "BASELINE", ["首个版本，无对照基准"]
    else:
        soft, hard = [], []
        if judge["要求口径一致"] and drift:
            hard.append("口径漂移 %d 项" % len(drift))
        if gain is not None and gain < 0:
            hard.append("通过率回退 %s 个百分点" % gain)
        elif gain is not None and gain < judge["最小增益"]:
            soft.append("增益 %s 未达门槛 %s" % (gain, judge["最小增益"]))
        if n_broke > judge["允许退化"]:
            soft.append("退化 %d 超允许 %d" % (n_broke, judge["允许退化"]))
        if hard:
            verdict, why = "ROLLBACK", hard + soft
        elif soft:
            verdict, why = "WATCH", soft
        else:
            verdict = "PASS"
            why = ["增益 %s，退化 %d，口径一致" % (gain, n_broke)]

    return {
        "tag": tag,
        "时间": now_str(),
        "通过率": pain,
        "通过": s["通过"],
        "总数": s["总数"],
        "分层": s["分层"],
        "分组": s["分组"],
        "失败码": s["失败码"],
        "上版": prev,
        "净增益": gain,
        "修复": n_fixed,
        "退化": n_broke,
        "训练": {
            "口径": rep.get("口径"), "基座": rep.get("基座"),
            "epochs": rep.get("epochs"), "lr": rep.get("lr"),
            "steps": rep.get("steps"), "eval_loss": rep.get("eval_loss"),
            "train_loss_mean_last50": rep.get("train_loss_mean_last50"),
            "hours": rep.get("hours"),
        },
        "口径漂移": [{"项": r["项"], "期望": r["期望"], "实测": r["实测"]} for r in drift],
        "判定": verdict,
        "理由": why,
        "证据": {
            "基线": str(base_path(tag)),
            "报告": str(report_path(tag)) if report_path(tag).exists() else None,
            "适配器": str(adapter_dir(tag)) if adapter_dir(tag).exists() else None,
        },
    }


def trend(judge=None):
    """读账本 + 现算未入账版本，输出迭代曲线与回退告警。"""
    lg = ledger_load()
    recs = {x["tag"]: x for x in lg["条目"]}
    for t in all_tags():
        if t not in recs:
            r = build_record(t, judge)
            if r:
                recs[t] = r
    seq = [recs[t] for t in sorted(recs, key=natkey)]
    curve = []
    for r in seq:
        curve.append({
            "tag": r["tag"], "通过率": r.get("通过率"),
            "净增益": r.get("净增益"), "退化": r.get("退化"),
            "判定": r.get("判定"),
        })
    best = max(seq, key=lambda x: (x.get("通过率") or 0)) if seq else None
    worst_regress = max(seq, key=lambda x: (x.get("退化") or 0)) if seq else None
    rollback = [r for r in seq if r.get("判定") == "ROLLBACK"]
    watch = [r for r in seq if r.get("判定") == "WATCH"]
    return {
        "账本": str(ledger_path()),
        "已入账": len(lg["条目"]),
        "实有版本": len(all_tags()),
        "曲线": curve,
        "最佳": best["tag"] if best else None,
        "最佳率": best.get("通过率") if best else None,
        "最大退化": (worst_regress["tag"], worst_regress.get("退化")) if worst_regress else None,
        "待回退": [r["tag"] for r in rollback],
        "待观察": [r["tag"] for r in watch],
        "当前": seq[-1]["tag"] if seq else None,
    }


# ---------------------------------------------------------------- 渲染工具
def w(s):
    """显示宽度：中日韩字符按 2 计。"""
    s = "" if s is None else str(s)
    n = 0
    for ch in s:
        n += 2 if ("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f"
                   or "\uff00" <= ch <= "\uffef") else 1
    return n


def pad(s, width, right=False):
    s = "" if s is None else str(s)
    fill = " " * max(0, width - w(s))
    return fill + s if right else s + fill


def table(headers, rows, aligns=None):
    aligns = aligns or [False] * len(headers)
    cols = len(headers)
    ws = [w(h) for h in headers]
    for r in rows:
        for i in range(cols):
            ws[i] = max(ws[i], w(r[i] if i < len(r) else ""))
    out = ["  ".join(pad(headers[i], ws[i] + 2, aligns[i]).rstrip() if False else pad(headers[i], ws[i], aligns[i]) for i in range(cols))]
    out.append("  ".join("-" * ws[i] for i in range(cols)))
    for r in rows:
        out.append("  ".join(pad(r[i] if i < len(r) else "", ws[i], aligns[i]) for i in range(cols)))
    return "\n".join(out)


def bar(v, total=100, size=24):
    try:
        ratio_v = float(v) / float(total)
    except Exception:
        return ""
    n = int(round(max(0.0, min(1.0, ratio_v)) * size))
    return "[" + "#" * n + "." * (size - n) + "]"


def render_status(res):
    L = []
    L.append("ZHC 进化中枢 · 状态  %s" % res["时间"])
    L.append("工程根  %s" % res["根"])
    L.append("")
    L.append("六层健康")
    rows = []
    for lay in res["层"]:
        det = "，".join("%s%s" % (i["名"], "" if i["状态"] == "OK" else "(%s)" % i["状态"]) for i in lay["条目"])
        rows.append([lay["层"], lay["状态"], str(len(lay["条目"])), det])
    L.append(table(["层", "状态", "条目", "明细"], rows))
    L.append("")
    L.append("层总评  %s" % res["层总评"])
    L.append("")
    cur = res.get("当前")
    if cur:
        L.append("最新实测  %s  通过 %s/%s  %s%%  %s"
                 % (cur["tag"], cur["通过"], cur["总数"], cur["一次通过率"], bar(cur["一次通过率"])))
        l1 = cur["分层"]
        L.append("分层      " + "  ".join("%s %s" % (k, v) for k, v in l1.items()))
        g = cur["分组"]
        if g:
            L.append("分组      " + "  ".join("%s %s" % (k, v) for k, v in g.items()))
        if cur["失败码"]:
            L.append("失败码    " + "  ".join("%s×%s" % (k, v) for k, v in
                                              sorted(cur["失败码"].items(), key=lambda x: -x[1])))
    else:
        L.append("最新实测  未找到基线文件")
    L.append("")
    tr = res.get("趋势") or {}
    if tr.get("曲线"):
        L.append("迭代曲线")
        rows = [[c["tag"], "%s%%" % c["通过率"] if c["通过率"] is not None else "-",
                 ("+" + str(c["净增益"])) if (c["净增益"] or 0) > 0 else (str(c["净增益"]) if c["净增益"] is not None else "-"),
                 str(c["退化"] if c["退化"] is not None else "-"), c["判定"] or "-"] for c in tr["曲线"]]
        L.append(table(["版本", "通过率", "净增益", "退化", "判定"], rows))
        L.append("账本  %s（已入账 %d / 实有 %d）" % (tr["账本"], tr["已入账"], tr["实有版本"]))
        cur_j = [c["判定"] for c in tr["曲线"] if c["tag"] == tr.get("当前")]
        L.append("当前判定  %s（%s）" % (cur_j[0] if cur_j else "-", tr.get("当前")))
        if tr.get("待回退"):
            L.append("历史回退版本  %s" % ", ".join(tr["待回退"]))
        if tr.get("待观察"):
            L.append("待观察  %s" % ", ".join(tr["待观察"]))
    L.append("")
    L.append("退出码基准  层总评=%s  当前判定=%s" % (res["层总评"], res.get("当前判定") or "-"))
    return "\n".join(L)


def render_spec(res):
    L = []
    L.append("口径漂移校验  %s" % res["时间"])
    for name, rows in res["分组"].items():
        L.append("")
        L.append(name)
        L.append(table(["项", "期望", "实测", "结论"],
                       [[str(r["项"]), str(r["期望"]), str(r["实测"]), r["结论"]] for r in rows]))
    L.append("")
    L.append("结论  %s（漂移/失败 %d 项）" % (res["结论"], res["漂移数"]))
    return "\n".join(L)


def render_attr(res):
    L = []
    c = res["对比"]
    L.append("归因  当前 %s  上版 %s" % (c["当前"], c["上版"] or "无"))
    L.append("通过率  %s%% -> %s%%  （净增益 %s）"
             % (c["上版率"] if c["上版率"] is not None else "-",
                c["当前率"], (c["当前率"] - c["上版率"]) if (c["当前率"] is not None and c["上版率"] is not None) else "-"))
    L.append("修复 %d 条  退化 %d 条  持续失败 %d 条"
             % (len(c["修复"]), len(c["退化"]), len(c["持续失败"])))
    if c["修复"]:
        L.append("")
        L.append("本轮修复  " + ", ".join(str(r["i"]) for r in c["修复"]))
    if res["明细"]:
        L.append("")
        L.append("失败条目病灶")
        rows = []
        for r in res["明细"]:
            les = "；".join(sorted(set(h["类"] for h in r["病灶"])))
            tail = " / ".join((r["片段"] or [])[-1:])
            rows.append([str(r["i"]), str(r["组"]), str(r["层级"]), str(r["码"]), les, tail[:38]])
        L.append(table(["i", "组", "层", "码", "病灶", "样本尾行"], rows))
    if res["处方台账"]:
        L.append("")
        L.append("补语料处方")
        rows = []
        for k, v in sorted(res["处方台账"].items(), key=lambda x: -x[1]["条数"]):
            rows.append([k, str(v["条数"]), ",".join(str(i) for i in v["条目"]), v["处方"]])
        L.append(table(["病灶类别", "条数", "涉及条目", "处方"], rows))
    return "\n".join(L)


def render_trend(res):
    L = ["迭代趋势  %s" % res["账本"], ""]
    rows = [[c["tag"], "%s%%" % c["通过率"] if c["通过率"] is not None else "-",
             str(c["净增益"]) if c["净增益"] is not None else "-",
             str(c["退化"]) if c["退化"] is not None else "-",
             c["判定"] or "-"] for c in res["曲线"]]
    L.append(table(["版本", "通过率", "净增益", "退化", "判定"], rows))
    L.append("")
    L.append("最佳  %s (%s%%)" % (res["最佳"], res["最佳率"]))
    if res["最大退化"]:
        L.append("退化最多  %s (%s 条)" % res["最大退化"])
    L.append("当前  %s   已入账 %d / 实有 %d" % (res["当前"], res["已入账"], res["实有版本"]))
    L.append("历史回退版本  %s" % (", ".join(res["待回退"]) if res["待回退"] else "无"))
    L.append("待观察        %s" % (", ".join(res.get("待观察") or []) if res.get("待观察") else "无"))
    return "\n".join(L)


# ---------------------------------------------------------------- 子命令
def cmd_status(args):
    layers = probe_layers()
    sts = [l["状态"] for l in layers]
    overall = "FAIL" if "FAIL" in sts else ("WARN" if "WARN" in sts else "OK")
    tag = args.tag or latest_tag()
    s = summarize(load_base(tag))
    cur = None
    if s:
        cur = {
            "tag": tag, "通过": s["通过"], "总数": s["总数"],
            "一次通过率": ratio(s["一次通过率"]),
            "分层": s["分层"], "分组": s["分组"], "失败码": s["失败码"],
        }
    tr = trend(args.judge)
    cur_j = None
    for c in tr.get("曲线") or []:
        if c.get("tag") == tr.get("当前"):
            cur_j = c.get("判定")
    return {
        "时间": now_str(), "根": str(ROOT), "层": layers, "层总评": overall,
        "当前": cur, "当前判定": cur_j, "趋势": tr,
    }


def cmd_spec(args):
    groups = {}
    tag = args.tag or latest_tag()
    groups["训练口径（报告实物）"] = spec_check_train(tag) if tag else []
    groups["评测口径（驱动脚本默认值）"] = spec_check_eval_script()
    groups["评测口径（实测记录）"] = spec_check_eval_record(tag) if tag else []
    bad = 0
    for rows in groups.values():
        bad += sum(1 for r in rows if r["结论"] in ("漂移", "FAIL"))
    return {
        "时间": now_str(), "tag": tag, "分组": groups,
        "漂移数": bad, "结论": "一致" if bad == 0 else "存在漂移",
    }


def cmd_attr(args):
    tag = args.tag or latest_tag()
    if not tag:
        return None
    prev = args.prev or prev_tag(tag)
    res = attribute(tag, prev)
    return res


def cmd_ledger(args):
    tag = args.tag or latest_tag()
    if not tag:
        return None
    rec = build_record(tag, args.judge)
    if not rec:
        return None
    if args.dry:
        return {"干跑": True, "记录": rec}
    ledger_upsert(rec)
    return {"干跑": False, "账本": str(ledger_path()), "记录": rec}


def cmd_trend(args):
    return trend(args.judge)


def cmd_inspect(args):
    st = cmd_status(args)
    sp = cmd_spec(args)
    tr = st["趋势"]
    tag = args.tag or latest_tag()
    att = attribute(tag, args.prev) if tag else None
    report = {"时间": now_str(), "状态": st, "口径": sp, "归因": att}
    md = []
    md.append("# ZHC 进化中枢巡检报告")
    md.append("")
    md.append("- 时间：%s" % report["时间"])
    md.append("- 工程根：%s" % st["根"])
    md.append("- 六层总评：**%s**" % st["层总评"])
    md.append("- 口径：%s（漂移 %d 项）" % (sp["结论"], sp["漂移数"]))
    if st["当前"]:
        md.append("- 最新实测：%s 通过 %s/%s = %s%%"
                  % (st["当前"]["tag"], st["当前"]["通过"], st["当前"]["总数"], st["当前"]["一次通过率"]))
    md.append("- 待观察：%s" % (", ".join(tr.get("待观察") or []) if tr.get("待观察") else "无"))
    md.append("")
    md.append("## 六层健康")
    md.append("")
    md.append(table(["层", "状态", "条目"], [[l["层"], l["状态"], str(len(l["条目"]))] for l in st["层"]]))
    md.append("")
    md.append("## 迭代趋势")
    md.append("")
    md.append(table(["版本", "通过率", "净增益", "退化", "判定"],
                    [[c["tag"], "%s%%" % c["通过率"] if c["通过率"] is not None else "-",
                      str(c["净增益"]) if c["净增益"] is not None else "-",
                      str(c["退化"]) if c["退化"] is not None else "-",
                      c["判定"] or "-"] for c in tr["曲线"]]))
    if att:
        md.append("")
        md.append("## 归因")
        md.append("")
        md.append("修复 %d 条，退化 %d 条，持续失败 %d 条"
                  % (len(att["对比"]["修复"]), len(att["对比"]["退化"]), len(att["对比"]["持续失败"])))
        if att["处方台账"]:
            md.append("")
            md.append(table(["病灶类别", "条数", "处方"],
                            [[k, str(v["条数"]), v["处方"]] for k, v in
                             sorted(att["处方台账"].items(), key=lambda x: -x[1]["条数"])]))
    report["markdown"] = "\n".join(md)
    code = 0
    if st["层总评"] == "FAIL" or sp["漂移数"] > 0 or st.get("当前判定") == "ROLLBACK":
        code = 1
    report["退出码"] = code
    return report


# ---------------------------------------------------------------- 入口
def apply_judge(args):
    j = dict(JUDGE)
    if getattr(args, "min_gain", None) is not None:
        j["最小增益"] = float(args.min_gain)
    if getattr(args, "max_regress", None) is not None:
        j["允许退化"] = int(args.max_regress)
    args.judge = j
    return j


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="进化中枢",
        description="ZHC 进化中枢：六层注册 / 口径校验 / 亏损归因 / 迭代账本 / 巡检",
    )
    ap.add_argument("cmd", nargs="?", default="状态",
                    choices=["状态", "口径", "归因", "记账", "趋势", "巡检",
                             "status", "spec", "attr", "ledger", "trend", "inspect"])
    ap.add_argument("tag", nargs="?", default=None, help="版本 tag，如 v6")
    ap.add_argument("--prev", default=None, help="对比基准 tag")
    ap.add_argument("--root", default=None, help="覆盖工程根")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    ap.add_argument("-o", "--out", default=None, help="写盘路径")
    ap.add_argument("-q", "--quiet", action="store_true")
    ap.add_argument("--dry", action="store_true", help="记账干跑，不落盘")
    ap.add_argument("--min-gain", dest="min_gain", default=None, help="最小净增益（百分点）")
    ap.add_argument("--max-regress", dest="max_regress", default=None, help="允许退化条数")
    args = ap.parse_args(argv)

    global ROOT
    if args.root:
        ROOT = Path(args.root).resolve()
    apply_judge(args)

    alias = {"status": "状态", "spec": "口径", "attr": "归因",
             "ledger": "记账", "trend": "趋势", "inspect": "巡检"}
    cmd = alias.get(args.cmd, args.cmd)

    if cmd == "状态":
        res = cmd_status(args)
        text = render_status(res)
        code = 1 if res["层总评"] == "FAIL" else 0
    elif cmd == "口径":
        res = cmd_spec(args)
        text = render_spec(res)
        code = 1 if res["漂移数"] else 0
    elif cmd == "归因":
        res = cmd_attr(args)
        if not res:
            print("未找到基线版本（tag=%s）" % (args.tag or "latest"))
            return 2
        text = render_attr(res)
        code = 0
    elif cmd == "记账":
        res = cmd_ledger(args)
        if not res:
            print("未找到基线版本（tag=%s）" % (args.tag or "latest"))
            return 2
        r = res["记录"]
        lines = ["记账  %s" % ("干跑" if res["干跑"] else "已写入 %s" % res["账本"]), ""]
        lines.append(table(["项", "值"], [
            ["版本", r["tag"]], ["通过率", "%s%%" % r["通过率"]],
            ["通过/总数", "%s/%s" % (r["通过"], r["总数"])],
            ["上版", str(r["上版"])], ["净增益", str(r["净增益"])],
            ["修复", str(r["修复"])], ["退化", str(r["退化"])],
            ["判定", r["判定"]], ["理由", "；".join(r["理由"])],
        ]))
        if r["口径漂移"]:
            lines.append("")
            lines.append("口径漂移")
            lines.append(table(["项", "期望", "实测"],
                               [[x["项"], str(x["期望"]), str(x["实测"])] for x in r["口径漂移"]]))
        text = "\n".join(lines)
        code = 0 if r["判定"] in ("PASS", "BASELINE") else 1
    elif cmd == "趋势":
        res = cmd_trend(args)
        text = render_trend(res)
        code = 1 if res["待回退"] else 0
    else:
        res = cmd_inspect(args)
        text = res["markdown"]
        code = res["退出码"]
        if args.out:
            write_json_atomic(Path(args.out), {k: v for k, v in res.items() if k != "markdown"})

    if args.out and cmd != "巡检":
        write_json_atomic(Path(args.out), res)
    if args.json:
        payload = res if cmd != "巡检" else {k: v for k, v in res.items() if k != "markdown"}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif not args.quiet:
        print(text)
    else:
        print(text.splitlines()[-1] if text else "")
    return code


if __name__ == "__main__":
    sys.exit(main())


