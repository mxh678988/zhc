#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""架构自检（ZHC 生态）——把《架构宪章_ZHC-1.0.md》的条款变成可执行的判定。

用法：
    python 方案/工具/架构自检.py            # 人读表格
    python 方案/工具/架构自检.py --json     # 机器读 JSON
    python 方案/工具/架构自检.py -v         # 附每项证据

核验项：C01~C36。C11 的真值一律从契约件现算、C12 的真值一律从磁盘实物现算、
C13 的真值一律从契约自身现算、C14 的真值一律从打包脚本与三份文档现读、
C15 的真值一律从分发出包脚本与说明.md 现读，
五者均不含硬编码计数与硬编码文件清单——契约、实物或脚本一变而文档/字段不改即 FAIL，
否则检查项退化为把结论抄进代码再自己夸自己通过。
C11 管「对外文档口径 ≡ 契约实测值」，C13 管「契约内部字段 ≡ 契约自身算术」，
C14 管「发布打包的禁静默降级闸门 ≡ 文档登记」，
C15 管「分发出包的禁绕过门禁守卫 ≡ 文档登记」，四层各管一段。
退出码：0 全部 PASS 或仅有 WARN；1 存在 FAIL。
本脚本只读，不修改任何文件。
"""
import ast
import fnmatch
import glob
import hashlib
import io
import json
import os
import shutil
import re
import subprocess
import sys
import time

# ---------------------------------------------------------------- git 可执行件解析
def _解析git():
    """解析 git 可执行件：PATH 优先，其次探测各盘常见安装位置，全无则回落 "git"。

    本脚本过半检查项靠 git 现取真值（C18 裸库分支、C20 行尾属性、C22 提交消息字节、
    C23~C25 被跟踪清单与属性、C27 工作区在场、C28 本地引用、C30 钩子镜像）。原先直调
    "git"，依赖调用方 shell 的 PATH：PATH 里没有 git 时，多数项只能降 WARN（判不了却不算
    错，等于静默放行），而 C18 更会在 subprocess 层抛 FileNotFoundError 把整个自检打断。
    这与 C20 起立下的「git 不可用记 WARN 不记 FAIL」不是一回事——那是环境缺失的降级口径，
    不该被「PATH 没配对」这种本可规避的原因触发。故解析一次，全部调用点共用。

    回落 "git" 而非 None：留在 PATH 里时行为与此前完全一致，不改既有可观测面。
    """
    p = shutil.which("git")
    if p:
        return p
    候选 = []
    for 盘 in ("C:", "D:", "E:", "F:"):
        for 子 in (r"Program Files\Git\cmd\git.exe",
                   r"Program Files\Git\bin\git.exe",
                   r"Program Files (x86)\Git\cmd\git.exe",
                   r"Git\cmd\git.exe"):
            候选.append(盘 + "\\" + 子)
    for c in 候选:
        if os.path.isfile(c):
            return c
    return "git"


GIT = _解析git()


ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # .../output/zhc
FZROOT = os.path.join(ZHC, "推理", "冻结")
FZ = os.path.join(FZROOT, "ZHC-LANG-2.10")
台账 = os.path.join(ZHC, "推理", "冻结", "清单.json")
契约 = os.path.join(ZHC, "方案", "契约_1.9.json")
基线目录 = os.path.join(ZHC, "方案", "基线数据")

# 允许的工程内源码级依赖（单向，且只此几条）
# 前两条：LSP 双副本动态装载线上编译器（跨层，单向放行）。
# 后三条：第 2 级「柔轮决策 / 柔轮账」是智能层的内聚部件，与 zhc智能体.py 同属一层，
#   不是层间通信；方向固定为 智能体 → 决策 / 账、账 → 决策，决策器纯函数不反向依赖账。
白名单 = {("编辑器/zhc-lsp/zhc_lsp.py", "zhc"),
          ("编辑器/zhc-vscode/zhc-lsp/zhc_lsp.py", "zhc"),
          ("智能/zhc智能体.py", "柔轮决策"),
          ("智能/zhc智能体.py", "柔轮账"),
          ("智能/柔轮账.py", "柔轮决策"),
          # 真机验证脚本是白盒回归件，不是产品运行时链路：它必须直接摸决策器与账模块
          # 的内部行为才能判对错（经 CLI 只能看结局，看不到封顶拒收、样本清空这类中间态）。
          # 故单向放行 验证 → 智能，且验证脚本不得被任何产品代码反向 import。
          ("智能/真机验证_自愈封顶_AGENT.py", "柔轮决策"),
          ("智能/真机验证_自愈封顶_AGENT.py", "柔轮账"),
          # 第 2 级增益门禁工具与上面的真机验证脚本同类，是白盒判读件：
          # A/B 两组必须共用同一个判定器（编译 rc + 实跑 rc），而「编译过了但实跑崩」
          # 这一中间态经 CLI 拿不到，只能直接驱动智能体链路。同样单向放行，
          # 门禁工具不得被任何产品代码反向 import。
          ("方案/工具/门禁_L2_自愈增益.py", "zhc智能体"),
          # 双路择码的离线判读件：冒烟件与净损回放件都要直接调 语法预处理 / 择码 / 编译源码，
          # 才能分别验证「原样优先不误伤」与「预处理越界改写的量化上限」。
          # 二者同属白盒判读件，单向放行 方案 → 智能，禁止产品代码反向 import。
          ("方案/工具/冒烟_择码.py", "zhc智能体"),
          ("方案/工具/回放_择码_净损.py", "zhc智能体"),
          # 自愈改写前后诊断件：要直接驱动编译源码()，把落盘件与其 .bak 上一版
          # 各编译一次，才能把「改写改好 / 改坏」的四象限分出来。同属白盒判读件，
          # 单向放行 方案 → 智能，不得被产品代码反向 import。
          ("方案/工具/诊断_改写前后.py", "zhc智能体"),
          # 分层消融件：要按 L1/L2/L3 逐档叠加提示契约与兜底能力，必须直接调
          # 生成提示 / 语法预处理 / 机械兜底 / 编译源码 才能分离「哪一层贡献多少」。
          # 与门禁件同类，单向放行 方案 → 智能，不得被产品代码反向 import。
          ("方案/工具/门禁_L2_分层消融.py", "zhc智能体"),
          # 预处理定点化的离线判读件：要对同一份 raw 同时算「旧预处理 / 新预处理」两种改写结果，
          # 各编译一次才能把改坏面与救活面分开统计，必须直接调 清洗代码 / 语法预处理 / 编译源码。
          # 同属白盒判读件，单向放行 方案 → 智能，不得被产品代码反向 import。
          ("方案/工具/回放_定点化_净损.py", "zhc智能体"),
          ("方案/工具/冒烟_定点化.py", "zhc智能体"),
          ("方案/工具/冒烟_手册按需.py", "zhc智能体"),
          ("方案/工具/回放_手册按需_覆盖.py", "zhc智能体"),
          # 安全层（安全/签名、完整性、水印、授权、哨兵）是公共被依赖层：内核、桥、安全工厂工具与
          # 安全回归测试都要在启动期 / 发布期调它取证，依赖方向恒为「上层 → 安全层」；安全层自身
          # 只 import 标准库与本层同目录模块，不 import 任何上层模块，故不存在回边。1.0.18 把
          # import 完整性 / import 哨兵 双路自检接入 zhc.py 与 桥/zhc_bridge.py 后，这层调用关系
          # 才第一次显式出现在源码 import 语句里，按既有机制在此逐条登记（不是放宽判据）。
          ("zhc.py", "完整性"),
          ("zhc.py", "哨兵"),
          ("桥/zhc_bridge.py", "完整性"),
          ("桥/zhc_bridge.py", "哨兵"),
          ("方案/工具/安全工厂.py", "签名"),
          ("方案/工具/安全工厂.py", "完整性"),
          ("方案/工具/安全工厂.py", "水印"),
          ("方案/工具/安全工厂.py", "授权"),
          ("验证/安全/测试_安全工厂.py", "签名"),
          ("验证/安全/测试_安全工厂.py", "完整性"),
          ("验证/安全/测试_安全工厂.py", "水印"),
          ("验证/安全/测试_安全工厂.py", "授权")}

结果 = []  # (编号, 条款, 判定, 摘要, 证据)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 定(路):
    """把冻结档案 / 台账里记录的路径解析为当前磁盘可达路径。

    背景：冻结档案与台账成文时写入的是**成文那一刻的绝对路径**。工程一旦搬家、
    或原会话工作区被清理，这些绝对路径就会整批失效，而冻结件本身分毫未动。
    若此时径判「缺文件」，等于把「工程搬家」误判成「证据缺失」，与 C02 / C08
    的本意（核证据内容是否被篡改）恰好相反。

    三级解析：
      ① 原样可达 → 原样返回。工程未搬家时行为与改造前完全一致，不引入任何新判定；
      ② 绝对路径不可达 → 取路径中最后一个「zhc」层级段之后的部分，重定位到当前 ZHC 根；
      ③ 相对路径 → 拼接当前 ZHC 根。
    三级皆不可达则原样返回，交由调用方按「缺文件 / 不可达」判定，不隐藏真实缺失。

    重定位只改「路径前缀」，不放松任何校验：解析后仍逐件核字节数与 SHA256，
    对不上照旧 FAIL。故不降低证据强度，只消除「证据随工程搬家而集体失联」这一伪失败。
    """
    if not 路:
        return 路
    if os.path.exists(路):
        return 路
    段 = [s for s in 路.replace("/", "\\").split("\\") if s]
    if not os.path.isabs(路):
        q = os.path.join(ZHC, *段)
        return q if os.path.exists(q) else 路
    标 = None
    for i in range(len(段) - 1, -1, -1):
        if 段[i].lower() == "zhc":
            标 = i
            break
    if 标 is None:
        return 路
    尾 = 段[标 + 1:]
    q = os.path.join(ZHC, *尾) if 尾 else ZHC
    return q if os.path.exists(q) else 路


def 记(编号, 条款, 判定, 摘要, 证据=""):
    结果.append((编号, 条款, 判定, 摘要, 证据))


def 全部py():
    out = []
    for r, ds, fs in os.walk(ZHC):
        ds[:] = [d for d in ds if d not in ("node_modules", "__pycache__", ".git", "样本_base")]
        for f in fs:
            if f.endswith(".py"):
                out.append(os.path.join(r, f))
    return sorted(out)


# ---------------------------------------------------------------- C01 层间依赖
def 受治理(rel):
    """治理域 = ZHC 五层（根 / 方案 / 智能 / 示例 / 编辑器 / 验证 + 推理/GUI）。

    域外三类（不受本宪章 C01 约束）：
    ① 推理\\ 下的 TYR 实验与冻结脚本 —— 独立演进区；
    ② 分发\\ 下的打包副本 —— 发布产物而非源码层，包内 scripts/ 与编译器同处一包，
       其动态装载是包内自洽（分发包之间互不 import，产品代码也从不 import 分发包）。
       副本对源件的漂移由打包门禁按 SHA 逐件核对，不靠 C01 兜。
    ③ temp\\ 下的会话中间产物 —— 冒烟解包副本、一次性生成脚本等临时件，
       既非源码层也不过门禁，随时可弃；其内容与源件是否一致由打包门禁与 C02 负责。
       此条为**域外定义补全**（中间产物目录本就不属治理域），不是规避用白名单：
       它不针对任何具体文件名，且对治理域源码零影响——治理域内违规仍一律 FAIL。
    ④ 第三方 vendored 源码树（方案\\工具\\llama_src\\ 上游 llama.cpp 全树、方案\\工具\\convert_hf_to_gguf.py
       上游原样副本）—— 其内部 gguf / common / utils 互引是上游自身结构，非本项目层间契约；
       治理域源码从不 import 这些模块，本类域外不放宽任何真实约束。"""
    if rel.startswith("推理/"):
        return rel.startswith("推理/GUI/")
    if rel.startswith("分发/"):
        return False
    if rel.startswith("temp/"):
        return False
    # ④ 第三方 vendored 源码树（上游 llama.cpp 全树 ＋ 其根级 convert_hf_to_gguf.py 原样副本）
    #    内部模块互引（gguf / common / utils）是上游自身结构，不属本项目层间契约；
    #    治理域源码从不 import 这些模块，排除后不放宽任何真实约束。
    if rel.startswith("方案/工具/llama_src/"):
        return False
    if rel == "方案/工具/convert_hf_to_gguf.py":
        return False
    return True


# ---------------------------------------------------------------- C01 层间依赖
def c01():
    文件 = 全部py()
    stems = {}
    for p in 文件:
        stems.setdefault(os.path.splitext(os.path.basename(p))[0], []).append(os.path.relpath(p, ZHC))
    目录集 = {k: {os.path.dirname(r.replace("\\", "/")) for r in v} for k, v in stems.items()}

    def 同层(rel, m):
        """同目录同层互引：被导入模块仅存在于同一目录时，不构成跨层依赖。"""
        return os.path.dirname(rel) in 目录集.get(m, set())

    违规, 放行, 同层放行, 检查数, 域外 = [], [], [], 0, 0
    for p in 文件:
        rel = os.path.relpath(p, ZHC).replace("\\", "/")
        受管 = 受治理(rel)
        if 受管:
            检查数 += 1
        else:
            域外 += 1
        try:
            src = io.open(p, encoding="utf-8-sig", errors="replace").read()
            tree = ast.parse(src)
        except SyntaxError as e:
            if 受管:
                违规.append(f"{rel}: 无法解析（{e}）")
            continue
        for n in ast.walk(tree):
            mods = []
            if isinstance(n, ast.Import):
                mods = [a.name.split(".")[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mods = [n.module.split(".")[0]]
            for m in mods:
                if m in stems:
                    if (rel, m) in 白名单:
                        放行.append(f"{rel} → import {m}")
                    elif 同层(rel, m):
                        同层放行.append(f"{rel} → import {m}")
                    elif 受管:
                        违规.append(f"{rel}:{n.lineno} import {m}")
        # 动态导入（importlib.import_module）同样计入
        for m in re.findall(r'import_module\(\s*["\']([\w\.]+)["\']', src):
            m = m.split(".")[0]
            if m in stems:
                if (rel, m) in 白名单:
                    放行.append(f"{rel} → 动态 import_module({m})")
                elif 同层(rel, m):
                    同层放行.append(f"{rel} → 动态 import_module({m})")
                elif 受管:
                    违规.append(f"{rel}: 动态 import_module({m})")
    判定 = "PASS" if not 违规 else "FAIL"
    记("C01", "治理域层间只经 CLI/文件契约通信，源码级依赖仅白名单单向放行（同目录同层互引不计）",
       判定, f"治理域扫描 {检查数} 个 .py（域外 {域外} 个不计：TYR 实验区 + 分发包副本 + 会话中间产物）；违规 {len(违规)}；白名单放行 {len(放行)}；同层互引 {len(同层放行)}（不计）",
       "违规：" + "；".join(违规[:6]) if 违规 else "放行：" + "；".join((放行 + 同层放行)[:6]))


# ------------------------------------------------- C02 冻结档案账实相符
def c02():
    """冻结档案账实相符：遍历 推理/冻结/ 下各冻结档案，逐件核验 SHA256。

    兼容三种记录形态：①『契约件』名->{快照, SHA256}；②『源码』{快照路径, SHA256}；
    ③『配套件』dict 或 list（list 用 名称/快照路径）。一份档案多形态可并存，全部纳入核验。
    """
    坏, 共件, 档数 = [], 0, 0
    for 目录 in sorted(os.listdir(FZROOT)):
        fp = os.path.join(FZROOT, 目录, "冻结档案.json")
        if not os.path.isfile(fp):
            continue
        档数 += 1
        try:
            档 = json.load(io.open(fp, encoding="utf-8"))
        except Exception:
            坏.append(f"{目录} 档案不可解析")
            continue
        件表 = []
        for 名, 信息 in (档.get("契约件") or {}).items():
            件表.append((名, (信息 or {}).get("快照") or os.path.join(FZROOT, 目录, 名), 信息 or {}))
        源 = 档.get("源码")
        if isinstance(源, dict):
            件表.append(("源码", 源.get("快照路径") or 源.get("快照"), 源))
        配 = 档.get("配套件")
        if isinstance(配, dict):
            for 名, 信息 in 配.items():
                件表.append((名, (信息 or {}).get("快照") or (信息 or {}).get("快照路径"), 信息 or {}))
        elif isinstance(配, list):
            for 信息 in 配:
                if isinstance(信息, dict):
                    件表.append((信息.get("名称", "配套件"), 信息.get("快照路径") or 信息.get("快照"), 信息))
        for 名, 路, 信息 in 件表:
            共件 += 1
            路 = 定(路)
            期望 = 信息.get("SHA256") or 信息.get("快照SHA256")
            if not 路 or not os.path.exists(路):
                坏.append(f"{目录}/{名} 缺文件")
            elif not 期望:
                坏.append(f"{目录}/{名} 未记指纹")
            elif sha(路) != 期望:
                坏.append(f"{目录}/{名} SHA 不符")
    判定 = "PASS" if not 坏 else "FAIL"
    记("C02", "冻结档案内每件 SHA256 与磁盘文件一致", 判定,
       f"档案 {档数} 份、核对 {共件} 件；不符 {len(坏)}", "；".join(坏))


# ------------------------------------------------- C03 线上编译器 == 冻结快照
def c03():
    线上 = os.path.join(ZHC, "zhc.py")
    _候选 = sorted(glob.glob(os.path.join(FZ, "zhc_基线_*.py")))
    assert len(_候选) == 1, "冻结目录内 zhc 基线件应唯一，实得 %r" % _候选
    冻结 = _候选[0]
    a, b = sha(线上), sha(冻结)
    判定 = "PASS" if a == b else "WARN"
    摘要 = "线上 zhc.py 与冻结快照同源" if a == b else "线上编译器已偏离冻结快照，须先跑契约指纹复核再改契约"
    记("C03", "线上编译器与第 0 级冻结编译器同源（偏离即触发契约复核）", 判定,
       摘要, f"线上 {a[:16]}… / 冻结 {b[:16]}…")


# ------------------------------------------------- C04 契约快照未被篡改
def c04():
    方案件 = 契约
    # 冻结件名直接取契约件同名：版本号只在 FZ / 契约 两处出现，避免第三处硬编码漏改
    # （1.6 之前此处写死 契约_1.5.json，切版本时极易只改路径不改文件名 → C04 假绿）
    冻结件 = os.path.join(FZ, os.path.basename(契约))
    a, b = sha(方案件), sha(冻结件)
    判定 = "PASS" if a == b else "FAIL"
    记("C04", "方案目录契约与冻结快照逐字节一致（冻结后不得手改）", 判定,
       "一致" if a == b else "已被改动，冻结件失效", f"{a[:16]}… / {b[:16]}…")


# ------------------------------------------------- C05 契约语义 == 编译器反射
def c05():
    src = io.open(os.path.join(ZHC, "zhc.py"), encoding="utf-8").read()
    want = {"KEYWORDS", "BUILTIN_DOC", "TYPE_KW"}
    got = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name) and t.id in want:
                    try:
                        got[t.id] = ast.literal_eval(n.value)
                    except Exception:
                        pass
    c = json.load(io.open(契约, encoding="utf-8"))
    问题 = []
    kw_now = set(got.get("KEYWORDS") or [])
    kw_契约 = set(c["①语法集"]["关键字全表"])
    if not kw_now <= kw_契约:
        问题.append("契约缺关键字 " + ",".join(sorted(kw_now - kw_契约)))
    b_now = set((got.get("BUILTIN_DOC") or {}).keys())
    b_契约 = set(c["②内置函数表"]["条目"].keys())
    if b_now != b_契约:
        问题.append(f"内置表不等：新增{len(b_now - b_契约)} 缺失{len(b_契约 - b_now)}")
    t_now = set(got.get("TYPE_KW") or [])
    t_契约 = set(c["①语法集"]["类型映射"].keys())
    if t_now != t_契约:
        问题.append("类型词不等 " + ",".join(sorted(t_now ^ t_契约)))
    码_now = set(re.findall(r"\[(E\d{3})\]", src))
    码_契约 = set(c["③错误结构"]["已落地码位"].keys())
    if 码_now != 码_契约:
        问题.append(f"错误码不等：新增{sorted(码_now - 码_契约)} 消失{sorted(码_契约 - 码_now)}")
    判定 = "PASS" if not 问题 else "FAIL"
    记("C05", "契约语义与当前编译器反射一致（关键字⊆ / 内置= / 类型= / 错误码=）", 判定,
       f"关键字 {len(kw_now)}⊆{len(kw_契约)}，内置 {len(b_now)}={len(b_契约)}，类型 {len(t_now)}={len(t_契约)}，码位 {len(码_now)}={len(码_契约)}",
       "；".join(问题))


# ------------------------------------------------- C06 LSP / DAP 双副本一致
def c06():
    a = os.path.join(ZHC, "编辑器", "zhc-lsp", "zhc_lsp.py")
    b = os.path.join(ZHC, "编辑器", "zhc-vscode", "zhc-lsp", "zhc_lsp.py")
    坏 = []
    if not os.path.exists(a) or not os.path.exists(b):
        坏.append("副本缺失")
    else:
        x, y = sha(a), sha(b)
        if x != y:
            坏.append(f"双副本漂移 {x[:12]}≠{y[:12]}")
    # DAP 适配器同属「编辑器根真源 + 随包副本」格局，分叉会导致装了扩展却驱动旧适配器
    c = os.path.join(ZHC, "编辑器", "zhc-dap", "zhc_dap.py")
    d = os.path.join(ZHC, "编辑器", "zhc-vscode", "zhc-dap", "zhc_dap.py")
    if not os.path.exists(c) or not os.path.exists(d):
        坏.append("DAP 副本缺失")
    else:
        u, v = sha(c), sha(d)
        if u != v:
            坏.append(f"DAP 双副本漂移 {u[:12]}≠{v[:12]}")
    判定 = "PASS" if not 坏 else "FAIL"
    记("C06", "LSP / DAP 双副本（编辑器根 / vsix 内）逐字节一致", 判定,
       "一致" if not 坏 else "；".join(坏), "")


# ------------------------------------------------- C07 基线数据可复核
def c07():
    要 = {"基线_L1_base.json": (30, 100), "基线_L1_exp1提示补强.json": (34, 100)}
    坏, 摘要 = [], []
    for 名, (期望ok, 期望总) in 要.items():
        p = os.path.join(基线目录, 名)
        if not os.path.exists(p):
            坏.append(f"{名} 缺失")
            continue
        d = json.load(io.open(p, encoding="utf-8"))
        R = d.get("结果", {})
        ok, tot = sum(1 for v in R.values() if v.get("ok")), len(R)
        摘要.append(f"{名.replace('基线_L1_','')} {ok}/{tot}={ok/tot*100:.1f}%")
        if (ok, tot) != (期望ok, 期望总):
            坏.append(f"{名} 数值偏离报告（{ok}/{tot}）")
        if d.get("口径", {}).get("口径版本") != "BASELINE-L1-1.0":
            坏.append(f"{名} 口径版本缺失")
    判定 = "PASS" if not 坏 else "FAIL"
    记("C07", "第 1 级基线数据在库、口径标注完整、数值与正式报告一致（30.0% / 34.0%）",
       判定, "；".join(摘要), "；".join(坏))


# ------------------------------------------------- C08 冻结台账
def c08():
    """冻结台账可解析、必备条目在册、每条指纹逐件核验（快照 / 契约主件 / 配套件）。

    指纹口径：条目内若有『快照SHA256』则以其为快照(快照字段所指文件)的基准；
    否则退回用条目『SHA256』比对快照。声明了『契约主件』的条目额外核验该件。
    『配套件』无论哪种口径都逐件核验。任一不符即 FAIL，不再降级为提示。

    归档口径（2026-12-08 起）：台账顶层『归档包核盘口径_2026-12-08』列出已清理的
    ZHC-DIST 历史版本；这些条目只核记录字段完整，不核磁盘可达与指纹（实体已清，
    源码已演进、历史字节不可复现）。台账末条当前发布件照旧逐包核字节＋SHA256＋同源。
    """
    j = json.load(io.open(台账, encoding="utf-8"))
    版本 = {v["版本"]: v for v in j.get("版本", [])}
    # 归档口径：ZHC-DIST 历史 zip 实体已清理（源码演进，历史字节不可复现），
    # 台账按『只增不改』留作签发记录。归档条目只核记录字段完整，不核磁盘可达与指纹；
    # 未入归档的条目（当前发布件）仍逐包核字节＋SHA256＋包内内核同源。
    归档 = set((j.get("归档包核盘口径_2026-12-08") or {}).get("归档版本") or [])
    问题, 摘要 = [], []
    必备 = ("TYR-1.48", "ZHC-LANG-1.0", "ZHC-AGENT-1.0", "ZHC-LSP-1.0")
    for 必 in 必备:
        if 必 not in 版本:
            问题.append(f"台账缺 {必}")

    for 名, v in 版本.items():
        快照 = v.get("快照", "")
        # 对外分发包条目（ZHC-DIST-*）：核验对象是『包』列表，而非单一快照文件。
        # 逐包核 可达/字节/SHA256；若声明『包内内核』，再核同源件指纹是否仍相符。
        包表 = v.get("包") or []
        if not 快照 and 包表:
            if 名 in 归档:
                # 归档件：磁盘实体已清理，只核记录字段完整（文件/字节/SHA256 齐备）
                缺 = [((包 or {}).get("文件") or "?") for 包 in 包表
                      if not (包 or {}).get("SHA256") or (包 or {}).get("字节") is None]
                if 缺:
                    问题.append(f"{名} 归档条目记录不全（缺字节或 SHA256）：{'、'.join(缺)}")
                摘要.append(f"{名}(归档包{len(包表)}·不核盘)")
                continue
            for 包 in 包表:
                路 = (包 or {}).get("文件", "")
                包路 = 定(路)
                if not 路 or not os.path.exists(包路):
                    问题.append(f"{名} 包 {路} 路径不可达")
                    continue
                if 包.get("字节") is not None and os.path.getsize(包路) != 包["字节"]:
                    问题.append(f"{名} 包 {路} 字节不符（声明 {包['字节']} 实际 {os.path.getsize(包路)}）")
                elif sha(包路) != 包.get("SHA256"):
                    问题.append(f"{名} 包 {路} SHA 不符")
            内核 = v.get("包内内核") or {}
            同源 = 内核.get("同源于", "")
            if 同源:
                源路 = 定(同源.split("（")[0].strip())
                if not os.path.exists(源路):
                    问题.append(f"{名} 包内内核同源件不可达：{同源}")
                elif 内核.get("SHA256") and sha(源路) != 内核["SHA256"]:
                    问题.append(f"{名} 包内内核与同源件 SHA 不符")
            摘要.append(f"{名}(包{len(包表)}+内核)")
            continue
        快照 = 定(快照)
        if not 快照 or not os.path.exists(快照):
            问题.append(f"{名} 快照路径不可达")
            continue
        基 = v.get("快照SHA256") or v.get("SHA256")
        if not 基:
            问题.append(f"{名} 未声明快照指纹")
        elif sha(快照) != 基:
            问题.append(f"{名} 快照 SHA 不符（声明 {基[:12]}… 实际 {sha(快照)[:12]}…）")
        主件 = v.get("契约主件") or {}
        if 主件:
            路 = 定(主件.get("快照") or 主件.get("路径") or "")
            if not 路 or not os.path.exists(路):
                问题.append(f"{名} 契约主件路径不可达")
            elif sha(路) != 主件.get("SHA256"):
                问题.append(f"{名} 契约主件 SHA 不符")
        配套 = v.get("配套件") or {}
        for 件, 信息 in 配套.items():
            路 = 定((信息 or {}).get("快照") or (信息 or {}).get("路径") or "")
            if not 路 or not os.path.exists(路):
                问题.append(f"{名} 配套件 {件} 路径不可达")
            elif sha(路) != 信息.get("SHA256"):
                问题.append(f"{名} 配套件 {件} SHA 不符")
        摘要.append(f"{名}({'快照+契约主件' if 主件 else '快照'}+配套{len(配套)})")

        # 线上件条目：核对线上源文件与冻结副本是否仍逐字节一致（冻结后手改即漂移）
        # 受控演进：冻结件允许按批次演进，但每一次改动都必须在同目录『变更单.json』登记，
        # 且链条必须闭合——首条改前SHA == 冻结副本SHA、逐条改前 == 上一条改后、末条改后 == 线上实际。
        # 漏登、断链、改后与线上不符，一律仍判漂移（等价于手改），不给「先改后补」留口子。
        if v.get("线上件"):
            try:
                档 = json.load(io.open(快照, encoding="utf-8"))
            except Exception:
                档 = {}
            链 = {}
            单路 = os.path.join(os.path.dirname(快照), "变更单.json")
            if os.path.exists(单路):
                try:
                    单 = json.load(io.open(单路, encoding="utf-8"))
                    for c in 单.get("变更") or []:
                        链.setdefault(c.get("件") or "", []).append(c)
                except Exception:
                    问题.append(f"{名} 变更单不可解析：{单路}")
            待核 = [(件名, (信息 or {}).get("原路径"), (信息 or {}).get("快照"))
                    for 件名, 信息 in (档.get("契约件") or {}).items()]
            # 配套件同样纳入：清单里给配套件补一个『原路径』即启用线上偏离检测
            # （配套件此前只核冻结副本自身指纹，线上件被改写无人察觉，是守护缺口）。
            for 件名, 信息 in 配套.items():
                if (信息 or {}).get("原路径"):
                    待核.append((件名, 信息.get("原路径"), 信息.get("快照")))
            for 件名, 原路, 快路 in 待核:
                原 = 定(原路 or "")
                快 = 定(快路 or "")
                if not 原 or not 快 or not (os.path.exists(原) and os.path.exists(快)):
                    continue
                现 = sha(原)
                冻 = sha(快)
                if 现 == 冻:
                    continue
                记链 = 链.get(件名) or []
                成链 = bool(记链)
                if 成链:
                    前 = 冻
                    for c in 记链:
                        if (c.get("改前SHA") or "") != 前:
                            成链 = False
                            break
                        前 = c.get("改后SHA") or ""
                    if 成链 and 前 != 现:
                        成链 = False
                if not 成链:
                    问题.append(f"{名}/{件名} 线上已偏离冻结副本且变更单链不成立")
                else:
                    摘要.append(f"{名}/{件名} 受控演进 {len(记链)} 处")

    判定 = "FAIL" if 问题 else "PASS"
    记("C08", "冻结台账可解析、必备条目在册、快照与配套件指纹逐件相符", 判定,
       f"在册 {len(版本)} 条：" + "、".join(摘要), "；".join(问题))


# ------------------------------------------------- C09 宪章与检查项同步
def c09():
    """宪章在库、必备章节与铁律齐备、§5.3 检查项清单与脚本实现完全一致（防文档与代码脱钩）。"""
    方案 = os.path.join(ZHC, "方案")
    候选 = sorted(g for g in os.listdir(方案)
                  if g.startswith("架构宪章_ZHC-") and g.endswith(".md"))
    if not 候选:
        记("C09", "架构宪章在库、章节与铁律齐备、§5.3 检查项与脚本实现一致", "FAIL",
           "方案目录下无 架构宪章_ZHC-*.md", "")
        return
    宪章名 = 候选[-1]
    txt = io.open(os.path.join(方案, 宪章名), encoding="utf-8").read()
    问题, 摘要 = [], []

    for 章 in ("第 0 章", "第 1 章", "第 2 章", "第 3 章", "第 4 章", "第 5 章"):
        if not re.search(r"^## " + 章, txt, re.M):
            问题.append("缺 " + 章)

    for 条 in ("A-2.1", "A-2.2", "A-2.3", "A-2.4", "A-2.5", "A-2.6"):
        pat = r"^### " + 条.replace(".", r"\.")
        if not re.search(pat, txt, re.M):
            问题.append("缺铁律 " + 条)

    for 附 in ("## 附录 A", "## 附录 B", "## 附录 C"):
        if 附 not in txt:
            问题.append("缺 " + 附[3:])

    # §5.3 声明 vs 脚本实际实现（对称差必须为空）
    实现 = {x.upper() for x in re.findall(
        r"^def (c\d{2})\(", io.open(os.path.abspath(__file__), encoding="utf-8").read(), re.M)}
    段 = txt.split("### 5.3", 1)
    声明 = set()
    if len(段) == 2:
        声明 = {x.upper() for x in re.findall(r"^\|\s*(C\d{2})\s*\|", 段[1].split("### 5.4")[0], re.M)}
    else:
        问题.append("缺 §5.3 检查项表")
    if 实现 - 声明:
        问题.append("宪章 §5.3 漏登：" + ",".join(sorted(实现 - 声明)))
    if 声明 - 实现:
        问题.append("宪章 §5.3 多登未实现：" + ",".join(sorted(声明 - 实现)))

    # 标题版本 vs 附录 C 最新修订版本
    m = re.search(r"^# ZHC 生态 · 架构宪章 ([0-9]+\.[0-9]+)", txt, re.M)
    标题版 = m.group(1) if m else None
    修订 = re.findall(r"^\|\s*([0-9]+\.[0-9]+)\s*\|", txt.split("## 附录 C", 1)[-1], re.M)
    最新 = 修订[-1] if 修订 else None
    if not 标题版:
        问题.append("标题缺版本号")
    elif 最新 and 标题版 != 最新:
        问题.append(f"标题版本 {标题版} 与附录 C 最新修订 {最新} 不一致")

    摘要.append(f"{宪章名}；实现 {len(实现)} 项 / §5.3 声明 {len(声明)} 项；版本 {标题版}")
    判定 = "PASS" if not 问题 else "FAIL"
    记("C09", "架构宪章在库、章节与铁律齐备、§5.3 检查项与脚本实现一致（防文档与代码脱钩）",
       判定, "；".join(摘要), "；".join(问题))


def c10():
    """发布产物体核验：最新 .vsix 内 LSP 副本与打包源逐字节一致、版本号与 package.json 同步。

    设此项的由来：C06 只比对「编辑器/zhc-lsp」与「编辑器/zhc-vscode/zhc-lsp」两份打包源，
    不含已构建的 .vsix 产物。一旦打包源更新而 vsix 未重打，产物内仍嵌旧版 LSP，
    装上后编辑器侧静默失效——源码层全绿而发布件带缺陷，属 C06 的检查盲区。
    """
    import zipfile
    ext = os.path.join(ZHC, "编辑器", "zhc-vscode")
    条款 = ("发布产物体核验：最新 .vsix 内 zhc_lsp.py 与打包源逐字节一致、"
            "vsix 版本与 package.json 同步、Skill 各渠道内包版本同号（防产物与源码分叉、防同渠道同次发版多号）")
    源LSP = os.path.join(ext, "zhc-lsp", "zhc_lsp.py")
    源包 = os.path.join(ext, "package.json")
    源DAP = os.path.join(ext, "zhc-dap", "zhc_dap.py")
    源脚本 = os.path.join(ext, "src", "extension.js")
    if not (os.path.isfile(源LSP) and os.path.isfile(源包)):
        记("C10", 条款, "FAIL", "打包源缺失", f"缺 {ext} 下 zhc-lsp/zhc_lsp.py 或 package.json")
        return
    vsixs = sorted(g for g in os.listdir(ext) if g.lower().endswith(".vsix"))
    if not vsixs:
        记("C10", 条款, "FAIL", "编辑器/zhc-vscode 下无 .vsix 产物", ext)
        return

    def 版本键(n):
        m = re.search(r"(\d+)\.(\d+)\.(\d+)\.vsix$", n, re.I)
        return tuple(int(x) for x in m.groups()) if m else (-1, -1, -1)

    最新 = max(vsixs, key=版本键)
    源sha = sha(源LSP)
    源版 = json.load(io.open(源包, encoding="utf-8")).get("version")
    内sha = 内版 = None
    问题 = []
    try:
        with zipfile.ZipFile(os.path.join(ext, 最新)) as z:
            内件 = [n for n in z.namelist()
                    if n.replace("\\", "/").endswith("extension/zhc-lsp/zhc_lsp.py")]
            if not 内件:
                问题.append("vsix 内无 extension/zhc-lsp/zhc_lsp.py")
            else:
                内sha = hashlib.sha256(z.read(内件[0])).hexdigest()
            包件 = [n for n in z.namelist()
                    if n.replace("\\", "/").endswith("extension/package.json")]
            if not 包件:
                问题.append("vsix 内无 extension/package.json")
            else:
                内版 = json.loads(z.read(包件[0]).decode("utf-8")).get("version")
            # --- 子核验：调试接入面（0.2.9 起）产物内必须带上适配器与已注册的扩展脚本 ---
            # 由来：debuggers 贡献点、DAP 适配器都在纯源码层，源码检查全绿也拦不住「重打时漏了 zhc-dap/
            # 目录」或「装了旧版无调试能力却当最新发布」这类产物级缺陷，故一律进产物核验。
            内调试 = None
            if 包件:
                内清单 = json.loads(z.read(包件[0]).decode("utf-8"))
                内调试 = (内清单.get("contributes") or {}).get("debuggers") or []
                激 = 内清单.get("activationEvents") or []
                if not 内调试:
                    问题.append("vsix 内 package.json 未声明 contributes.debuggers（发布件不带调试能力）")
                elif (内调试[0] or {}).get("type") != "zhc":
                    问题.append(f"vsix 内 debuggers[0].type={(内调试[0] or {}).get('type')}，应为 zhc")
                if "onDebug:zhc" not in 激:
                    问题.append("vsix 内 activationEvents 缺 onDebug:zhc")
            内DAP件 = [n for n in z.namelist()
                       if n.replace("\\", "/").endswith("extension/zhc-dap/zhc_dap.py")]
            内DAP = None
            if not 内DAP件:
                问题.append("vsix 内无 extension/zhc-dap/zhc_dap.py（调试适配器未随包分发）")
            else:
                内DAP = hashlib.sha256(z.read(内DAP件[0])).hexdigest()
            内脚本件 = [n for n in z.namelist()
                        if n.replace("\\", "/").endswith("extension/src/extension.js")]
            内脚本 = None
            if not 内脚本件:
                问题.append("vsix 内无 extension/src/extension.js")
            else:
                内脚本 = hashlib.sha256(z.read(内脚本件[0])).hexdigest()
            脏件 = [n for n in z.namelist()
                    if "_bak" in n or "__pycache__" in n or n.lower().endswith(".pyc")
                    or "/历史产物/" in n.replace("\\", "/")]
            if 脏件:
                问题.append("vsix 内含备份/缓存残留：" + "、".join(脏件[:3]) +
                          (f" 等 {len(脏件)} 件" if len(脏件) > 3 else ""))
    except Exception as e:  # noqa: BLE001 —— 产物损坏须如实上报，不得静默放过
        问题.append("vsix 不可读：" + str(e))

    if 内sha and 内sha != 源sha:
        问题.append(f"vsix 内 LSP 与打包源不一致（内 {内sha[:12]} / 源 {源sha[:12]}），须重打 vsix")
    if 内版 and 源版 and 内版 != 源版:
        问题.append(f"vsix 版本 {内版} 与 package.json {源版} 不同步，须重打 vsix")
    源DAPsha = sha(源DAP) if os.path.isfile(源DAP) else None
    源脚本sha = sha(源脚本) if os.path.isfile(源脚本) else None
    if not 源DAPsha:
        问题.append("打包源缺 zhc-dap/zhc_dap.py，调试适配器无源可分发")
    elif 内DAP and 内DAP != 源DAPsha:
        问题.append(f"vsix 内 DAP 适配器与打包源不一致（内 {内DAP[:12]} / 源 {源DAPsha[:12]}），须重打 vsix")
    if not 源脚本sha:
        问题.append("打包源缺 src/extension.js")
    elif 内脚本 and 内脚本 != 源脚本sha:
        问题.append(f"vsix 内 extension.js 与打包源不一致（内 {内脚本[:12]} / 源 {源脚本sha[:12]}），须重打 vsix")

    # --- 子核验 3：Skill 各渠道内包版本同号（skill / skillhub / clawhub 各自内部核同号） ---
    # 由来：1.0.5 发布时 skill 走 1.0.5、skillhub 文档版走自有序列 1.0.3，同一次发版出现两个号，
    # 核对时须先判「这个号属哪条序列」。文档目录不含内核脚本、不进包体，故无任何产物级检查会拦住它，
    # 只能在此显式核验。缺 SKILL.md 或读不到版本号同样判 FAIL（不静默放过）。
    # 1.9 调整（2026-11-16，授权 A）：ClawHub 渠道许可条款弱化为 MIT-0 + 归属声明、skillhub.cn 保留
    # 完整《老孟中文编程许可条款》，两渠道包体自此合法分叉、版本号随之分叉。判据由「跨渠道四目录
    # 一律同号」改为「同一渠道内各包必须同号，跨渠道允许不同号（号差仅记入摘要，不判 FAIL）」；
    # 渠道内分叉、渠道缺包、SKILL.md 缺版本仍一律 FAIL。与最新分发包名版本的对齐要求同步取消
    # （ZIP 交付序列已于 1.0.11 终止，两渠道改用目录真源直接发版）。
    分发根 = os.path.join(ZHC, "分发")
    渠道期望 = [("skill", 2), ("skillhub", 4), ("clawhub", 4)]
    目版 = {}
    包总数 = 0
    提示 = []
    for 渠道, 期望数 in 渠道期望:
        根 = os.path.join(分发根, 渠道)
        if not os.path.isdir(根):
            问题.append(f"缺 {渠道}/ 渠道目录")
            continue
        子包 = sorted(g for g in os.listdir(根) if os.path.isdir(os.path.join(根, g)))
        if len(子包) != 期望数:
            问题.append(f"{渠道}/ 下包目录 {len(子包)} 个（应为 {期望数}）：" + "、".join(子包))
        渠道版 = {}
        for 包 in 子包:
            文 = os.path.join(根, 包, "SKILL.md")
            标签 = f"{渠道}/{包}"
            if not os.path.isfile(文):
                问题.append(f"{标签} 缺 SKILL.md")
                continue
            m = re.search(r"^\s*version:\s*([0-9]+\.[0-9]+\.[0-9]+)", io.open(文, encoding="utf-8").read(), re.M)
            if not m:
                问题.append(f"{标签}/SKILL.md 无 metadata.version")
                continue
            渠道版[包] = m.group(1)
            包总数 += 1
            # README 若声明版本，必须与 SKILL.md 同步（防只改一处）
            读 = os.path.join(根, 包, "README.md")
            if os.path.isfile(读):
                r = io.open(读, encoding="utf-8").read()
                m2 = (re.search(r"\|\s*技能版本\s*\|\s*([0-9]+\.[0-9]+\.[0-9]+)", r)
                      or re.search(r"Skill 版本\s*([0-9]+\.[0-9]+\.[0-9]+)", r))
                if m2 and m2.group(1) != m.group(1):
                    问题.append(f"{标签}：SKILL.md {m.group(1)} 与 README {m2.group(1)} 不一致")
        if 渠道版:
            # 强制项：同一渠道内各包必须同处一个发布列（MAJOR.MINOR）——这才是「防同渠道多序列」的实质
            列 = sorted({v.rsplit(".", 1)[0] for v in 渠道版.values()})
            if len(列) > 1:
                问题.append(f"{渠道}/ 内各包不在同一发布列（MAJOR.MINOR）但号：" +
                          "、".join(f"{k}={v}" for k, v in 渠道版.items()))
            elif len(set(渠道版.values())) > 1:
                # 提示项：同一发布列内补丁位可因单包内容变更独立递增（1.0.13 期 skillhub 只修 zhc/agent
                # 的对外披露错误、授权 A 只升携许可改动的包，属正常），不判 FAIL，但记入提示待下次发版对齐
                提示.append(f"{渠道}/ 内各包补丁位不同号（同一发布列 {列[0]}）：" +
                          "、".join(f"{k}={v}" for k, v in 渠道版.items()))
            目版[渠道] = 渠道版
    # 分发包版本仅作参考展示：ZIP 序列已止于 1.0.11，不再要求与渠道真源版本对齐
    包版 = None
    try:
        台账 = json.load(io.open(os.path.join(ZHC, "推理", "冻结", "清单.json"), encoding="utf-8"))
        dist = [v for v in 台账.get("版本", []) if str(v.get("版本", "")).startswith("ZHC-DIST-")]
        if dist:
            名 = ((dist[-1].get("包") or [{}])[0].get("文件") or "").replace("\\", "/").split("/")[-1]
            m3 = re.search(r"([0-9]+\.[0-9]+\.[0-9]+)\.zip$", 名)
            包版 = m3.group(1) if m3 else None
    except Exception as e:  # noqa: BLE001
        问题.append("台账不可读，无法核对分发包版本：" + str(e))

    def _渠道串(c, v):
        版 = sorted(set(v.values()))
        if len(版) == 1:
            return f"{c} 同号 {版[0]}"
        列 = sorted({x.rsplit(".", 1)[0] for x in 版})
        if len(列) == 1:
            return f"{c} 列 {列[0]}.x 补丁 " + "/".join(x.rsplit(".", 1)[1] for x in 版)
        return f"{c} 发布列分叉 " + "/".join(版)

    渠道摘要 = "；".join(_渠道串(c, v) for c, v in 目版.items())
    摘要 = (f"最新产物 {最新}；内 LSP {str(内sha)[:12]} / 源 {源sha[:12]}；"
            f"版本 vsix {内版} / package.json {源版}；"
            f"Skill {包总数} 包 → {渠道摘要}；ZIP 分发包（历史序列）{包版}")
    记("C10", 条款, "FAIL" if 问题 else ("WARN" if 提示 else "PASS"), 摘要,
       "；".join(问题 + 提示))


# ------------------------------------------------- C11 四目录口径 ≡ 冻结契约
def c11():
    """Skill 四目录的语言面计数必须与冻结契约实测同值，且两渠道参考件同源。

    设此项的由来：1.0.5 发布后四个目录分成两派——`skill/` 写「关键字 72」、`skillhub/`
    写「关键字 44」，references 头部契约还停在 `ZHC-LANG-1.4` / `1.0`。两派数字都能在契约里
    找到出处（72 是保留词总数、44 是纯关键字），所以没有任何既有检查会把它当错误抓出来：
    C10 只核版本号是否同号，C02 / C05 只核契约与编译器，文档里写的数字无人复核。
    故此项把「文档写的数 == 契约实测的数」变成机检。

    刻意不硬编码 44 / 72 / 39：真值一律从契约件现算，契约一变而文档不改即 FAIL。
    这样它才是核验，不是把 1.0.6 的结论抄进代码里再自己夸自己通过。
    """
    条款 = ("Skill 四目录口径 ≡ 冻结契约：references 头部五项计数与契约实测同值、"
            "契约版本已追平当前版、README 语言规模行与 SKILL 计数标题不与之矛盾、"
            "两渠道 references 同源（防文档数字凭记忆写、防一边改了另一边忘）")
    if not os.path.isfile(契约):
        记("C11", 条款, "FAIL", "契约件缺失", 契约)
        return
    try:
        契 = json.load(io.open(契约, encoding="utf-8"))
        语 = 契["①语法集"]
        组 = 语["分组"]
        全表 = 语["关键字全表"]
        内置数 = int(契["②内置函数表"]["总数"])
        内置条 = 契["②内置函数表"]["条目"]
        类型数 = len(语["类型映射"])
        码位 = len(契["③错误结构"]["已落地码位"])
        契约版 = str(契.get("契约族版本") or "")
    except Exception as e:  # noqa: BLE001 —— 契约不可解析须如实上报
        记("C11", 条款, "FAIL", "契约件不可解析", str(e))
        return

    # 关键字全表 72 实为「保留词表」：44 个纯关键字（43 组内 ＋ 未入组的「空」）
    # ＋ 28 个同属保留词的内置函数名。故纯关键字不能直接取全表条数——1.0.5 把 72 当
    # 「关键字」写进文档、再与「内置 39」并列，根因就在这一层没拆开。
    # 另有一处易错：`输入` 既是关键字又在内置函数表内，全表中只出现一次，须只计一次。
    内置集 = set(内置条)
    组内 = sum(len(v) for v in 组.values())
    组项 = set()
    for v in 组.values():
        组项 |= set(v)
    组外 = [w for w in 全表 if w not in 组项]
    组外内置 = [w for w in 组外 if w in 内置集]
    组外纯 = [w for w in 组外 if w not in 内置集]
    纯关键字 = 组内 + len(组外纯)
    保留词 = len(全表)
    实 = {"关键字": 纯关键字, "保留词": 保留词, "内置": 内置数,
          "类型": 类型数, "错误码": 码位}

    问题 = []
    # 契约自身必须自洽，否则下面的比对基准就是假的
    if len(内置条) != 内置数:
        问题.append(f"契约自身不自洽：②内置函数表.总数 {内置数} 与条目数 {len(内置条)} 不等")
    乱入 = [w for w in 组外纯 if w != "空"]
    if 乱入:
        问题.append(f"关键字全表存在既未分组、又非内置名、又非「空」的项：{乱入[:6]}")
    if 纯关键字 + len(组外内置) != 保留词:
        问题.append(f"契约自身不自洽：纯关键字 {纯关键字} ＋ 组外内置名 {len(组外内置)} "
                    f"≠ 保留词 {保留词}")
    if 组项 & 内置集 and len(组项 & 内置集) != 1:
        问题.append(f"组内关键字与内置名交叠异常：{sorted(组项 & 内置集)[:6]}（预期仅「输入」）")

    四目录 = [os.path.join("skill", "laomeng-zhc"),
              os.path.join("skill", "laomeng-zhc-agent"),
              os.path.join("skillhub", "laomeng-zhc"),
              os.path.join("skillhub", "laomeng-zhc-agent")]
    分发根 = os.path.join(ZHC, "分发")
    现版 = "ZHC-LANG-" + (契约版 or "1.6")
    # 匹配任意 ZHC-LANG-1.x，再与现版比对：1.6 之前此处写的是 `1\.[0-4]`，
    # 只能抓 1.0~1.4，切到 1.6 后若某目录仍写 1.5 会漏抓（假绿）。改成「凡不是现版就报」，
    # 此后每加一版都不必再回来改这条正则。
    旧版式 = re.compile(r"ZHC-LANG-1\.\d+")
    口径件 = {}
    参考件 = {}

    for 目 in 四目录:
        标签 = 目.replace(os.sep, "/")
        根 = os.path.join(分发根, 目)

        # --- 1. references/快速参考.md 头部口径行（四目录最核心的对外表述） ---
        快 = os.path.join(根, "references", "快速参考.md")
        if not os.path.isfile(快):
            问题.append(f"{标签} 缺 references/快速参考.md")
        else:
            参考件[标签] = sha(快)
            头 = "\n".join(io.open(快, encoding="utf-8").read().split("\n")[:6])
            口径件[标签] = 头
            if 现版 not in 头:
                问题.append(f"{标签}/references 头部未声明契约 {现版}")
            旧 = 旧版式.search(头)
            if 旧 and 旧.group(0) != 现版:
                问题.append(f"{标签}/references 头部声明的契约非当前版：{旧.group(0)} ≠ {现版}")
            for 名, 值 in 实.items():
                if not re.search(rf"{名}\s*{值}(?!\d)", 头):
                    问题.append(f"{标签}/references 头部「{名}」未按实测写作 {值}")

        # --- 2. README 语言规模行 ---
        读 = os.path.join(根, "README.md")
        if os.path.isfile(读):
            行 = [l for l in io.open(读, encoding="utf-8").read().split("\n")
                  if "关键字" in l and "保留词" in l]
            if not 行:
                问题.append(f"{标签}/README.md 无同时含「关键字」「保留词」的语言规模行")
            else:
                合 = " ".join(行)
                for 名 in ("关键字", "保留词"):
                    if not re.search(rf"{名}\s*{实[名]}(?!\d)", 合):
                        问题.append(f"{标签}/README 语言规模行「{名}」未按实测写作 {实[名]}")
                if not re.search(rf"内置(?:函数)?\s*{实['内置']}(?!\d)", 合):
                    问题.append(f"{标签}/README 语言规模行「内置」未按实测写作 {实['内置']}")

        # --- 3. SKILL.md：凡自行声明计数处一律核值（存在即须对，不强制存在） ---
        技 = os.path.join(根, "SKILL.md")
        if os.path.isfile(技):
            文 = io.open(技, encoding="utf-8").read()
            for 标题, 名 in (("关键字", "关键字"), ("内置函数", "内置")):
                for m in re.finditer(rf"^##\s*{标题}（\s*(\d+)", 文, re.M):
                    if int(m.group(1)) != 实[名]:
                        问题.append(f"{标签}/SKILL.md 标题「{标题}（{m.group(1)}」与实测 {实[名]} 不符")
            for m in re.finditer(r"语言面计数[:：](.+)", 文):
                段 = m.group(1)
                for 名, 词 in (("关键字", "关键字"), ("保留词", "保留词"),
                               ("内置", "内置函数"), ("类型", "类型名"), ("错误码", "错误码")):
                    if not re.search(rf"{词}\s*{实[名]}(?!\d)", 段):
                        问题.append(f"{标签}/SKILL.md 语言面计数行「{词}」未按实测写作 {实[名]}")

    # --- 4. 两渠道参考件同源（skill/ 与 skillhub/ 是同一份内容的两条投放渠道） ---
    if len(set(参考件.values())) > 1:
        问题.append("四目录 references/快速参考.md 不同源：" +
                    "、".join(f"{k}={v[:12]}" for k, v in 参考件.items()))
    全量件 = {}
    全量名 = f"契约_{契约版 or '1.6'}_全量参考.md"
    for 目 in 四目录:
        标签 = 目.replace(os.sep, "/")
        p = os.path.join(分发根, 目, "references", 全量名)
        if not os.path.isfile(p):
            # 1.6 之前此处文件名写死 契约_1.5_全量参考.md，切契约后仍去核 1.5 件，
            # 1.6 件即使缺失或不同源也照样 PASS（假绿）。改为随契约版动态取名，缺件即 FAIL。
            问题.append(f"{标签}/references 缺全量参考件 {全量名}（须与当前契约同版同源）")
        else:
            全量件[标签] = sha(p)
    if len(全量件) == len(四目录) and len(set(全量件.values())) > 1:
        问题.append(f"四目录 references/{全量名} 不同源：" +
                    "、".join(f"{k}={v[:12]}" for k, v in 全量件.items()))

    实串 = " / ".join(f"{k} {v}" for k, v in 实.items())
    摘要 = (f"契约实测 {实串}（组内 {组内} ＋ 组外纯关键字 {len(组外纯)}；"
            f"另组外 {len(组外内置)} 项为同属保留词的内置名、「输入」两表兼属只计一次）；"
            f"四目录口径 {'一律同值' if not any('口径' in x or '头部' in x for x in 问题) else '存在偏差'}；"
            f"references 同源 {len(set(参考件.values())) == 1 and len(参考件) == 4}"
            f"（全量件 {全量名} {len(全量件)}/4、同源 {len(全量件) == 4 and len(set(全量件.values())) == 1}）")
    记("C11", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------------- C12 对外交付清单 ≡ 磁盘实物
def c12():
    """说明.md 第二节交付清单的顶层条目必须与 分发/ 磁盘实物双向一一对应。

    设此项的由来：C09 只核宪章章节与 §5.3 实现是否一致、C11 只核四目录 references /
    README / SKILL.md 的数字口径，而「说明.md 第二节交付清单写得对不对」从来不在任何
    机检范围内。1.0.4 → 1.0.6 连续三轮发行，清单顶层条目都停在旧版而无人察觉——
    发现它的唯一途径是人工逐条比对，即最不可靠的路径。清单是对外交付面的索引，
    索引错则交付无凭（用户照着清单找件，找的是旧号），故把「清单 ≡ 实物」变成机检。

    真值一律现算：条目集合取自磁盘 os.listdir，台账版本取自冻结台账末条 ZHC-DIST，
    此处不硬编码任何文件名或件数，否则本项就退化为把 1.0.6 的现状抄进代码。
    """
    条款 = ("对外交付清单 ≡ 磁盘实物：说明.md 第二节目录树顶层条目与 分发/ 实际项双向一一对应、"
            "通配条目声明件数与实盘相符、当前发布件标记与冻结台账末条 ZHC-DIST 包名集合一致"
            "（防清单停旧版、防盘上有件而清单无名）")
    分发根 = os.path.join(ZHC, "分发")
    说明件 = os.path.join(分发根, "说明.md")
    if not os.path.isfile(说明件):
        记("C12", 条款, "FAIL", "分发/说明.md 缺失，交付清单无从核验", 说明件)
        return
    文 = io.open(说明件, encoding="utf-8").read()
    段 = 文.split("## 二、交付清单", 1)
    if len(段) != 2:
        记("C12", 条款, "FAIL", "说明.md 缺「## 二、交付清单」章节", "")
        return
    块 = re.search(r"```[A-Za-z0-9]*\s*\n(.*?)```", 段[1].split("\n## ", 1)[0], re.S)
    if not 块:
        记("C12", 条款, "FAIL", "交付清单章节内无目录树代码块", "")
        return

    普通, 目录, 通配, 区间 = [], [], [], []
    问题 = []
    for 行 in 块.group(1).split("\n"):
        # 只取树根（分发/）的直接子级：行首即 ├── / └──；子级带 │ 或空格前导，不匹配
        m = re.match(r"^(?:├──|└──)\s+(\S.*)$", 行)
        if not m:
            continue
        切 = re.split(r"\s{2,}", m.group(1).strip(), 1)   # 名字与说明之间至少两空格
        名 = 切[0].strip()
        述 = 切[1].strip() if len(切) > 1 else ""
        if not 名 or 名.rstrip("/") == "分发":
            continue
        # 树上通配条目把件数紧贴在名字后（`*-doc*.zip（8 件）`），须先剥下来并入说明栏，
        # 否则名字里带着「（N 件）」去匹配磁盘，永远匹配不到。
        件尾 = re.search(r"[（(]\s*\d+\s*件\s*[）)]\s*$", 名)
        if 件尾:
            述 = 件尾.group(0) + (" " + 述 if 述 else "")
            名 = 名[:件尾.start()].strip()
        if 名.endswith("/"):
            目录.append((名.rstrip("/"), 述))
        elif "*" in 名 or "?" in 名:
            通配.append((名, 述))
        elif "～" in 名 or "~" in 名:
            q = re.match(r"^(.+?)(\d+\.\d+\.\d+)(\.[0-9A-Za-z]+)\s*[～~]\s*_?"
                         r"(\d+\.\d+\.\d+)(\.[0-9A-Za-z]+)$", 名)
            if not q:
                问题.append(f"区间条目无法解析：{名}")
                continue
            if q.group(3) != q.group(5):
                问题.append(f"区间条目两端后缀不同：{名}")
                continue
            区间.append((q.group(1), tuple(int(x) for x in q.group(2).split(".")),
                         tuple(int(x) for x in q.group(4).split(".")), q.group(3)))
        else:
            if " " in 名:
                问题.append(f"条目名含空格，无法判定文件名：{名}")
                continue
            普通.append((名, 述))

    # 隐藏文件（.DS_Store / desktop.ini 一类）不进交付面，不计入实物
    # 运行时缓存（__pycache__ / node_modules）由工具链随脚本执行自行增删，不是交付物。
    # 若计入实物，本项结果将取决于「上次谁跑过什么脚本」，门禁随之失稳；故与隐藏文件同理
    # 排除在对外交付面之外——这是收紧口径（少算噪声），不是放宽（不减任何真实交付件）。
    _缓存 = {"__pycache__", "node_modules"}
    盘 = sorted(g for g in os.listdir(分发根)
                if not g.startswith(".") and g not in _缓存)
    盘文件 = {g for g in 盘 if os.path.isfile(os.path.join(分发根, g))}
    盘目录 = {g for g in 盘 if os.path.isdir(os.path.join(分发根, g))}
    已登 = set()

    for 名, _ in 普通:
        if 名 in 盘文件:
            已登.add(名)
        else:
            问题.append(f"清单列了磁盘上不存在的文件：{名}")
    for 名, _ in 目录:
        if 名 in 盘目录:
            已登.add(名)
        else:
            问题.append(f"清单列了磁盘上不存在的目录：{名}/")

    for 名, 述 in 通配:
        m = re.search(r"[（(]\s*(\d+)\s*件", 述)
        实 = [g for g in 盘文件 if fnmatch.fnmatch(g, 名)]
        已登 |= set(实)
        if not 实:
            问题.append(f"通配条目「{名}」在磁盘上无匹配")
        elif not m:
            问题.append(f"通配条目「{名}」未声明件数（说明栏应写作「（N 件）」）")
        elif int(m.group(1)) != len(实):
            问题.append(f"通配条目「{名}」声明 {m.group(1)} 件，实盘 {len(实)} 件")

    for 前, 左, 右, 后 in 区间:
        实 = []
        for g in 盘文件:
            if not (g.startswith(前) and g.endswith(后)):
                continue
            中 = g[len(前):len(g) - len(后)]
            if re.fullmatch(r"\d+\.\d+\.\d+", 中) and 左 <= tuple(int(x) for x in 中.split(".")) <= 右:
                实.append(g)
        已登 |= set(实)
        if not 实:
            问题.append(f"区间条目「{前}{'.'.join(str(x) for x in 左)}{后} ～ ...」在磁盘上无匹配")

    未登 = sorted(g for g in 盘 if g not in 已登)
    if 未登:
        问题.append("磁盘有、清单无（实物未登记）：" + "、".join(未登))

    # 当前发布件标记 ≡ 冻结台账末条 ZHC-DIST 的包名集合（防清单标错版本、防两包只标一件）
    标 = {名 for 名, 述 in 普通 if "当前发布件" in 述}
    台账包, 末条 = set(), None
    try:
        账 = json.load(io.open(台账, encoding="utf-8"))
        dist = [v for v in 账.get("版本", []) if str(v.get("版本", "")).startswith("ZHC-DIST-")]
        if dist:
            末条 = dist[-1].get("版本")
            for 包 in (dist[-1].get("包") or []):
                名 = str(包.get("文件") or "").replace("\\", "/").split("/")[-1]
                if 名:
                    台账包.add(名)
    except Exception as e:  # noqa: BLE001 —— 台账不可读须如实上报，不得静默放过
        问题.append("台账不可读，无法核对当前发布件标记：" + str(e))
    if not 台账包:
        问题.append("冻结台账无 ZHC-DIST 条目，当前发布件标记无从核对")
    elif 标 != 台账包:
        问题.append("当前发布件标记与台账末条不符：清单 "
                    f"{'、'.join(sorted(标)) or '（无）'} / 台账 {'、'.join(sorted(台账包))}")

    # ---------------------------------------------- 交付面件的字节与指纹
    # 名字对得上不等于内容对得上。1.0.18 期实测：清单里壳件的名字、位置全对，字节却停在
    # 1.0 期基线 5881344 B，本项照样 PASS —— 因为本项此前只核「名字在不在盘」。对外交付面
    # 的索引对了、内容账却错，用户照文档校验必然失败，故补这一层。
    #
    # 只取三处**结构化且为现态口径**的表格：本文第五节（完整性校验）、本文 21.4（组成与
    # 指纹）、studio/说明.md 第一节（组成）。全文扫描会把十～二十四节的历次快照读数当成
    # 现态依据，那是变更记录而非交付账，扫了只会误报。盘上无此件（历史件已归档）则跳过，
    # 不判错——归档不等于造假。
    核段 = []
    for 起, 止, 签 in (("## 五、完整性校验", "## 六、", "说明.md 五、完整性校验"),
                       ("### 21.4 组成与指纹", "### 21.5", "说明.md 21.4 组成与指纹")):
        分 = 文.split(起, 1)
        核段.append((签, 分[1].split(止, 1)[0] if len(分) == 2 else ""))
    壳文p = os.path.join(分发根, "studio", "说明.md")
    if os.path.isfile(壳文p):
        壳文 = io.open(壳文p, encoding="utf-8").read()
        if "## 一、组成" in 壳文:
            核段.append(("studio/说明.md 一、组成", 壳文.split("## 一、组成", 1)[1].split("## 二、", 1)[0]))
    表行 = re.compile(r"^\|\s*`?([^|`]+?)`?\s*\|\s*(\d{2,10})\s*\|(.*)$")
    件索引 = {}
    for 游, _, 件们 in os.walk(分发根):
        for 一 in 件们:
            件索引.setdefault(一, []).append(os.path.join(游, 一))
    核数, 跳过 = 0, 0
    for 出处, 段文 in 核段:
        for 行 in 段文.splitlines():
            m = 表行.match(行.strip())
            if not m:
                continue
            名, 字数, 余 = m.group(1).strip(), int(m.group(2)), m.group(3)
            印 = re.search(r"`([0-9a-fA-F]{8,64})`", 余)
            if "/" in 名 or "\\" in 名:
                候 = [os.path.join(分发根, *re.split(r"[/\\]", 名))]
            else:
                候 = 件索引.get(名, [])
            候 = [c for c in 候 if os.path.isfile(c)]
            if not 候:
                跳过 += 1
                continue
            for c in 候:
                核数 += 1
                实字节 = os.path.getsize(c)
                if 实字节 != 字数:
                    问题.append(f"{出处} 登记 {名} 为 {字数} B，实盘 {实字节} B")
                    continue
                if 印:
                    实印 = sha(c).upper()
                    声 = 印.group(1).upper()
                    if not (实印 == 声 if len(声) >= 64 else 实印.startswith(声)):
                        问题.append(f"{出处} 登记 {名} 指纹 {声}，实盘 {实印}")

    # ---------------------------------------------- 壳件三副本一性与台账声明
    # 壳 exe 不进冻结面（ZHC-STUDIO-1.1「不冻结」只登记指纹与字节），但同一枚 exe 在工程内
    # 存三处副本：分发/studio（对外交付）、target/release（构建产物）、工程根（开发直用）。
    # 任一处落后一版，用户拿到就是旧壳；而本项正文只核「说明.md 登记值 ↔ 分发目录实盘」，
    # target/release 与工程根都不在分发根下，从未进过任何机检范围。1.0 期「分发组成不一致」
    # 挂账即由此遗留（1.0 条目登记 5881344 B，实盘已换 6020608 B 而无人察觉）。故在此核三副
    # 本一性，并把台账末条 ZHC-STUDIO 的「不冻结」声明接上实盘。副本缺失只计跳过，不判错。
    壳名 = "zhc-studio.exe"
    三处 = [("分发/studio", os.path.join(分发根, "studio", 壳名)),
            ("target/release", os.path.join(ZHC, os.pardir, "target", "release", 壳名)),
            ("工程根", os.path.join(ZHC, 壳名))]
    在盘 = [(签, q) for 签, q in 三处 if os.path.isfile(q)]
    壳跳过 = len(三处) - len(在盘)
    if len(在盘) >= 2:
        基准签, 基准q = 在盘[0]
        基准印 = sha(基准q).upper()
        基准字节 = os.path.getsize(基准q)
        核数 += len(在盘) - 1
        for 签, q in 在盘[1:]:
            印 = sha(q).upper()
            字数2 = os.path.getsize(q)
            if 字数2 != 基准字节 or 印 != 基准印:
                问题.append(f"壳件副本不一：{基准签} {基准字节} B/{基准印[:8]}，"
                            f"{签} {字数2} B/{印[:8]}（落后一版即用户拿到旧壳）")
    # 台账末条 ZHC-STUDIO 的「不冻结」声明（截断前缀指纹 + 字节）须与实盘对得上
    壳声明 = ""
    try:
        import json as _js
        台p = os.path.join(ZHC, "推理", "冻结", "清单.json")
        _d = _js.load(io.open(台p, encoding="utf-8"))
        _壳们 = [x for x in _d.get("版本", []) if str(x.get("版本", "")).startswith("ZHC-STUDIO")]
        if _壳们:
            末壳 = _壳们[-1]
            壳声明 = str(末壳.get("不冻结", ""))
            if 在盘:
                印首 = sha(在盘[0][1]).upper()
                字首 = os.path.getsize(在盘[0][1])
                声印 = re.search(r"([0-9a-fA-F]{16,64})", 壳声明)
                声字 = re.search(r"(\d{6,10})\s*字节", 壳声明)
                if 声印:
                    核数 += 1
                    if not 印首.lower().startswith(声印.group(1).lower()):
                        问题.append(f"台账 {末壳['版本']} 声明壳指纹 {声印.group(1)}，实盘 {印首}")
                if 声字:
                    核数 += 1
                    if int(声字.group(1)) != 字首:
                        问题.append(f"台账 {末壳['版本']} 声明壳 {声字.group(1)} 字节，实盘 {字首} B")
        else:
            问题.append("冻结台账无 ZHC-STUDIO 条目，壳件声明无从核对")
    except Exception as e:  # noqa: BLE001 —— 台账不可读须如实上报，不得静默放过
        问题.append("壳件台账声明核对中断：" + str(e))

    摘要 = (f"清单顶层 {len(普通) + len(目录) + len(通配) + len(区间)} 条"
            f"（文件 {len(普通)} / 目录 {len(目录)} / 通配 {len(通配)} / 区间 {len(区间)}）；"
            f"磁盘顶层 {len(盘)} 项、未登记 {len(未登)}；当前发布件 {len(标)} 件"
            f"（台账末条 {末条}）；字节指纹复核 {核数} 件（盘上无件跳过 {跳过}）；"
            f"壳件三副本在盘 {len(在盘)}/{len(三处)} 处" + (f"（缺 {壳跳过}）" if 壳跳过 else "")
            + "、台账声明" + ("已核" if 壳声明 else "缺登记"))
    记("C12", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------------- C13 契约计数字段自洽（口径消歧）
def c13():
    """契约 ①语法集 的计数字段必须与契约自身算术逐项相等，兼容别名必须等值。

    设此项的由来：ZHC-LANG-1.6 之前 ①语法集 只有一个 `关键字总数` 字段，值 72 实为
    保留词总数——字段名与值语义错位。下游照名直译，就把 72 当关键字数，再与「内置 39」
    并列，28 个同属保留词的内置函数名被重复计数（1.0.5 四个目录分成「关键字 72」与
    「关键字 44」两派，根因就在这一层）。1.0.5/1.0.6 只在文档层强制唯一表述、由 C11 兜底，
    契约件的歧义字段一直挂着。1.6 起在契约层新增 保留词总数 / 纯关键字 / 组内关键字 /
    组外纯关键字 / 字段口径 五个字段，把 关键字总数 降为兼容别名（只增不改）。

    没有本项，这些字段只是「加进去了」：日后分组或内置函数表一变，字段可能悄悄过期，
    而 C05 只核「编译器反射 ≡ 契约」、C11 只核「四目录文档 ≡ 契约」——两者都以契约为
    基准，契约内部字段算错时它们会一起跟着错。故把算术闭合与别名等值也落成 FAIL 级机检。

    真值一律现算，不硬编码 44 / 72 / 39：契约一变而字段不跟即 FAIL。
    """
    条款 = ("契约 ①语法集 计数字段自洽：纯关键字 = 组内关键字 ＋ 组外纯关键字、"
            "保留词总数 = 纯关键字 ＋ 组外同属保留词的内置名数、"
            "关键字总数（兼容别名）≡ 保留词总数 ≡ 关键字全表项数、"
            "字段口径 齐备且唯一正解按实测书写")
    if not os.path.isfile(契约):
        记("C13", 条款, "FAIL", "契约件缺失", 契约)
        return
    try:
        契 = json.load(io.open(契约, encoding="utf-8"))
        语 = 契["①语法集"]
        组 = 语["分组"]
        全表 = 语["关键字全表"]
        内置数 = int(契["②内置函数表"]["总数"])
        内置条 = 契["②内置函数表"]["条目"]
        类型数 = len(语["类型映射"])
        码位 = len(契["③错误结构"]["已落地码位"])
        契约版 = str(契.get("契约族版本") or "")
    except Exception as e:  # noqa: BLE001 —— 契约不可解析须如实上报
        记("C13", 条款, "FAIL", "契约件不可解析", str(e))
        return

    内置集 = set(内置条)
    组项 = set()
    for v in 组.values():
        组项 |= set(v)
    组内 = sum(len(v) for v in 组.values())
    组外 = [w for w in 全表 if w not in 组项]
    组外内置 = [w for w in 组外 if w in 内置集]
    组外纯 = [w for w in 组外 if w not in 内置集]
    纯 = 组内 + len(组外纯)
    保留 = len(全表)
    实 = {"纯关键字": 纯, "组内关键字": 组内,
          "组外纯关键字": len(组外纯), "保留词总数": 保留}

    问题 = []
    必备 = ("保留词总数", "纯关键字", "组内关键字", "组外纯关键字", "字段口径")
    缺 = [k for k in 必备 if k not in 语]
    if 缺:
        问题.append("①语法集 缺消歧字段：" + "、".join(缺) +
                    "（ZHC-LANG-1.6 起必备；字段被删即回退到歧义契约）")
    for 名, 值 in 实.items():
        if 名 in 语 and 语[名] != 值:
            问题.append(f"①语法集.{名} = {语[名]}，按契约自身现算应为 {值}")
    if "关键字总数" not in 语:
        问题.append("①语法集 缺兼容别名 关键字总数（旧字段不得删除，只增不改）")
    elif 语["关键字总数"] != 保留:
        问题.append(f"兼容别名 关键字总数 {语['关键字总数']} ≠ 保留词总数 {保留}（别名必须等值）")

    口 = 语.get("字段口径")
    if not isinstance(口, dict):
        问题.append("①语法集.字段口径 缺失或非对象")
    else:
        for k in ("唯一正解", "别名", "禁写"):
            if not str(口.get(k) or "").strip():
                问题.append(f"字段口径.{k} 为空")
        正 = str(口.get("唯一正解") or "")
        for 名, 值 in (("关键字", 纯), ("保留词", 保留), ("内置", 内置数),
                       ("类型", 类型数), ("错误码", 码位)):
            if not re.search(rf"{名}\s*{值}(?!\d)", 正):
                问题.append(f"字段口径.唯一正解 未按实测写作「{名} {值}」")
        别 = 口.get("别名")
        if isinstance(别, dict):
            for k in ("关键字总数", "关键字全表"):
                if k not in 别:
                    问题.append(f"字段口径.别名 未登记兼容别名 {k}")
        elif 别 is not None:
            问题.append("字段口径.别名 应为对象（字段名 → 说明）")

    摘要 = (f"契约 {契约版}：纯关键字 {语.get('纯关键字')}"
            f"（组内 {组内} ＋ 组外纯 {len(组外纯)}）/ 保留词总数 {语.get('保留词总数')}"
            f"（契约现算 {保留}）/ 别名 关键字总数 {语.get('关键字总数')}；"
            f"另组外 {len(组外内置)} 项为同属保留词的内置名；"
            f"内置 {内置数} / 类型 {类型数} / 错误码 {码位}；"
            f"精确度 {纯} + {len(组外内置)} = {纯 + len(组外内置)} "
            f"{'==' if 纯 + len(组外内置) == 保留 else '!='} {保留}")
    记("C13", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------- C14 发布打包「禁静默降级」闸门在位
def c14():
    """发布打包脚本必须带「禁静默降级」闸门，且闸门本身可被机检。

    设此项的由来：R24 只修好了「这一次签名走主路径」，没解决「以后错不错得掉」——
    证书主题写错、证书被移出 CurrentUser\\My、或换机出库时，按主题取指纹() 照样安静
    返回空串，脚本会照旧降级到 PowerShell 并成功出库，清单「工具」字段悄悄由
    signtool 变成 ps。降级成了默认行为，签名主路径的修复就只生效一次。

    故把闸门落成 FAIL 级机检：参数齐备且回退开关默认关闭、闸门判定引用该开关、
    位置在水印嵌入之后签名之前、取指纹失败以前置码终止并给出显式指纹指引、
    三档回退（signtool → PowerShell → 中止码）语义仍在、三份文档同源登记。

    判据一律从脚本与文档现读，不硬编码字节数、行号与行文措辞——脚本重构只要语义
    在位仍 PASS；反之把闸门删掉、把回退开关改成默认允许、或只改代码不补文档即 FAIL。
    """
    条款 = ("发布打包脚本的「禁静默降级」闸门在位且语义完整：`--证书指纹` 与 `--允许签名回退` 两参数齐备、"
            "回退开关默认关闭、闸门判定引用该开关、位置在水印嵌入之后签名之前、"
            "取指纹失败以前置码终止并给出显式指纹指引、三档回退语义保留、三份文档同源登记")
    打包 = os.path.join(ZHC, "方案", "工具", "打包_内核分发.py")
    if not os.path.isfile(打包):
        记("C14", 条款, "FAIL", "打包脚本缺失", 打包)
        return
    源 = io.open(打包, encoding="utf-8").read()
    问题 = []

    def _调用段(文, 起):
        """从 add_argument 起点做括号配平取完整调用段，避免只看一行而漏掉续行参数。"""
        深 = 0
        for i in range(起, len(文)):
            c = 文[i]
            if c == "(":
                深 += 1
            elif c == ")":
                深 -= 1
                if 深 == 0:
                    return 文[起:i + 1]
        return 文[起:起 + 400]

    # ① 两个参数必须在 argparse 里真实存在；回退开关必须是 store_true 且不得再叠 default=True，
    #    否则「默认不允许」被悄悄翻成「默认允许」，闸门等于形同虚设（首版只查 store_true 曾漏放此例）
    m_核 = re.search(r'add_argument\(\s*"--证书指纹"', 源)
    m_退 = re.search(r'add_argument\(\s*"--允许签名回退"', 源)
    段退 = _调用段(源, m_退.start()) if m_退 else ""
    if not m_核:
        问题.append("缺参数 --证书指纹（显式指纹是签名主路径唯一可复核入口）")
    if not m_退:
        问题.append("缺参数 --允许签名回退（无此开关即无「默认不允许降级」语义）")
    else:
        if "store_true" not in 段退:
            问题.append("--允许签名回退 非 store_true（默认值不为 False 即等于默认允许降级）")
        if re.search(r"default\s*=\s*True", 段退):
            问题.append("--允许签名回退 叠加 default=True（回退由「默认禁止」翻成「默认允许」）")

    # ② 闸门判定条件本身：有 signtool 且无显式指纹且未允许回退，才轮到取指纹与拦截
    门 = re.search(r"if\s+signtool\s+and\s+not\s+显式指纹\s+and\s+not\s+"
                  r"(?:getattr\(\s*args\s*,\s*[\"']允许签名回退[\"']\s*(?:,\s*False\s*)?\)"
                  r"|args\.允许签名回退)", 源)
    位闸 = 门.start() if 门 else -1
    if not 门:
        问题.append("闸门判定缺失：未见「有 signtool 且无显式指纹且未允许回退」三条件同时成立的判定")

    # ③ 位置：水印嵌入 → 闸门 → 签名，倒置或缺失都算闸门失位（先签名后判等于没判）
    位水印 = 源.find("水印嵌入(目标")
    位签名 = 源.find("签名(目标")
    if 位水印 < 0:
        问题.append("未找到水印嵌入调用，无法确认闸门位于水印之后")
    if 位签名 < 0:
        问题.append("未找到签名调用，无法确认闸门位于签名之前")
    if 门 and 位水印 >= 0 and 位签名 >= 0 and not (位水印 < 位闸 < 位签名):
        问题.append("闸门位置不在「水印嵌入之后、签名之前」"
                    f"（水印 {位水印} / 闸门 {位闸} / 签名 {位签名}）")

    # ④ 拦截必须终止且可复现：return 2 + 文案指明 --证书指纹
    if 门:
        止 = 位签名 if 位签名 > 位闸 else 位闸 + 1200
        段 = 源[位闸:止]
        if not re.search(r"return\s+2\b", 段):
            问题.append("闸门拦截后未以前置码 return 2 终止（按主题取不到指纹仍会继续出库）")
        if "--证书指纹" not in 段:
            问题.append("闸门拦截文案未指引 --证书指纹（读者无法从报错直接复现）")

    # ⑤ 三档回退语义：signtool 主路径（/sha1）→ PowerShell 第二档 → 中止码
    def _切片起止(起标记, 止标记):
        起 = 源.find(起标记)
        止 = 源.find(止标记)
        if 起 < 0 or 止 < 0 or 止 <= 起:
            return None
        return 源[起:止]

    体 = _切片起止("def 签名(", "def main(")
    if 体 is None:
        问题.append("签名() 或 main() 定义缺失，三档回退无从核验")
        体 = ""
    # 只判「/sha1 是否出现」会被两处出现互相掩盖：必须分别核「显式指纹 → /sha1」
    # 与「按主题补指纹 → /sha1」两条绑定，且 /n 只能排在 /sha1 之后作兜底
    if not re.search(r"[\"']/sha1[\"']\s*,\s*证书指纹", 体):
        问题.append("签名() 缺「显式 --证书指纹 → /sha1」绑定（给了指纹却不走指纹签名）")
    if not re.search(r"[\"']/sha1[\"']\s*,\s*补指纹", 体):
        问题.append("签名() 缺「按主题补指纹 → /sha1」绑定（取到的指纹未被用于签名）")
    位sha = 体.find('"/sha1"')
    位n = 体.find('"/n"')
    if 位sha >= 0 and 位n >= 0 and 位n < 位sha:
        问题.append("签名() 把按主题 /n 全等匹配置于 /sha1 之前（Subject 带 O=/C= 时必然失败且失败仍 rc=0）")
    if "def 签名_ps(" not in 源:
        问题.append("PowerShell 回退档缺失（签名_ps 未定义）")
    elif not re.search(r"签名_ps\(", 体):
        问题.append("签名() 内未调用签名_ps（第二档回退断裂，signtool 失败即直接中止）")
    if not re.search(r"return\s+4\b", 源):
        问题.append("签名失败中止码缺失（未见 return 4，降级失败可能被当成成功继续登记）")

    # ⑥ 退出码契约：脚本头须登记闸门拦截码与签名中止码，否则码值只能靠读代码猜
    m_码 = re.search(r"退出码[:：]([^\n]*)", 源[:1500])
    if not m_码:
        问题.append("脚本头缺退出码声明（闸门拦截码与签名中止码须有书面契约）")
    else:
        for 码 in ("2", "4"):
            if not re.search(rf"(?<!\d){码}(?!\d)", m_码.group(1)):
                问题.append(f"退出码声明未登记 {码}（闸门拦截 / 签名中止码未成契约）")

    # ⑦ 文档同源：代码改了而文档不登，下一个人只能靠读代码才知道有这道闸门。
    #   只判「全文出现关键词」不够——关键词散落在别处也算命中，故要求**同一条目/同一小节内**
    #   三要素齐备：闸门名 + 两个参数名。首版只判关键词在场，曾漏放「条目被改、别处仍留词」一例。
    要 = ("禁静默降级", "--证书指纹", "--允许签名回退")

    def _齐备(段):
        return all(k in 段 for k in 要)

    文档 = (("方案/防逆向与防盗用_1.0.md", os.path.join(ZHC, "方案", "防逆向与防盗用_1.0.md"), "节"),
            ("分发/说明.md", os.path.join(ZHC, "分发", "说明.md"), "节"),
            ("方案/实现修订台账.md", os.path.join(ZHC, "方案", "实现修订台账.md"), "条"))
    for 名, 路, 型 in 文档:
        if not os.path.isfile(路):
            问题.append(f"{名} 缺失，闸门无登记处")
            continue
        文 = io.open(路, encoding="utf-8").read()
        if 型 == "节":
            起集 = [m.start() for m in re.finditer(r"^###+ ", 文, re.M)]
        else:
            # 台账修订序列是表格体，条目以「| R<n> |」行起始
            起集 = [m.start() for m in re.finditer(r"^\|\s*R\d+\s*\|", 文, re.M)]
        if not 起集:
            问题.append(f"{名} 无{'小节' if 型 == '节' else '修订条目'}结构，闸门无处登记")
            continue
        块 = [文[a:b] for a, b in zip(起集, 起集[1:] + [len(文)])]
        if not any(_齐备(x) for x in 块):
            缺 = "、".join(k for k in 要)
            问题.append(f"{名} 无{'一节' if 型 == '节' else '一条'}同时登记「{缺}」（关键词散在别处不算登记）")

    顺序 = "符合" if (门 and 位水印 >= 0 and 位签名 >= 0 and 位水印 < 位闸 < 位签名) else "待查"
    摘要 = (f"打包脚本 {len(源.encode('utf-8'))} B：闸门条件{'在位' if 门 else '缺位'}、"
            f"位置{顺序}（水印 {位水印} < 闸门 {位闸} < 签名 {位签名}）；"
            f"回退开关{'默认关闭' if (段退 and 'store_true' in 段退 and 'default=True' not in 段退) else '待查'}；"
            f"三档回退 signtool /sha1 → PowerShell → return 4；文档 {len(文档)} 处按条/节同源登记")
    记("C14", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------- C15 分发出包「禁绕过门禁」守卫在位
def c15():
    """分发出包脚本必须让 `--no-gate` 出不进发布链路，且三层守卫本身可被机检。

    设此项的由来：A15 把三处守卫写进了 build_skillhub_zip.py —— ① `_write_latest()`
    只在 gate.rc == 0 时刷新 latest.txt；② `main()` 拦「`--no-gate` 且无 `--out`」与
    「`--no-gate` 落 skillhub_cn\\build 之下」；③ manifest 写 publishable。但守卫起初只活在
    代码里：在 C15 诞生之前，有人重写脚本顺手删掉一处，一致性门禁 50 项、架构自检
    C01~C14 全都照样 PASS，脏包混进发布链路、最新指针被不可逆覆盖这两件事依旧可能发生。
    故落成 FAIL 级机检——本项即该空档的封口。

    自指防护：若有人把 c15() 整个删掉，C09 会立刻报「实现 14 项 / §5.3 声明 15 项」
    并 FAIL、EXIT=1（已实测），也就是 C15 由 C09 反向看住，删检查项本身也会被抓。

    判据一律从出包脚本与说明.md 现读，不硬编码行号与措辞：脚本重构但语义在位仍 PASS；
    反之删守卫、或把拦截段挪到 out_dir 默认赋值之后（`out_dir is None` 永不成立，
    `--no-gate` 会静默落进 build 区）、或把 `--no-gate` 分支的 rc 由 None 改成 0
    （第二层守卫即失效）、或只改代码不补文档，一律 FAIL。
    """
    条款 = ("分发出包脚本的「禁绕过门禁」守卫三层在位且语义完整：`--no-gate` 参数存在且被门禁段引用、"
            "`_write_latest()` 在 gate.rc != 0 时不刷新指针、`main()` 拦截「`--no-gate` 无 `--out`」"
            "与「`--no-gate` 落 build 区」且拦截段早于 out_dir 默认赋值、`--no-gate` 分支 rc 置 None、"
            "manifest 写 publishable；说明.md 按节同源登记")
    出包 = os.path.join(ZHC, "分发", "build_skillhub_zip.py")
    if not os.path.isfile(出包):
        记("C15", 条款, "FAIL", "出包脚本缺失", 出包)
        return
    源 = io.open(出包, encoding="utf-8").read()
    问题 = []

    def _段(起, 止标记=None, 宽=1600):
        a = 源.find(起)
        if a < 0:
            return None, -1
        if 止标记:
            b = 源.find(止标记, a)
            if b > a:
                return 源[a:b], a
        return 源[a:a + 宽], a

    # ① 参数必须真实存在：既要有解析分支，也要在门禁段被引用；否则「跳过门禁」这条口子
    #    要么形同不存在（被当未知参数拒掉），要么无人引用而白留
    if not re.search(r'args\[i\]\s*==\s*"--no-gate"', 源):
        问题.append("缺 `--no-gate` 解析分支（参数或已消失，或被当未知参数直接拒掉）")
    if not re.search(r'"--no-gate"\s+in\s+args', 源):
        问题.append("缺「`--no-gate` in args」引用（门禁跳过与两侧守卫均无从判定）")

    # ② 第一层：_write_latest 只看 gate.rc，非 0 一律不刷新指针，且必须真的 return
    段写, _ = _段("def _write_latest(")
    if 段写 is None:
        问题.append("`_write_latest()` 定义缺失，指针守卫无从核验")
    else:
        m_rc = re.search(r'gate_info\.get\(\s*["\']rc["\']\s*\)\s*!=\s*0', 段写)
        if not m_rc:
            问题.append("`_write_latest()` 未按 gate.rc != 0 拦截（未过门禁的产物可占用最新指针）")
        elif not re.search(r"return\s+None", 段写[m_rc.end():m_rc.end() + 600]):
            问题.append("`_write_latest()` 拦截分支未见 return None（打了提示仍会继续写指针）")
        if "latest.txt" not in 段写:
            问题.append("`_write_latest()` 未见 latest.txt 写入点，指针语义无从确认")

    # ③ 第二层：main 内两道拦截（无 --out / 落 build 区）齐备
    位卫 = 源.find('if "--no-gate" in args:')
    if 位卫 < 0:
        问题.append("`main()` 缺「--no-gate 专用拦截段」")
        段卫 = ""
    else:
        段卫, _ = _段('if "--no-gate" in args:', 宽=1500)
        段卫 = 段卫 or ""
        if not re.search(r"out_dir\s+is\s+None", 段卫):
            问题.append("拦截段缺「--no-gate 且 out_dir 为 None」判定（无 --out 时可落默认出包区）")
        if "commonpath" not in 段卫 or "build_root" not in 段卫:
            问题.append("拦截段缺 build_root + commonpath 判定（--no-gate 可指向 skillhub_cn/build）")
        if not re.search(r"raise\s+SystemExit", 段卫):
            问题.append("拦截段未以 SystemExit 终止（提示后继续出包，脏包仍会落盘）")

        # 位置判据：拦截段必须早于 out_dir 的默认赋值（stamp 分支）。倒置后 out_dir 已被赋默认值，
        # 「out_dir is None」永不成立，两层守卫集体失效而代码看起来完好——这是本项最易复发的失效点。
        # 锚点全文查（不加起点），否则倒置后从拦截段往后找不到 stamp，会误报成「默认分支缺失」而掩盖真因
        位默认 = 源.find("stamp = datetime")
        if 位默认 < 0:
            问题.append("未找到 out_dir 默认赋值分支（stamp 生成），守卫位置无从比对")
        elif not (位卫 < 位默认):
            问题.append(f"拦截段不在 out_dir 默认赋值之前（拦截 {位卫} / 默认 {位默认}）："
                        "out_dir is None 将永不成立，--no-gate 可静默落进 build 区")

    # ④ 联动前提：--no-gate 分支的 rc 必须置 None，否则第一层「rc != 0」形同放行
    if not re.search(r'\{\s*["\']rc["\']\s*:\s*None', 源):
        问题.append("未见 `--no-gate` 分支把 gate.rc 置 None（置 0 即骗过第一层指针守卫）")
    # ⑤ 门禁硬拦截仍在：非 --no-gate 时先跑门禁、FAIL 拒绝打包
    段门, _ = _段('if "--no-gate" not in args:', 宽=900)
    if 段门 is None:
        问题.append("缺「非 --no-gate 先过门禁」分支（门禁可被整体绕过）")
    elif "_run_gate(" not in 段门 or "raise SystemExit" not in 段门:
        问题.append("门禁分支缺 _run_gate 或 FAIL 拒绝（门禁跑了却不拦）")

    # ⑥ 第三层：manifest.publishable 供下游机判，不得只靠 gate.rc 是 null 还是 0 去猜
    m_pub = re.search(r'["\']publishable["\']\s*:\s*bool\(\s*gate_info\.get\(\s*["\']rc["\']\s*\)'
                      r'\s*==\s*0\s*\)', 源)
    if not m_pub:
        问题.append("manifest 缺 `publishable = bool(gate.rc == 0)`（下游只能靠 null/0 猜产物资格）")

    # ⑦ 文档同源：只判关键词散落不算登记，要求同一小节内三要素齐备
    要 = ("--no-gate", "_write_latest", "publishable")
    说明 = os.path.join(ZHC, "分发", "说明.md")
    if not os.path.isfile(说明):
        问题.append("分发/说明.md 缺失，守卫无登记处")
    else:
        文 = io.open(说明, encoding="utf-8").read()
        起集 = [m.start() for m in re.finditer(r"^###+ ", 文, re.M)]
        if not 起集:
            问题.append("说明.md 无小节结构，守卫无处登记")
        else:
            块 = [文[a:b] for a, b in zip(起集, 起集[1:] + [len(文)])]
            if not any(all(k in x for k in 要) for x in 块):
                缺 = "、".join(f"`{k}`" for k in 要)
                问题.append(f"说明.md 无一节同时登记「{缺}」（关键词散在别处不算登记）")

    三层 = (段写 and re.search(r'gate_info\.get\(\s*["\']rc["\']\s*\)\s*!=\s*0', 段写)) and \
          段卫 and "commonpath" in 段卫 and m_pub
    摘要 = (f"出包脚本 {len(源.encode('utf-8'))} B：指针守卫{'在位' if 三层 else '待查'}、"
            f"main 拦截段{'齐备' if (段卫 and 'commonpath' in 段卫) else '待查'}、"
            f"publishable {'在位' if m_pub else '缺位'}；"
            f"拦截 {位卫} < 默认赋值 {源.find('stamp = datetime')}；"
            f"说明.md 按节同源登记")
    记("C15", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------- C16 门禁脚本自身在位且语义完整
def c16():
    """门禁脚本被静默削权时，下游门禁照常「通过」——本项即该空档的封口。

    设此项的由来：C01~C15 看的是治理域、契约、冻结档案、发布产物与两个出包脚本，
    唯独没看「门禁自己」。`githooks/` 下九件是 pre-commit / commit-msg / pre-push / post-checkout / post-merge 的执行体：
    删掉 git 版本闸门、删掉工作区完整性、删掉 50MB 体积闸门、把 core.hooksPath 改回
    默认的 .git/hooks —— 这四种改动都不会让 C01~C15 变红，提交与推送照样放行。
    2026-12-09 那轮「受控文件在工作区无声消失三次、门禁静默失效」正是走的这个空档。

    自指防护：若有人把 c16() 整个删掉，C09 会立刻报「实现 N 项 / §5.3 声明 N+1 项」
    并 FAIL、EXIT=1，也就是本项由 C09 反向看住。
    互证：pre-push 的防线 2-1 调用本脚本，本项又核对防线 2-1 在位，两者互为见证。

    判据一律从 .git/config、githooks/* 与说明.md 现读，不硬编码行号与措辞：
    脚本重构但语义在位仍 PASS；反之删防线、把 hooksPath 指回默认、或让防线顺序倒置
    （体积闸门挪到自检之后即失去 fail-fast 意义），一律 FAIL。
    """
    条款 = ("门禁脚本自身在位且语义完整：`core.hooksPath` 指向 `.git/zhc-hooks`（旧安装态 `githooks` 亦认）、`githooks/` 下九件齐备、`post-checkout` / `post-merge` 两件在场快照钩子真调 `方案/工具/工作区在场快照.py record` 且 fail-open（见 C29）、"
            "`pre-commit` 四段（git 版本闸门 / 工作区完整性 / 敏感文件门禁含路径黑名单·密钥特征·结构兜底 / 误入库巡检）"
            "逐段在位、`pre-push` 七道防线（2-0 版本闸门 / 2-0b 完整性 / 2-1 架构自检 / 2-2 50MB 体积 / "
            "2-3 敏感扫描 / 2-4 留档分支 tip 版本标签 / 2-6 备份镜像 main 指针）逐道在位且顺序未倒置、`commit-msg` 调 `--check-msg` 且 fail-closed 分支齐备、"
            "放行标记串齐备、`check-worktree-integrity.sh` 的缺失判据（` D` 形态·status 读取·读取失败阻断·恢复提示·豁免开关）与 C27 同口径；说明.md 按节同源登记")
    钩 = os.path.join(ZHC, "githooks")
    必件 = ("pre-commit", "pre-push", "commit-msg", "check-git-version.sh",
            "check-worktree-integrity.sh", "install.ps1", "sync-origin-ref.ps1",
            "post-checkout", "post-merge")  # 后两件 39.44.35 新增，见 C29
    缺件 = [n for n in 必件 if not os.path.isfile(os.path.join(钩, n))]
    if 缺件:
        记("C16", 条款, "FAIL", "门禁脚本缺失：" + "、".join(缺件), 钩)
        return
    问题 = []

    # ① 钩子必须真的被调用：core.hooksPath 一旦指回默认，githooks/ 下的正本全成摆设。
    #    分两种在役形态，任何一种成立都不算失效：
    #      a) 已安装态：.git/config 的 hooksPath 指向 .git/zhc-hooks（39.44.36 起为镜像目录，
    #         旧安装态仍可能是 githooks —— 两者都算在役，语义差别与同源校验归 C30）；
    #      b) 干净检出态（CI / 新克隆）：.git/config 无 hooksPath —— 此时退而核「安装脚本
    #         是否仍把 core.hooksPath 写成 .git/zhc-hooks」，且门禁不依赖本地钩子，由 CI 服务端
    #         整跑一遍兜底（C17 保证该清单与本地实现同源，服务端触发绕不过去）。
    #    若配置里 hooksPath 存在却指向别处，那是主动改道，仍然是 FAIL。
    配置 = os.path.join(ZHC, ".git", "config")
    安装文 = io.open(os.path.join(钩, "install.ps1"), encoding="utf-8", errors="replace").read()
    if not re.search(r"config\s+core\.hooksPath\s+['\"]?\.git/zhc-hooks['\"]?", 安装文):
        问题.append("install.ps1 未把 core.hooksPath 写为 .git/zhc-hooks（新克隆按此安装后钩子仍不被调用"
                    "或仍只指向工作区正本，见 C30）")
    hooks_ok = None  # None = 干净检出态，未安装钩子
    if os.path.isfile(配置):
        配置文 = io.open(配置, encoding="utf-8", errors="replace").read()
        m_钩 = re.search(r"^\s*hooksPath\s*=\s*(\S+)\s*$", 配置文, re.M)
        if m_钩 is not None:
            hooks_ok = (m_钩.group(1) in (".git/zhc-hooks", "githooks"))
            if not hooks_ok:
                问题.append("core.hooksPath 指向 %s（钩子不被调用，全部门禁形同虚设）" % m_钩.group(1))

    提交前 = io.open(os.path.join(钩, "pre-commit"), encoding="utf-8", errors="replace").read()
    推送前 = io.open(os.path.join(钩, "pre-push"), encoding="utf-8", errors="replace").read()
    版本闸 = io.open(os.path.join(钩, "check-git-version.sh"), encoding="utf-8", errors="replace").read()
    完整性 = io.open(os.path.join(钩, "check-worktree-integrity.sh"), encoding="utf-8", errors="replace").read()
    # 缺件已由上面的 缺件 分支记过 FAIL，这里读空串即可，避免二次抛异常盖掉真正原因
    提交消息钩 = (io.open(os.path.join(钩, "commit-msg"), encoding="utf-8", errors="replace").read()
                  if os.path.isfile(os.path.join(钩, "commit-msg")) else "")

    # ② 两个被 source 的外部防线件自身得有内容：空文件等于静默放行
    if not re.search(r"\[git-version\]", 版本闸):
        问题.append("check-git-version.sh 未提供 [git-version] 拦截信息（版本闸门可能已空壳）")
    if len(完整性.strip()) < 500:
        问题.append("check-worktree-integrity.sh 内容过短，受控文件清单疑似被清空")

    # ②' 工作区完整性件自身的判据不得被改成放行（2026-12-12，随 C27 同批加固）
    #     C27 与这件共用同一个「缺失」定义：porcelain 的 ` D`（第 1 列空格、第 2 列 D），
    #     即「索引未改、工作区文件没了」。若钩子哪天被改成认 `D `（有意删除）或把 exit 1
    #     摘掉，两处就各说一套：自检判得出缺件，提交当场却放行，门的语义就此分叉。
    #     本段只核语义在位，不硬编码行号与措辞，脚本重排重构仍 PASS。
    完整性检查 = (
        ("缺失形态按 ' D ' 匹配", r"case\s+\"?\$_zhc_line\"?\s+in\s+[\s\S]{0,120}?' D '"),
        ("git status --porcelain 读取", r"status\s+--porcelain"),
        ("读取失败按阻断处理", r'\$zhc_wt_rc"?\s*-ne\s+0'),
        ("恢复提示 git checkout -- .", r"git\s+checkout\s+--\s+\."),
        ("豁免开关 ZHC_SKIP_WTCHECK", r"ZHC_SKIP_WTCHECK"),
    )
    for 名, pat in 完整性检查:
        if not re.search(pat, 完整性):
            问题.append("check-worktree-integrity.sh 缺「" + 名 + "」，"
                        "与 C27 的缺失判据已不同口径")
    if len(re.findall(r"exit\s+1", 完整性)) < 2:
        问题.append("check-worktree-integrity.sh 的 exit 1 少于 2 处：读取失败阻断与缺件阻断缺一，"
                    "疑似有分支只打印不阻断")

    # ③ pre-commit 三段：缺任一段即等于该段门禁消失
    段检查 = (
        ("git 版本闸门", r'\.\s*"\$(?:hook_dir|root/githooks)/check-git-version\.sh"'),
        ("工作区完整性", r'\.\s*"\$(?:hook_dir|root/githooks)/check-worktree-integrity\.sh"'),
        ("敏感路径黑名单", r"diff\s+--cached\s+--name-only"),
        ("密钥特征扫描", r"BEGIN\s\[A-Z \]\*PRIVATE KEY"),
        ("结构兜底", r"deny_shape="),
        ("架构自检复验", r'python\s+-X\s+utf8\s+"\$root/方案/工具/架构自检\.py"'),
        ("放行标记", r"\[pre-commit\]\s*敏感文件门禁通过。"),
        ("提交放行标记", r"\[pre-commit\]\s*架构自检通过，放行提交。"),
        # 2026-12-29 新增（R45）：误入库巡检前移到提交环节。此前 226 件被 .gitignore
        # 明确排除却仍在索引里的件（示例产物 / 会话记录 / 台账备份 / 自检日志）两次都靠
        # 人工翻查才发现——ignore 规则对已跟踪件不生效，git status 也不提示。
        ("误入库巡检", r"检查误入库\.py"),
    )
    for 名, pat in 段检查:
        if not re.search(pat, 提交前):
            问题.append("pre-commit 缺「" + 名 + "」")
    # 三处独立拦截都要 exit 1，否则命中后只是打印而不阻断
    if len(re.findall(r"exit\s+1", 提交前)) < 4:
        问题.append("pre-commit 的 exit 1 少于 4 处，疑似有拦截分支只打印不阻断")

    # ③' commit-msg（39.44.26 新增第七件）：提交当场拦提交信息字节，C22 的前移件。
    #     本项不重复判字节口径（那是 C22 的事），只核「真会拦而且判据没有分叉」：
    #     a) 必须调 架构自检.py 的 --check-msg —— C22 与钩子共用 校验消息字节()，
    #        若钩子里另写一份判据，两处迟早分叉，且分叉只在坏提交已生成后才暴露；
    #     b) fail-closed 分支须齐备（python 缺失 / 判据不通过各一个 exit 1），
    #        只打印不 exit 等于给坏消息开后门。
    if not re.search(r"方案/工具/架构自检\.py", 提交消息钩):
        问题.append("commit-msg 未调用 方案/工具/架构自检.py（C22 判据的单一真源），判据可能已被另写一份")
    if not re.search(r"--check-msg", 提交消息钩):
        问题.append("commit-msg 未传 --check-msg：调用的是全量自检或空转，提交当场拦不住消息字节问题")
    if len(re.findall(r"exit\s+1", 提交消息钩)) < 2:
        问题.append("commit-msg 的 exit 1 少于 2 处：fail-closed 分支（python 缺失 / 判据不通过）缺一，"
                    "疑似有分支只打印不阻断")

    # ④ pre-push 七道防线 + 放行标记
    道检查 = (
        ("防线 2-0 版本闸门", r'\.\s*"\$(?:hook_dir|root/githooks)/check-git-version\.sh"'),
        ("防线 2-0b 工作区完整性", r'\.\s*"\$(?:hook_dir|root/githooks)/check-worktree-integrity\.sh"'),
        ("防线 2-1 架构自检", r'python\s+-X\s+utf8\s+"\$root/方案/工具/架构自检\.py"'),
        ("防线 2-2 体积闸门", r"MAX_BYTES\s*=\s*52428800"),
        ("防线 2-3 敏感路径", r"sens_path="),
        ("防线 2-3 密钥特征", r"sens_key="),
        ("防线 2-3 结构特征", r"sens_shape="),
        ("防线 2-4 留档分支识别", r'refs/heads/pre-squash/\*\)\s*ver='),
        ("防线 2-4 版本标签剥取", r"\$\{remote_ref#refs/heads/pre-squash/\}"),
        ("防线 2-4 tip 标签比对与拒绝", r'\*"\$ver"\*\)\s*;;[\s\S]{0,900}?status=1'),
        ("防线 2-0c 删除预演清单", r'export\s+ZHC_PREPUSH_DROP='),
        ("防线 2-6 备份镜像指针识别", r'backup\|\*zhc-mirror\.git\*\)'),
        ("防线 2-6 快进可达判定", r'merge-base\s+--is-ancestor\s+"\$origin_sha"\s+"\$local_sha"'),
        ("防线 2-6 偏离拒绝与取证失败拒绝", r'备份镜像 main 闸门无法取证[\s\S]{0,600}?status=1[\s\S]{0,1500}?备份镜像 main 指针偏离[\s\S]{0,600}?status=1'),
        # 2-6 判据本身依赖本地可写的 refs/remotes/origin/main：收口四步 update-ref、幽灵引用
        # 清理、fetch 中断残留都会改它。若该引用被写成假真值，2-6 会在错误前提上放行偏离强推
        # （C36 对 loose 覆盖差异只记明细不判 FAIL，2026-12-15 实证 EXIT=0）。故 2-6 必须先以
        # ls-remote 取 origin 真值自证，且不一致时独立拒绝——两项缺一即等于旁路重新打开。
        ("防线 2-6 远端真值核验", r'git\s+ls-remote\s+origin\s+refs/heads/main'),
        ("防线 2-6 假真值拒绝", r'备份镜像 main 闸门取证不一致[\s\S]{0,600}?status=1'),
        ("推送清单单次读取", r"PUSH_LIST=\$\(cat\)"),
        ("自检通过标记", r"\[pre-push\]\s*架构自检通过。"),
        ("推送放行标记", r"\[pre-push\]\s*门禁全部通过，放行推送。"),
    )
    for 名, pat in 道检查:
        if not re.search(pat, 推送前):
            问题.append("pre-push 缺「" + 名 + "」")

    # ⑤ 防线顺序不得倒置：体积闸门与敏感扫描必须排在自检之后，
    #    否则自检已失败还要先跑昂贵的 rev-list 遍历，且 fail-fast 语义丢失
    位序 = {
        "版本闸门": 推送前.find("check-git-version.sh"),
        "完整性": 推送前.find("check-worktree-integrity.sh"),
        "自检": 推送前.find("方案/工具/架构自检.py"),
        # 锚在本段首行注释，不能锚 `refs/heads/pre-squash/`：2-0c 的删除预演清单里也出现同一
        # ref 前缀（位置在自检之前），按它算位置会把顺序误判成倒置
        "留档标签": 推送前.find("防线 2-4"),
        # 2-6 锚在段首注释：段内 case 分支里也出现 `refs/heads/main`，按它算位置会误判
        "备份镜像": 推送前.find("防线 2-6"),
        "体积闸门": 推送前.find("git rev-list --objects"),
        "敏感扫描": 推送前.find("sens_path="),
    }
    序 = [位序[k] for k in ("版本闸门", "完整性", "自检", "留档标签", "备份镜像", "体积闸门", "敏感扫描")]
    if any(v < 0 for v in 序):
        问题.append("pre-push 防线位置解析失败，无法核对顺序")
    elif 序 != sorted(序):
        问题.append("pre-push 防线顺序倒置：" + " → ".join(位序.keys()) + " 应严格递增")

    # ⑦ 推送清单只读一次（2026-12-12 加固）
    #    stdin 是流：两三道防线各自 `while read` 时，先读的把流吃干，后跑的防线读到空串 →
    #    分支一个都进不了循环 → 静默放行，而且日志还是全绿。这种失效无任何外部症状，
    #    只能在结构上判：清单单次落盘 + 各防线 here-doc 迭代；且不得用管道迭代
    #    （`| while read` 的循环体在子 shell，内里 status=1 传不回父 shell，等于只打印不阻断）。
    here = len(re.findall(r"done\s*<<EOF", 推送前))
    if here < 3:
        问题.append(f"pre-push 只有 {here} 处 `done <<EOF`（应 ≥3：2-0c 删除预演 / 2-4 留档标签 / "
                    "2-2 体积与敏感）：各防线各读一次 stdin 会让后跑的防线读到空、静默放行")
    if re.search(r"\|\s*while\s+read", 推送前):
        问题.append("pre-push 以管道迭代推送清单：循环体落在子 shell，status=1 传不回父 shell，"
                    "门禁退化为只打印不阻断")

    # ⑥ 说明.md 按节同源登记（关键词散在别处不算登记）
    说明 = os.path.join(ZHC, "分发", "说明.md")
    if not os.path.isfile(说明):
        问题.append("分发/说明.md 缺失，门禁自身项无登记处")
    else:
        文 = io.open(说明, encoding="utf-8").read()
        起集 = [m.start() for m in re.finditer(r"^###+ ", 文, re.M)]
        要 = ("core.hooksPath", "C16", "防线 2-2")
        if not 起集:
            问题.append("说明.md 无小节结构，C16 无处登记")
        else:
            块 = [文[a:b] for a, b in zip(起集, 起集[1:] + [len(文)])]
            if not any(all(k in x for k in 要) for x in 块):
                缺 = "、".join(f"`{k}`" for k in 要)
                问题.append(f"说明.md 无一节同时登记「{缺}」（关键词散在别处不算登记）")

    摘要 = (f"hooksPath {'生效' if hooks_ok else ('未安装（干净检出态，核 install.ps1 语义）' if hooks_ok is None else '指向异常')}；{len(必件)} 件齐备；"
            f"pre-commit {len(提交前.encode('utf-8'))} B / pre-push {len(推送前.encode('utf-8'))} B；"
            f"防线顺序 {'单调递增' if (not any(v < 0 for v in 序) and 序 == sorted(序)) else '异常'}；"
            f"说明.md 按节同源登记")
    记("C16", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------- C17 CI 门禁清单与本地实现同源
def c17():
    """CI 侧跑的是手写清单，本地新增的检查项不会自动进入服务端门禁——本项即该空档的封口。

    设此项的由来：C01~C16 核的都是「本地怎么判」，没有一项核「服务端跑的是不是同一批」。
    `.github/ci/arch_check_ci.py` 的 RUN 是一张手写清单，于是有两条静默漏检路径：
    ① 新增 def cNN() 而不改 RUN —— 本地三项验收全绿、PR 门禁照样绿，新增项在合并前
       一次都没在服务端跑过；
    ② 删掉某个 cNN() 而清单仍留着 —— 本地自检只调用现存函数，看不出多余登记，直到推上去
       getattr 抛异常才炸，而那时已经晚了（PR 已开、分支已推）。
    2026-12-10 C16 落地时正是第 ① 种局面：实现已增至 17 项、RUN 仍是 11 项，C16 在 CI 侧
    全程漏跑，而本地看不出任何异常。

    自指防护：删 def c17() 而不动 §5.3，C09 立刻报「实现 N 项 / §5.3 声明 N+1 项」并 FAIL；
    只删 §5.3 那行而不删实现，C09 报「§5.3 多登未实现」。两侧互为见证。
    另一处需说明的边界：本项判「实现 ＝ 调用」，但若被漏调的恰是 `c17()` 自己，本项不执行也就无人核——
    这一层由 main() 末尾的调用链自证（C00）兜底：把「文件内 def cNN() 集合」与「已收集结果集合」对齐，
    差一个即 FAIL、EXIT=1。二者分工：C17 管「清单与实现同源」，C00 管「实现与调用同源」。

    判据一律从三份实物现读（本脚本、`.github/ci/arch_check_ci.py`、workflow），
    不硬编码项数与行号：重构但三层仍同源即 PASS；只加实现不加清单、只加清单不加实现、
    同一项既跑又跳、跳过理由留空或写「待补」、workflow 去掉 `-X utf8`、job 名项数与实数
    脱钩、CI 脚本把 FAIL 分支的 return 1 改成 return 0 —— 一律 FAIL。
    """
    条款 = ("CI 门禁清单与本地实现同源：`def cNN()` 实现集合 = `main()` 调用集合 = "
            "`.github/ci/arch_check_ci.py` 的 RUN ∪ SKIP 编号集合、同一项不得既 RUN 又 SKIP、"
            "SKIP 每项须有非空理由且不得是待办字样、workflow 以 `python -X utf8` 调用 CI 脚本且 "
            "push 与 pull_request 均限定 main、job 名为不含项数的固定名（项数写进 job 名会与"
            "main 分支保护的必需检查上下文绑死）、CI 脚本 FAIL 分支与"
            "执行异常分支均返回非零；说明.md 按节同源登记")
    自检 = os.path.abspath(__file__)
    ci = os.path.join(ZHC, ".github", "ci", "arch_check_ci.py")
    yml = os.path.join(ZHC, ".github", "workflows", "arch-selfcheck.yml")
    缺件 = [p for p in (ci, yml) if not os.path.isfile(p)]
    if 缺件:
        记("C17", 条款, "FAIL",
          "CI 门禁件缺失：" + "、".join(os.path.relpath(p, ZHC) for p in 缺件), "；".join(缺件))
        return

    源 = io.open(自检, encoding="utf-8").read()
    ci源 = io.open(ci, encoding="utf-8").read()
    yml源 = io.open(yml, encoding="utf-8").read()

    # ① 本地三层：实现集合 / main() 调用集合
    实现 = {x.upper() for x in re.findall(r"^def (c\d{2})\(", 源, re.M)}
    锚 = "def " + "main():"          # 拼接避开本函数自身的同形字面量，否则会切在自己这行
    位 = 源.find("\n" + 锚)
    主段 = 源[位 + 1 + len(锚):] if 位 >= 0 else ""
    尾 = 主段.find("\nif " + "__name__ ==")
    if 尾 >= 0:
        主段 = 主段[:尾]
    调用 = {x.upper() for x in re.findall(r"\b(c\d{2})\(\)", 主段)}

    # ② CI 两侧：RUN 清单 / SKIP 清单（编号须为大写形式，理由也要读出来核）
    m运行 = re.search(r"RUN\s*=\s*\[(.*?)\]", ci源, re.S)
    m跳过 = re.search(r"SKIP\s*=\s*\[(.*?)\n\]", ci源, re.S)
    运行 = [x.upper() for x in re.findall(r'"(c\d{2})"', m运行.group(1))] if m运行 else []
    跳过 = []
    if m跳过:
        跳过 = [(a.upper(), b, c) for a, b, c in re.findall(
            r'\(\s*"(C\d{2})"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*\)', m跳过.group(1))]
    运行集 = set(运行)
    跳过集 = {a for a, _, _ in 跳过}

    问题 = []
    if not m运行:
        问题.append("无法解析 CI 的 RUN 清单（格式改动后须同步本项判据）")
    if not m跳过:
        问题.append("无法解析 CI 的 SKIP 清单（格式改动后须同步本项判据）")
    if len(运行) != len(运行集):
        问题.append("RUN 清单内有重复编号：" + ",".join(sorted(
            {x for x in 运行 if 运行.count(x) > 1})))

    # ③ 本地内部同源：实现必须全部被 main() 调用，调用不得指向不存在的实现
    if 实现 - 调用:
        问题.append("main() 未调用：" + ",".join(sorted(实现 - 调用)) + "（实现存在但从不执行）")
    if 调用 - 实现:
        问题.append("main() 调用了未实现的：" + ",".join(sorted(调用 - 实现)))

    # ④ 本地与 CI 同源：实现 ⊆ RUN ∪ SKIP，RUN ∪ SKIP ⊆ 实现（两边对称差必须为空）
    漏跑 = 实现 - (运行集 | 跳过集)
    多登 = (运行集 | 跳过集) - 实现
    if 漏跑:
        问题.append("CI 漏跑：" + ",".join(sorted(漏跑)) + "（本地有实现，服务端既不跑也不登记跳过）")
    if 多登:
        问题.append("CI 登记了未实现的项：" + ",".join(sorted(多登)) + "（推上去必炸）")
    双登 = 运行集 & 跳过集
    if 双登:
        问题.append("同一项既 RUN 又 SKIP：" + ",".join(sorted(双登)))

    # ⑤ 跳过理由不得空、不得挂待办：空理由等于无条件漏跑，待办等于永久豁免
    for 号, _, 由 in 跳过:
        由 = 由.strip()
        if not 由:
            问题.append(f"SKIP 的 {号} 无跳过理由（空理由等于无条件漏跑）")
        elif re.search(r"TODO|TBD|FIXME|XXX|待补|待定|待办|暂缓", 由):
            问题.append(f"SKIP 的 {号} 理由是待办字样「{由}」（暂缓不是口径，不得长期挂账）")

    # ⑥ workflow：必须真的以 UTF-8 模式调 CI 脚本，否则 windows-latest 的 cp1252 直接崩
    if not re.search(r"python\s+-X\s+utf8\s+\.github/ci/arch_check_ci\.py", yml源):
        问题.append("workflow 未以 `python -X utf8` 调用 arch_check_ci.py"
                    "（windows-latest 默认 cp1252，中文判据会直接崩）")

    # ⑦ 触发段须覆盖 push 与 pull_request，且两者都限定 main（否则任何分支都能绕）
    触发 = ""
    if "\non:" in yml源:
        触发 = yml源.split("\non:", 1)[1]
        for 割 in ("\npermissions:", "\njobs:"):
            if 割 in 触发:
                触发 = 触发.split(割, 1)[0]
    for 事件 in ("push:", "pull_request:"):
        if 事件 not in 触发:
            问题.append("workflow 触发段缺 " + 事件.rstrip(":"))
    限支 = (len(re.findall(r"branches\s*:\s*\[\s*[\"']?main[\"']?\s*\]", 触发))
               + len(re.findall(r"^\s*-\s*[\"']?main[\"']?\s*$", 触发, re.M)))
    if 限支 < 2:
        问题.append(f"workflow 只有 {限支} 个触发事件限定 main 分支（push 与 pull_request 都须限定）")

    # ⑧ job 名须是不含项数的固定名：项数一旦写进 job 名，就与 main 分支保护规则的
    #    必需检查上下文绑死——增减一项而不改名则名实不符，改名则旧上下文永不上报、PR 永久 BLOCKED。
    if "可验证子集" not in yml源:
        问题.append("workflow job 名缺「可验证子集」标识，CI 实跑范围无从识别")
    elif re.search(r"可验证子集\s*\d+\s*项", yml源):
        问题.append("job 名含项数（可验证子集 N 项）：项数是易变量，写进 job 名会让 main 分支保护的"
                    "必需检查上下文失配，须改为固定名")

    # ⑨ CI 脚本的失败路径必须返回非零：异常分支吞掉即等于该分支永远通过
    if len(re.findall(r"return\s+1\b", ci源)) < 2:
        问题.append("CI 脚本 return 1 少于 2 处（FAIL 分支与执行异常分支须各自返回非零）")
    if not re.search(r"return\s+0\b", ci源):
        问题.append("CI 脚本无 return 0，成功路径口径不明")
    if not re.search(r"sys\.exit\(main\(\)\)", ci源):
        问题.append("CI 脚本未以 sys.exit(main()) 交出退出码（非零退出会被吞掉）")

    # ⑩ 说明.md 按节同源登记（关键词散在别处不算登记）
    说明 = os.path.join(ZHC, "分发", "说明.md")
    if not os.path.isfile(说明):
        问题.append("分发/说明.md 缺失，CI 门禁项无登记处")
    else:
        文 = io.open(说明, encoding="utf-8").read()
        起集 = [m.start() for m in re.finditer(r"^###+ ", 文, re.M)]
        要 = ("arch_check_ci.py", "C17", "可验证子集")
        if not 起集:
            问题.append("说明.md 无小节结构，C17 无处登记")
        else:
            块 = [文[a:b] for a, b in zip(起集, 起集[1:] + [len(文)])]
            if not any(all(k in x for k in 要) for x in 块):
                缺 = "、".join(f"`{k}`" for k in 要)
                问题.append(f"说明.md 无一节同时登记「{缺}」（关键词散在别处不算登记）")

    JOB名 = ("固定（不含项数）"
             if ("可验证子集" in yml源 and not re.search(r"可验证子集\s*\d+\s*项", yml源))
             else "异常")
    摘要 = (f"实现 {len(实现)} 项 / main 调用 {len(调用)} 项；"
            f"CI RUN {len(运行)} 项 + SKIP {len(跳过)} 项 = {len(运行集 | 跳过集)} 项，与实现对称差 "
            f"{len(漏跑) + len(多登)} 项；job 名 "
            f"{JOB名}；"
            f"workflow 触发 {'push+pull_request 限 main' if 限支 >= 2 else '触发段异常'}；"
            f"说明.md 按节同源登记")
    记("C17", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


# ------------------------------------------- C18 squash 前留档分支与说明.md 同源
def c18():
    """squash 合并把特性分支的全部提交压成一个新提交，原分支再删掉，历史就只剩 merge base 一个点。
    39.44.14 起定下「合并前把特性分支推入备份裸库 `zhc-mirror.git` 的 `pre-squash/<版本>`」这条惯例，
    但惯例只是人手动作——漏塞一个版本，事后没有任何机械证据能发现：本地看不出、CI 也看不出，
    要到某天需要回溯「那一版到底改了哪几行」时才发现留档是空的。

    本项即该空档的封口，判据全部从两处实物现读（裸库 refs、`分发/说明.md` 小节），不硬编码版本清单：
    ① 分支名须合 `pre-squash/39.44.<序号>[字母][-序号]` 口径，命名一乱则按版本检索即失效；
    ② 每个分支的版本基准须在说明.md 有**小节标题**登记（正文里提一句不算，散落关键词同样不算）；
    ③ 反向堵漏：说明.md 里带 PR 引用（`PR #N` 或 `(#N)`）的版本小节，必须在裸库有对应留档分支——
       这一条才是真正拦住「合并了但忘了塞留档」的方向，②只管「塞了有没有写说明」；
    ④ 各分支须指向可达提交且互不重复，重复指向说明同一版本被塞了两遍，留档台账名不副实；
    ⑤ 提交信息含版本标签者单列 WARN 而非 FAIL：tip 常是合并当天追加的修正提交（消息写的是修了什么），
       版本标签留在更早的提交里，把这条判成 FAIL 等于逼人事后改写留档库、污染证据。
      ⑥ ⑤ 的 WARN 允许被「既存裁定」豁免：裁定落在库内台账 `方案/基线数据/留档标签既存裁定.json`，
       条目须绑定裁定当时的 tip 全 sha——tip 一变裁定立即失效、退回 WARN 待重裁；台账不存在则照旧判 WARN，
       不可解析 fail-closed 判 FAIL，条目的分支在裸库已消失判 WARN 要求清账。豁免只对现有物件成立，
       不提供任何「忽略某分支」的通用开关——否则 ③ 的反向堵漏会被人用一个开关长期关掉。

    边界说明：裸库是库外留存件，克隆本仓库不附带。裸库不在本机时本项降为 WARN 并说明，
    不判 FAIL——门禁不能因为「这台机器没装留档库」就把推送拦死；但在本机（pre-push 钩子侧）它必须为真。
    """
    条款 = ("squash 前留档分支台账与说明.md 同源：备份裸库 `pre-squash/` 下分支名须合 "
            "`39.44.<序号>[字母][-序号]` 口径、各自指向可达提交且互不重复、每个分支的版本基准须在 "
            "`分发/说明.md` 有对应小节标题登记、说明.md 中带 PR 引用的版本小节必须在裸库有留档分支"
            "（反向堵漏）；分支提交信息含版本标签者单列 WARN（tip 常为合并当天追加的修正提交，"
            "不得因此改写留档库），既存无标签件可按台账 `方案/基线数据/留档标签既存裁定.json` 豁免，"
            "条目须绑定裁定当时 tip 全 sha（tip 一变即失效、不可解析 fail-closed、孤儿条目判 WARN 要求清账）")
    说明 = os.path.join(ZHC, "分发", "说明.md")
    镜像 = (os.environ.get("ZHC_MIRROR")
          or os.path.join(os.path.dirname(ZHC), os.path.basename(ZHC) + "-mirror.git"))
    if not os.path.isdir(镜像):
        记("C18", 条款, "WARN",
          "备份裸库不在本机：" + 镜像 + "（留档台账无从核验，但非库内缺陷）",
          "裸库属库外留档件，克隆本仓库不附带；缺失只降 WARN，不阻断推送")
        return

    def 取(*参数):
        try:
            完成 = subprocess.run([GIT, "--git-dir", 镜像] + list(参数),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
            return 完成.returncode, 完成.stdout
        except OSError as 异:
            # 已由 _解析git() 兜住常见情形；此处是最后一道：git 彻底不可用时不得把自检打断，
            # 交由下面的「码 != 0」分支如实报告，而不是抛 FileNotFoundError 到顶层。
            return 127, "%s: %s" % (type(异).__name__, 异)

    def 基准(名):
        命 = re.match(r"(39\.44\.\d+)", 名)
        return 命.group(1) if 命 else ""

    码, 出 = 取("for-each-ref", "--format=%(refname:short)", "refs/heads/pre-squash")
    if 码 != 0:
        记("C18", 条款, "FAIL",
          "备份裸库不可读（`git for-each-ref` 非零退出），留档台账无从核验",
          (出 or "").strip()[:300] or "退出码 " + str(码))
        return
    分支 = [x.split("pre-squash/", 1)[1] for x in 出.strip().split("\n") if x.strip()]

    # 终态预演（2026-12-12）：本项判的是裸库「现状」，而 pre-push 跑在本项之前裸库尚未变更。
    # 一旦裸库里多出一个未登记的分支（误推，或有人 --no-verify 绕过 2-4 直推），本项即判 FAIL，
    # 于是连「删掉它」的那次推送也会被同一条判据拦下——门禁自锁，只剩 --no-verify 一条路，
    # 等于逼人长期开洞。故 pre-push 的防线 2-0c 把本次待删的 refs/heads/pre-squash/* 经
    # 环境变量 ZHC_PREPUSH_DROP 传入，本项按终态（该分支已不存在）判。
    # 只对「删除」生效，不提供任何「忽略某分支」能力，避免演化成绕过开关。
    待删 = {x.strip().split("pre-squash/", 1)[1]
            for x in os.environ.get("ZHC_PREPUSH_DROP", "").split(",")
            if "pre-squash/" in x}
    待删 &= set(分支)
    if 待删:
        分支 = [n for n in 分支 if n not in 待删]

    问题 = []
    if not 分支 and not 待删:
        问题.append("裸库 pre-squash/ 下无任何留档分支（squash 后台账为空，历史不可回溯）")
    for 名 in 分支:
        if not re.fullmatch(r"39\.44\.\d+[a-z]?(?:-\d+)?", 名):
            问题.append(f"留档分支名不合口径「{名}」（应为 39.44.<序号>[字母][-序号]）")

    标题基准, 需留档 = set(), set()
    if not os.path.isfile(说明):
        问题.append("分发/说明.md 缺失，留档分支无登记处")
    else:
        文 = io.open(说明, encoding="utf-8").read()
        for 行 in re.findall(r"^#{2,6}\s.*$", 文, re.M):
            标题基准.update(基准(t) for t in re.findall(r"39\.44\.\d+[a-z]?(?:-\d+)?", 行))
        标题基准.discard("")
        起集 = [m.start() for m in re.finditer(r"^#{2,6} ", 文, re.M)]
        for 起, 止 in zip(起集, 起集[1:] + [len(文)]):
            块 = 文[起:止]
            题 = 块.split("\n", 1)[0]
            # 判据精确化（2026-12-11 实现期实测到的一次误判）：节内叙述历史时会把上一轮的
            # 「`PR #91`」写进来，若原样参与匹配，新节就会被当成「本节合并记录」而要求它有留档分支，
            # 于是为凑绿只能去改说明.md 措辞——那正是本项要防的方向。故先剥离围栏块与行内代码，
            # 只把正文里裸写的 PR 引用当作本节合并记录。
            if re.search(r"39\.44\.\d+", 题):
                # 节边界精化（2026-12-14 实测到的第二次误判）：本文件顶层登记节用的是「九、」「十、」
                # 「十一、」中文序号，不是 markdown 标题，于是最后一个 `#### 39.44.43` 的文本范围一路延伸到
                # 文件末尾，后续登记节里裸写的 PR 号就被算成 39.44.43 的合并记录，报「带 PR 引用但裸库无
                # 留档分支」——与上一次同样会把人为逼去改措辞，故必须按真实边界判。
                # 做法：位置掩码（等长替换，位置与原文一一对应）+ 归属判定——PR 号只归属「其前方最近的
                # 版本标签」，且二者之间若夹着新的中文序号节，则说明该 PR 属于后面那个登记节，不归属本版本。
                掩 = re.sub(r"```.*?```", lambda m: " " * len(m.group(0)), 块, flags=re.S)
                掩 = re.sub(r"`[^`\n]*`", lambda m: " " * len(m.group(0)), 掩)
                版位 = [m.start() for m in re.finditer(r"39\.44\.\d+[a-z]?(?:-\d+)?", 掩)]
                节位 = [m.start() for m in re.finditer(r"^[一二三四五六七八九十]+、", 掩, re.M)]
                for m in re.finditer(r"PR\s*#\d+|\(#\d+\)", 掩):
                    前位 = [p for p in 版位 if p < m.start()]
                    if not 前位:
                        continue
                    if any(max(前位) < b < m.start() for b in 节位):
                        continue
                    需留档.update(基准(t) for t in re.findall(r"39\.44\.\d+[a-z]?(?:-\d+)?", 题))
        需留档.discard("")
    分支基准 = {基准(n) for n in 分支 if 基准(n)}
    缺登记 = [n for n in 分支 if 基准(n) and 基准(n) not in 标题基准]
    漏留档 = sorted(需留档 - 分支基准)
    for 名 in 缺登记:
        问题.append(f"留档分支 pre-squash/{名} 在说明.md 无对应小节标题（留档了但没登记，事后按版本查不到）")
    for 标 in 漏留档:
        问题.append(f"说明.md 的 {标} 小节带 PR 引用，但裸库无 pre-squash 留档分支"
                    f"（合并了却没塞留档，squash 后该版历史已不可回溯）")

    指向, 无标签 = {}, []
    for 名 in 分支:
        码2, 摘 = 取("rev-parse", "refs/heads/pre-squash/" + 名)
        if 码2 != 0:
            问题.append(f"留档分支指向不可达对象「pre-squash/{名}」")
            continue
        指向.setdefault(摘.strip(), []).append(名)
        码3, 日志 = 取("log", "--format=%s", "refs/heads/pre-squash/" + 名)
        if 码3 == 0 and 基准(名) and 基准(名) not in 日志:
            无标签.append(名)
    for 币, 组 in 指向.items():
        if len(组) > 1:
            问题.append("多个留档分支指向同一提交（重复留档）：" + "、".join(sorted(组)) + " → " + 币[:8])

    # ⑤ 的既存裁定（2026-12-12，39.44.33）：⑤ 判 WARN 的三件（pre-squash/39.44.19、39.44.23、39.44.27）
    # 是留档库里已经凝固的证据——它们的 tip 提交信息写的是「修了什么」而非版本号，而改写留档库等于销毁
    # 证据（⑤ 存在的理由）。一条永远挂在不可修复物件上的 WARN，实际效果是「每天看一眼红灯然后无视」，
    # 与本项存在的意义相反；但直接删掉 ⑤ 又会让新的无标签 tip 静默通过。故把「已裁定」搬到台账：
    # 裁定必须绑定裁定当时的 tip 全 sha，tip 一变立即失效并退回 WARN；台账不存在时保持原判（不强加依赖），
    # 不可解析判 FAIL（fail-closed），条目对应的分支在裸库已无则判 WARN 要求清账——豁免只对现有物件成立。
    裁件 = os.path.join(基线目录, "留档标签既存裁定.json")
    已裁, 裁警, 裁错 = {}, [], []
    if os.path.isfile(裁件):
        try:
            裁条 = json.loads(io.open(裁件, encoding="utf-8").read()).get("裁定")
            if not isinstance(裁条, list):
                raise ValueError("顶层无「裁定」数组")
        except Exception as 错:
            裁条 = []
            裁错.append("留档标签既存裁定台账不可解析（fail-closed，按未裁定处理）：" + str(错)[:160])
        for 项 in 裁条:
            if not isinstance(项, dict):
                裁错.append("裁定条目不是对象：" + repr(项)[:60])
                continue
            名 = str(项.get("分支", "")).split("pre-squash/", 1)[-1].strip()
            sha = str(项.get("tip", "")).strip().lower()
            if not re.fullmatch(r"39\.44\.\d+[a-z]?(?:-\d+)?", 名) or not re.fullmatch(r"[0-9a-f]{40}", sha):
                裁错.append("裁定条目格式不合口径「" + 名 + "」→ " + (sha[:8] or "空"))
                continue
            if 名 not in 分支:
                裁警.append("裁定条目 pre-squash/" + 名 + " 在裸库已无对应分支（孤儿裁定，须清账）")
                continue
            码4, 实 = 取("rev-parse", "refs/heads/pre-squash/" + 名)
            if 码4 != 0 or 实.strip().lower() != sha:
                裁警.append("裁定条目 pre-squash/" + 名 + " 的 tip 已变（裁定 " + sha[:8]
                          + " / 现状 " + (实.strip()[:8] or "不可达") + "），裁定失效须重裁")
                continue
            已裁[名] = sha
    问题.extend(裁错)
    未裁无标签 = [n for n in 无标签 if n not in 已裁]

    摘要 = (f"留档分支 {len(分支)} 个"
            + (f"（已按终态预演扣除本次待删 {len(待删)} 个）" if 待删 else "")
            + f" / 指向互异 {len(指向)} 个；"
            f"说明.md 按节登记 {len(分支) - len(缺登记)}/{len(分支)}；"
            f"反向需留档 {len(需留档)} 节、缺 {len(漏留档)}；"
            f"提交标签同源 {len(分支) - len(无标签)}/{len(分支)}"
            + ("（" + "、".join(未裁无标签) + " 的 tip 为合并当天追加的修正提交，消息不含版本标签）" if 未裁无标签 else "")
            + ("；标签既存裁定 " + str(len(已裁)) + " 个（" + "、".join(sorted(已裁))
               + "，台账绑定 tip 全 sha，tip 一变即失效重判）" if 已裁 else ""))
    判定 = "FAIL" if 问题 else ("WARN" if (未裁无标签 or 裁警) else "PASS")
    记("C18", 条款, 判定, 摘要,
       "；".join(问题 + 裁警) if (问题 or 裁警) else
       ("留档分支台账自洽；如出现反向缺件或重复指向，本条即变红"))


# ------------------------------------------- C19 文档节序号口径与自称计数自洽
def c19():
    """`分发/说明.md` 是整套交付体系的事实台账，靠节号索引：正文里散落「按 37.5 方式整体还原」
    「见 38.4」「§39.44.20」这类交叉引用。节号一旦漂移，引用就指向不存在的节，而 Markdown
    渲染照旧正常——人眼发现不了，机检此前也没有任何一项在读节号。

    2026-12-11 实测到一次真实漂移：说明.md 第 2386 行的节标题写成 `## 第三十八节 …`，而同篇
    其余 38 个节一律为 `## <中文序>、…`。后果有二：
    ① 按「中文序、」检索节号的脚本在该处断链，序号看上去 37 直接跳到 39；
    ② 该节内文小节前缀仍是 `38.x`，形成「标题按第…节式、内文按 38 编号」的自相矛盾。

    本项把「节号口径」变成机检，判据三条：
    ① 二级标题只允许两种形态——`## <中文序>、<标题>`（含 `〇`／`〇-N` 前言节）与
       `## 39.<序号> <标题>`（版本归档节）；出现第三种形态即格式破例；
    ② 中文序节序号须为 1..N 连续：跳号说明中间某节被改名或删号，重号说明两节抢同一个号，
       两者都会让正文交叉引用产生歧义；
    ③ 节标题自述数量（「七个会静默出错的陷阱」里的「七个」）时，块内 `### <节号>.<k>` 的
       独立小节数须等于 N——标题说七个、正文只写六条，是最容易蒙过评审的一类缺漏。

    边界：只读标题与计数，不判标题措辞、不判小节内容；代码围栏内的 `## ` 一律跳过
    （说明.md 贴了大量 shell 片段，注释行也以 `#` 开头，不剥围栏会造出鬼标题）。
    `方案/收口速查_*.md` 参与同一套规则，缺失只记 WARN——它是辅助速查件，不是台账本体。
    """
    条款 = ("文档节序号口径自洽：`分发/说明.md` 二级标题只允许「`## <中文序>、…`」与 "
            "「`## 39.<序号> …`」两种形态（出现 `## 第三十八节 …` 这类第三种形态即格式破例）、"
            "中文序节须 1..N 连续（不跳号不重号）、版本归档节序号须严格递增、"
            "节标题自述「<N>个」时块内独立小节数须等于 N（`方案/收口速查_*.md` 同规则，缺失记 WARN）")

    中文 = {"〇": 0, "零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
            "六": 6, "七": 7, "八": 8, "九": 9}

    def 转数(s):
        if not s:
            return None
        if s in 中文:
            return 中文[s]
        if "十" in s:
            高, _, 低 = s.partition("十")
            return (中文.get(高, 1) if 高 else 1) * 10 + (中文.get(低, 0) if 低 else 0)
        return None

    def 标题与行(文):
        出, 围 = [], False
        for 序, 行 in enumerate(文.split("\n"), 1):
            if 行.strip().startswith("```"):
                围 = not 围
                continue
            if 围:
                continue
            if 行.startswith("## "):
                出.append((序, 行.rstrip()))
        return 出

    问题 = []
    说明节数 = 说明版数 = 0
    文件清单 = [(os.path.join(ZHC, "分发", "说明.md"), True)]
    文件清单 += [(p, False) for p in sorted(glob.glob(os.path.join(ZHC, "方案", "收口速查*.md")))]
    for 路, 必检 in 文件清单:
        名 = os.path.basename(路)
        if not os.path.isfile(路):
            if 必检:
                问题.append("缺 分发/说明.md（节号台账本体，节号口径无从核验）")
            else:
                问题.append("WARN 缺 " + 名)
            continue
        文 = io.open(路, encoding="utf-8").read()
        行池 = 文.split("\n")
        行表 = 标题与行(文)
        中文序, 版本序 = [], []
        for 位, (行号, 题) in enumerate(行表):
            止 = 行表[位 + 1][0] - 1 if 位 + 1 < len(行表) else len(行池)
            块 = re.sub(r"(?ms)^\s*```.*?^\s*```", " ", "\n".join(行池[行号 - 1:止]))
            版 = re.match(r"## (39\.\d+)(?:\s|$)", 题)
            if 版:
                版本序.append((float(版.group(1)), 行号, 题))
                continue
            序 = re.match(r"## (第?)([〇零一二三四五六七八九十]+)(-\d+)?([、节])", 题)
            if not 序:
                问题.append(f"{名} 第 {行号} 行二级标题既非「中文序、」节也非「39.<序号>」版本节："
                            f"{题[:40]}")
                continue
            if 序.group(1) == "第":
                问题.append(f"{名} 第 {行号} 行节标题格式破例（`第…节` 式）：{题[:40]}"
                            f"（全篇口径为 `## <中文序>、…`，破例会让按节号检索的脚本在此断链）")
                continue
            if 序.group(4) != "、":
                问题.append(f"{名} 第 {行号} 行节标题分隔符非「、」：{题[:40]}")
                continue
            数 = 转数(序.group(2))
            if 序.group(3) or 数 == 0:
                continue           # 〇 / 〇-N 前言节，不参与 1..N 连续判定
            中文序.append((数, 行号, 题))
            自 = re.search(r"([〇零一二三四五六七八九十]+)个", 题)
            if 自:
                期 = 转数(自.group(1))
                实 = set(re.findall(r"(?m)^### " + str(数) + r"\.(\d+)", 块))
                if 实 and len(实) != 期:
                    问题.append(f"{名} 第 {行号} 行节标题自称「{自.group(1)}个」，"
                                f"块内实际独立小节 {len(实)} 条：{题[:40]}")
        if 必检:
            说明节数, 说明版数 = len(中文序), len(版本序)
        偏差 = [(i, x) for i, x in enumerate(中文序, 1) if x[0] != i]
        if 偏差:
            i, (数, 行号, 题) = 偏差[0]
            问题.append(f"{名} 第 {行号} 行节序号为 {数}，按序应为 {i}：{题[:36]}"
                        f"（首处偏差；跳号或重号会让正文『见 N.M』类引用指错节）")
        重 = sorted({x[0] for x in 中文序 if [y[0] for y in 中文序].count(x[0]) > 1})
        if 重:
            问题.append(f"{名} 节序号重复：{'、'.join(str(x) for x in 重)}")
        for j in range(1, len(版本序)):
            if 版本序[j][0] <= 版本序[j - 1][0]:
                问题.append(f"{名} 第 {版本序[j][1]} 行版本归档节 {版本序[j][2][:20]} 未严格递增")
    真问题 = [x for x in 问题 if not x.startswith("WARN ")]
    仅建议 = [x[2:] for x in 问题 if x.startswith("WARN ")]
    摘要 = (f"说明.md 中文序节 {说明节数} 节 + 版本归档节 {说明版数} 节；节号形态与连续性"
            + ("全部合规" if not 真问题 else f"存在 {len(真问题)} 处偏差")
            + "；节标题自称数量与块内小节数逐节对齐")
    记("C19", 条款, "FAIL" if 真问题 else ("WARN" if 仅建议 else "PASS"), 摘要,
       "；".join(真问题) if 真问题 else
       ("；".join(仅建议) if 仅建议 else
        "节号台账自洽；新增节须沿用 `## <中文序>、…` 或 `## 39.<序号> …`，标题自称数量须与正文小节数一致"))


# ---------------------------------------------------------------- C20 换行符口径声明 ≡ 实物
def c20():
    """门禁脚本的行尾是「隐性契约」：`githooks/` 下的 sh 脚本一旦被检出成 CRLF，sh 会报
    `$'\r': command not found`，钩子当场失效——而 C16 只核文件在位与语义完整，查不出这个。

    2026-12-11 实测到真实缺口：`.gitattributes` 只显式锁了 `pre-commit` / `pre-push` 两件，
    而同目录的 `check-git-version.sh`、`check-worktree-integrity.sh` 由这两个钩子用 `.` 引入、
    同样由 sh 解释，`git check-attr eol` 实测为 `unspecified`——即行尾完全听凭各机器
    `core.autocrlf` 决定。本机恰好不转换，换机检出即成 CRLF，表现为「钩子在位、语义完整、
    C16 全绿，但提交从不被拦」。这类失效不报错、不留痕，只能靠机检兜。

    判据三条，真值一律用 `git check-attr` 向 git 属性链现取，不读 .gitattributes 文本
    （文本匹配无法表达「后出现者优先」，也判不出例外段落是否真的覆盖了通配规则）：
    ① `githooks/` 下每个 sh 执行件（无扩展名或 `.sh`）实效 `text=eol lf`，`*.ps1` 实效
       `text=eol crlf`——与 `.gitattributes` 注释里声明的口径一致；
    ② 被声明为 `eol=lf` 的脚本，工作区字节不得含 CR：声明了却没生效（换机检出、被
       `git add --renormalize` 之外的编辑器改回）时，属性看起来仍是对的；
    ③ 反向覆盖：`githooks/` 下任一文件的 `eol` 不得为 `unspecified`。新增钩子若不随之纳入
       声明，就会静默落在口径之外——这一条把「忘登记」变成红灯，而不是靠人记。

    边界：只管 githooks 与仓库自身门禁脚本的行尾，不判全仓行尾是否统一（`.gitattributes`
    已明确写「仓库内已有文件行尾并不统一」，那是有意为之的历史现状，不是缺陷）；
    git 不可用时记 WARN 不记 FAIL，避免无 git 环境把环境缺失误判成架构漂移。
    """
    条款 = ("换行符口径声明 ≡ 实物：`githooks/` 下 sh 执行件（无扩展名或 `.sh`）须实效 "
            "`text eol=lf`、`*.ps1` 须实效 `text eol=crlf`；被声明 `eol=lf` 的脚本工作区字节"
            "不得含 CR；`githooks/` 下任一文件 `eol` 属性不得为 `unspecified`"
            "（新增钩子须同步纳入声明，防「在位、语义完整但门禁静默失效」）")

    问题, 建议, 明细 = [], [], []
    钩目录 = os.path.join(ZHC, "githooks")
    if not os.path.isdir(钩目录):
        问题.append("缺 githooks/ 目录（C16 判门禁在位，本项判其行尾口径，目录不在则无从核）")
        记("C20", 条款, "FAIL", "缺 githooks/ 目录", "；".join(问题))
        return
    if not os.path.isfile(os.path.join(ZHC, ".gitattributes")):
        问题.append("缺 .gitattributes（行尾口径无声明载体，全部脚本落回 core.autocrlf 自由决定）")
        记("C20", 条款, "FAIL", "缺 .gitattributes", "；".join(问题))
        return

    件 = sorted(f for f in os.listdir(钩目录) if os.path.isfile(os.path.join(钩目录, f)))
    if not 件:
        问题.append("githooks/ 下无任何文件（C16 判七件齐备，此处无件则口径检查退化）")
        记("C20", 条款, "FAIL", "githooks/ 为空", "；".join(问题))
        return
    rels = ["githooks/" + f for f in 件]
    # 自指防护：本脚本自身被 CRLF 化后仍能跑通，但会让 diff 与指纹无谓抖动
    rels += ["方案/工具/架构自检.py"]

    try:
        出 = subprocess.run([GIT, "check-attr", "eol", "text", "--"] + rels,
                            cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=60)
        原 = 出.stdout.decode("utf-8", "ignore")
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
    except Exception as 异:
        记("C20", 条款, "WARN", "git 不可用，行尾属性无从现取",
           f"{type(异).__name__}: {异}（本项不判 FAIL，避免环境缺失被误判为架构漂移）")
        return

    属性 = {}
    for 行 in 原.splitlines():
        段 = [s.strip() for s in 行.split(":")]
        if len(段) >= 3:
            属性.setdefault(段[0], {})[段[1]] = 段[2]

    for rel in rels:
        名 = os.path.basename(rel)
        e = 属性.get(rel, {}).get("eol", "unspecified")
        t = 属性.get(rel, {}).get("text", "unspecified")
        期 = "crlf" if rel.lower().endswith(".ps1") else "lf"
        明细.append(f"{名}: eol={e} text={t}（应为 {期}）")
        if e == "unspecified":
            问题.append(f"{rel} 的行尾属性为 unspecified：未纳入 .gitattributes 声明，"
                        f"检出结果听凭各机 core.autocrlf 决定（C16 仍会判其「在位」）")
            continue
        if e != 期:
            问题.append(f"{rel} 实效 eol={e}，与口径要求的 {期} 不符")
            continue
        if e == "lf" and not rel.lower().endswith(".ps1"):
            路 = os.path.join(ZHC, *rel.split("/"))
            if os.path.isfile(路):
                try:
                    if b"\r" in io.open(路, "rb").read():
                        问题.append(f"{rel} 已声明 eol=lf，但工作区字节含 CR"
                                    f"（声明未生效：sh source 时会报 `$'\\r': command not found`）")
                except OSError as 异:
                    建议.append(f"{名} 读取失败：{异}")

    真问题 = [x for x in 问题 if not x.startswith("WARN ")]
    sh件 = sum(1 for f in 件 if not f.lower().endswith(".ps1"))
    ps件 = len(件) - sh件
    摘要 = (f"githooks {len(件)} 件（sh 执行件 {sh件} / ps1 {ps件}）+ 本脚本自身，"
            f"eol 属性经 `git check-attr` 现取；"
            + ("口径全部对齐" if not 真问题 else f"存在 {len(真问题)} 处偏差"))
    记("C20", 条款, "FAIL" if 真问题 else ("WARN" if 建议 else "PASS"), 摘要,
       "；".join(真问题) if 真问题 else
       ("；".join(建议) if 建议 else "；".join(明细)))


def c21():
    """门禁脚本的字节编码是第二层隐性契约：C20 管住了「行尾怎么落盘」，编码层无人管。

    与 C20 同族、不重叠：C20 用 `git check-attr` 判 eol（CR / LF），本项判 BOM 与 UTF-8
    合法性（首字节有无 EF BB BF、字节序列能否解码）。两类缺陷表现同一症状——「钩子在位、
    语义完整、本地全绿，换台机器就不拦」，但成因与修法完全不同，缺一条就是留一个盲区。

    2026-12-11 实测到的现状：`githooks/` 六件全部无 BOM 且含大量中文。本机系统 ACP 为
    cp65001（已开「使用 Unicode UTF-8 提供全球语言支持」），故无 BOM 也正常解码——用最小
    复现件（同内容有 BOM / 无 BOM 各一份）交 PowerShell 5.1 执行，两版 stdout 字节完全一致，
    即本机不可复现故障。这正是危险之处：`install.ps1` 自述用途是「新克隆 / 换机后一键重建」，
    而默认中文 Windows 的 ACP 是 cp936，PS 5.1 读无 BOM 的 UTF-8 脚本会按 GBK 逐字节解码，
    中文提示全变乱码；更远的坑是——一旦有人在这类脚本里写下中文字符串比较、中文路径或中文
    正则，逻辑会静默失效且不报错，只剩「门禁跑了、但判据不是原来那条」。arch 体系以往所有
    检查都止于「文件在不在、语义全不全」，字节层谁都没管，本项即该空档的封口。

    三条判据，全部直接读工作区字节，不经 git、不硬编码文件数：
    ① `githooks/` 下每个文件须是合法 UTF-8：解码失败即 FAIL——各工具读到坏字节会静默替换成
       U+FFFD，中文提示与字符串比较随之失真，且不会有任何报错；
    ② 含非 ASCII 的 `*.ps1` 须以 UTF-8 BOM 开头：BOM 是 PS 5.1 认定「此件按 UTF-8 解码」的
       唯一标记，缺它就把解码方式交给各机 ACP；
    ③ sh 执行件（无扩展名或 `.sh`）不得带 BOM，且首行须为 `#!` shebang：BOM 会挡在 shebang
       之前，内核据首两字节判解释器，结果是「钩子存在、权限正确、但从不执行」；既非 ps1 又无
       shebang 的文件同样拦下——新增件必须显式归属 sh 或 ps1 两种口径之一，不许落在口径之外。

    边界：只覆盖 `githooks/`。`方案/工具/` 下的 .py 不纳入——CPython 读源码默认按 UTF-8
    且容忍 BOM（仓内已有四个历史件带 BOM 仍正常工作），强求统一只会制造无收益的大 diff；
    `githooks/` 是唯一「被别的解释器按机器区域设置解释」的执行入口，风险面集中在此。
    本项不依赖 git，故无 WARN 分支：判的是工作区字节，读得到就必须合规。
    """
    条款 = ("脚本字节编码口径 ≡ 运行期解读：`githooks/` 下文件须为合法 UTF-8；含非 ASCII 的 "
            "`*.ps1` 须带 UTF-8 BOM（PS 5.1 无 BOM 时按系统 ACP 解码，默认中文 Windows 为 "
            "cp936，中文提示与中文字符串比较静默失真）；sh 执行件不得带 BOM 且首行须为 `#!` "
            "shebang（BOM 挡在 shebang 前会使钩子从不执行）；不得存在两种口径之外的文件")

    问题, 明细 = [], []
    钩目录 = os.path.join(ZHC, "githooks")
    if not os.path.isdir(钩目录):
        记("C21", 条款, "FAIL", "缺 githooks/ 目录",
           "C16 判门禁在位、C20 判行尾、本项判编码，目录不在则三者均无从核")
        return

    件 = sorted(f for f in os.listdir(钩目录) if os.path.isfile(os.path.join(钩目录, f)))
    if not 件:
        记("C21", 条款, "FAIL", "githooks/ 为空", "无件则编码口径检查退化，等同放行")
        return

    BOM = b"\xef\xbb\xbf"
    for f in 件:
        路 = os.path.join(钩目录, f)
        try:
            原 = io.open(路, "rb").read()
        except OSError as 异:
            问题.append(f"{f} 读取失败：{异}")
            continue
        有BOM = 原.startswith(BOM)
        正 = 原[len(BOM):] if 有BOM else 原
        可解 = True
        try:
            正.decode("utf-8")
        except UnicodeDecodeError as 异:
            可解 = False
            问题.append(f"{f} 不是合法 UTF-8：偏移 {异.start} 处无法解码"
                        if 异.start is not None else f"{f} 不是合法 UTF-8")
        非ASCII = any(x > 127 for x in 正)
        是ps = f.lower().endswith(".ps1")

        if 是ps:
            if 非ASCII and not 有BOM:
                问题.append(f"{f} 含非 ASCII 但无 UTF-8 BOM：PS 5.1 在非 UTF-8 ACP 的机器上"
                            f"会按 GBK 解码本件，中文提示变乱码、中文字符串比较静默失效"
                            f"（本机 ACP 恰为 UTF-8 故不显形，换机即现）")
            明细.append(f"{f}: ps1 BOM={有BOM} 非ASCII={非ASCII} utf8={可解}")
        else:
            if 有BOM:
                问题.append(f"{f} 为 sh 执行件却带 UTF-8 BOM：BOM 挡在 `#!` 之前，"
                            f"内核按首两字节判解释器失败，钩子「在位但从不执行」")
            首 = 正.split(b"\n", 1)[0]
            有shebang = 首.startswith(b"#!")
            if not 有shebang:
                问题.append(f"{f} 既非 .ps1、首行也不是 `#!` shebang：不落在任何一种编码口径内，"
                            f"新增件须显式归属 sh 或 ps1")
            明细.append(f"{f}: sh BOM={有BOM} shebang={有shebang} utf8={可解}")

    摘要 = (f"githooks {len(件)} 件逐件读工作区字节核 BOM / UTF-8 / shebang；"
            + ("口径全部对齐" if not 问题 else f"存在 {len(问题)} 处偏差"))
    记("C21", 条款, "FAIL" if 问题 else "PASS", 摘要,
       "；".join(问题) if 问题 else "；".join(明细))

# ------------------------------------------- 提交信息字节判据（C22 与 commit-msg 共用）
# 单一真源：C22 判「已入库的 HEAD 消息」，githooks/commit-msg 判「提交当场的消息文件」，
# 两处必须是同一套判据。若各写一份，必然出现「提交时放行、推送时才拦」或反过来的分叉，
# 而这类分叉只在坏提交已经生成后才暴露，等于白拦一次。
# 故判据只在此实现一次，两处都调它；改动判据也只需改这一处。
BOM = b"\xef\xbb\xbf"


def 校验消息字节(消, 标称):
    """核对提交消息原始字节，返回 (问题列表, 摘要片段)；问题列表为空即合规。

    参数 消 是「消息体」原始字节：判 HEAD 时取 `git cat-file commit HEAD` 里首个空行
    之后的部分；commit-msg 钩子则直接取 `$1` 文件全字节（该时点文件里只有作者消息与
    以 `#` 开头的 git 注释，尚未生成 commit 头）。全程不做解码后校验、不 rstrip——
    判的就是落盘字节本身。

    判据四条（与 C22 条款一一对应，不在此处另立口径）：
    ① 不得以 UTF-8 BOM 开头；② 不得含 CR；③ subject（首个 `\\n` 之前）strip 后非空
    且不以空白字节开头；④ subject 不超过 100 字符。
    """
    问题 = []
    行集 = 消.split(b"\n")
    首 = 行集[0] if 行集 else b""
    首字 = 首.decode("utf-8", "replace")
    有BOM = 消.startswith(BOM)
    CR数 = 消.count(b"\r")

    if 有BOM:
        问题.append(f"{标称} 的提交消息以 UTF-8 BOM 开头（EF BB BF）：`git log` 首字符带不可见 "
                    f"U+FEFF，按 subject 前缀匹配的台账核对与发布脚本在该提交上断链，"
                    f"成因多为 PowerShell `Out-File -Encoding utf8` / `Encoding::UTF8` 写消息文件")
    if CR数:
        问题.append(f"{标称} 的提交消息含 {CR数} 处 CR（0x0D）：CRLF 写消息会使入库消息"
                    f"每行尾带不可见回车符，`rebase` / `format-patch` / `--oneline` 的 "
                    f"subject 比较随之错位")
    if not 首.strip():
        问题.append(f"{标称} 的 subject 为空：`--oneline` 中显示为空白行，按 subject 定位的检索失效")
    elif 首[:1] in (b" ", b"\t"):
        问题.append(f"{标称} 的 subject 以空白字节开头：多为消息模板首行空行或缩进所致")
    if len(首字) > 100:
        问题.append(f"{标称} 的 subject 长 {len(首字)} 字符，超过 100：多处按宽度截断显示，"
                    f"按 subject 定位日志与 39.44 台账核对会失配")

    摘要 = f"BOM={有BOM} CR={CR数} subject={len(首字)}字 「{首字[:40]}」"
    return 问题, 摘要


def 检查消息文件(路径):
    """commit-msg 钩子入口：只跑上条判据，不跑其余检查项（钩子内要快，不重跑 22 项）。

    退出码 0 放行 / 1 拦截，与门禁其余部分同为 fail-closed：读不到消息文件、
    路径缺失一律拦下，不放行「判不了就当合规」。
    """
    标 = "提交消息文件"
    if not 路径:
        print("[commit-msg] 未收到消息文件路径（钩子调用异常），按 fail-closed 拒绝本次提交。")
        return 1
    try:
        原 = io.open(路径, "rb").read()
    except OSError as 异:
        print(f"[commit-msg] 读不到消息文件 {路径}：{异}（按 fail-closed 拒绝本次提交）")
        return 1
    问题, 摘要 = 校验消息字节(原, 标)
    if 问题:
        print(f"  证据：{摘要}")
        for x in 问题:
            print(f"  - {x}")
        return 1
    print(f"[commit-msg] 提交信息字节口径通过（{摘要}）")
    return 0


def c22():
    """提交信息是入库记录里唯一「人写的、机器从不读」的字节串：C21 管住了 githooks 文件的
    BOM 与 UTF-8 合法性，提交消息这一层此前零覆盖——而它的写盘路径恰恰最容易带上 BOM。

    2026-12-11 实测到真实个例：本轮 PR #96 的 squash 提交 `83a99e5`，subject 首字节为
    `EF BB BF`。成因不在 git，而在写消息的方式——PowerShell 5.1 的 `Out-File -Encoding utf8`
    与 `[System.Text.Encoding]::UTF8` 默认都带 BOM，`git commit -F` 原样入库；而同一轮的
    `6977842` 由 Python `io.open(encoding="utf-8")` 写入则干净无 BOM。同一台机器、同一个人、
    相隔十分钟的两次提交，只因换了写消息的工具就分叉——这正是「口径没定、听凭工具默认」的
    典型形态，与 C20（行尾）、C21（脚本编码）同源，只是落点又下一层。

    四条判据，真值一律用 `git cat-file commit HEAD` 取原始字节、不经任何解码与 rstrip：
    ① 消息不得以 UTF-8 BOM 开头：`git log` 首字符会带不可见 U+FEFF，按 subject 前缀做匹配的
       脚本（含本仓 C17/C18 台账核对、发布说明生成）在该提交上全部断链，而人眼看 log 毫无异常；
    ② 消息不得含 CR：Windows 下以 CRLF 文本或 `-m` 多行写消息，入库后每行尾带 `\r`，
       `git rebase`/`format-patch`/`--oneline` 的 subject 比较随之错位；
    ③ subject（首个 `\n` 之前）strip 后不得为空，且不得以空白字节开头：`Out-File` 的尾随换行、
       模板文件首行空行都会造出空 subject 或前导空行，这类提交在 `--oneline` 里显示为空白行；
    ④ subject 长度不超过 100 字符：超长 subject 在各处被截断显示，按 subject 定位的日志检索
       与 39.44 台账核对会失配。

    覆盖面边界与拦截面，必须写清，否则会被误读成「只判 tip 所以等于没拦」：
    - 只判 tip（HEAD 这一条），不溯及既往。历史提交不可改写，把判据做成全历史扫描，立刻会
      在本仓已有提交上制造一堆无法修复的假红项——这与 C18「不得为凑绿改写留档库」同一立场。
    - 拦截面分两层，判据同一份（校验消息字节()）：
      a) githooks/commit-msg（2.14 新增第七件）在「消息已生成、提交对象尚未创建」时调本脚本
         的 `--check-msg` 入口，坏消息**进不了本地历史**，当场就被拒，无需事后 --amend；
      b) pre-push 防线 2-1 调本脚本时再判一次作为兜底——本地钩子可被 `--no-verify` 绕过，
         末端门禁仍要在场。两层是「前移拦 + 末端兜」，不是二选一。
    - 本轮之前（C22 落地当轮）只有 (b)：加 (a) 需新增 githooks 第七件，牵动 C16（件数口径）、
      C20（新增件须纳入 eol 声明）、C21（新增件须归属 sh/ps1 编码口径）三处判据同时改，
      故拆成两轮落地，先建末端门禁、再前移时机，避免一次改出两处漂移。
    - CI 侧 HEAD 可能是 GitHub 合成的 merge 提交（消息由平台生成、必然干净），故 CI 判的是
      「平台合成件」而非作者提交——不必因此判 SKIP，本地侧的 commit-msg 与 pre-push 已覆盖。
    """
    条款 = ("提交信息字节口径 ≡ 入库记录：`HEAD` 提交消息不得以 UTF-8 BOM 开头（`git log` "
            "首字符带 U+FEFF，按 subject 前缀匹配的台账核对与发布脚本在该提交上断链）、"
            "不得含 CR（CRLF 写消息致 subject 比较错位）、subject 须非空且不以空白开头、"
            "长度不超过 100 字符；只判 tip 不溯及既往（历史提交不可改写，全历史扫描只会制造"
            "不可修复的假红项）；拦截面分两层且判据同一份——`githooks/commit-msg` 在提交当场"
            "调 `--check-msg` 拦截（坏消息进不了本地历史），`pre-push` 防线 2-1 调本脚本兜底"
            "（防 `--no-verify` 绕过）")

    问题, 明细 = [], []
    try:
        出 = subprocess.run([GIT, "cat-file", "commit", "HEAD"], cwd=ZHC,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
        原 = 出.stdout
    except Exception as 异:
        记("C22", 条款, "WARN", "git 不可用或 HEAD 不可读，提交信息无从现取",
           f"{type(异).__name__}: {异}（本项不判 FAIL，避免无 git 环境被误判为架构漂移）")
        return

    try:
        短 = subprocess.run([GIT, "rev-parse", "--short", "HEAD"], cwd=ZHC,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=30).stdout.decode("ascii", "ignore").strip()
    except Exception:
        短 = "HEAD"

    头, 隔, 消 = 原.partition(b"\n\n")
    if not 隔:
        问题.append("commit 对象解析异常：头部与消息之间未找到空行分隔")
        消 = b""

    # 判据本体在 校验消息字节()，与 githooks/commit-msg 同一实现：本项判已入库的 HEAD，
    # 钩子判提交当场的消息文件，两处只可能口径一致，不会各写一份后悄悄分叉。
    子问题, 子摘要 = 校验消息字节(消, 短)
    问题 += 子问题
    明细.append(f"{短}: {子摘要}")
    摘要 = ("HEAD 提交消息取原始字节核 BOM / CR / subject 空值·前导空白·长度；"
            + ("字节口径干净" if not 问题 else f"存在 {len(问题)} 处偏差"))
    记("C22", 条款, "FAIL" if 问题 else "PASS", 摘要,
       "；".join(问题) if 问题 else "；".join(明细))


def c23():
    """C21 把 `githooks/` 的字节编码管住了，`.py` 整片留在口径之外。上一版给出的理由是
    「仓内已有四个历史件带 BOM 仍正常工作」——2026-12-11 全仓实测，这句话里的「四个」是错的：
    被跟踪的 `*.py` 共 307 件，带 UTF-8 BOM 或含 CR 的有 **60 件**（17 件带 BOM、43 件仅含 CR），
    全部仍是合法 UTF-8。事实口径错了，就不能再拿它当「不必管」的依据。

    但也不能反过来直接判全仓零 BOM 零 CR：那会立刻在 60 件上落红，而这 60 件里有冻结件、历史
    快照、真机验证留痕——它们的字节是当时的实测证据，改写等于污染证据；剩下的是在用脚本，
    CPython 读源码默认 UTF-8 且容忍 BOM，强改只换来无收益的大 diff。这与 C18「不得为凑绿改被
    检查对象」同一立场。

    故本项判的是「存量与增量分治」，而不是「全仓必须干净」：
    ① 清单外件（新件与从未劣化的旧件）零容忍：不得带 BOM、不得含 CR。新增劣化一律 FAIL——
       否则豁免清单会变成「既然老的能带，新的也能带」的许可证；
    ② 清单内件只许改善不许劣化：当前 BOM / CR 计数比登记值更差即 FAIL。豁免减免量不减免增量，
       不得在豁免名下继续加重；
    ③ 清单内件一旦改善（BOM 消失或 CR 变少）即 WARN，要求从清单删条。清单不删条就只会单向
       变长，三年后没人知道哪条还有效——这层「改善须清账」是清单机制不腐烂的唯一保险；
    ④ 清单条目对应的路径已不在被跟踪清单内（改名 / 删除）即 WARN，要求清账。

    真值一律读工作区字节，路径清单经 `git ls-files '*.py'` 现取，不硬编码件数；git 不可用记
    WARN 不记 FAIL（无 git 环境不该被误判为架构漂移）。清单缺失或损坏记 FAIL——判不了就必须
    说出来，不能「找不到台账就当合规」，那是把 fail-open 写进判据。
    """
    条款 = ("`.py` 源文件编码存量豁免 ≡ 只减免量不减免增量：被跟踪的 `*.py` 若不在 "
            "`方案/基线数据/py编码_存量豁免.json` 清单内，须无 UTF-8 BOM 且无 CR（新件零容忍）；"
            "清单内件的 BOM / CR 计数只许减少不许增加（改善即 WARN 要求清账，劣化即 FAIL）；"
            "清单路径失效即 WARN 要求清账；清单缺失即 FAIL（不得 fail-open 放行）")

    问题, 建议, 明细 = [], [], []
    清单路 = os.path.join(ZHC, "方案", "基线数据", "py编码_存量豁免.json")

    try:
        出 = subprocess.run([GIT, "ls-files", "*.py"], cwd=ZHC, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120)
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
        跟踪 = [x for x in 出.stdout.decode("utf-8", "ignore").split("\n") if x.strip()]
    except Exception as 异:
        记("C23", 条款, "WARN", "git 不可用，被跟踪 .py 清单无从现取",
           f"{type(异).__name__}: {异}（本项不判 FAIL，避免无 git 环境被误判为架构漂移）")
        return
    if not 跟踪:
        记("C23", 条款, "FAIL", "`git ls-files '*.py'` 返回空",
           "无被跟踪件则本项无从判，等同放行；须确认是否在仓库根运行")
        return

    try:
        台账 = json.load(io.open(清单路, encoding="utf-8"))
        登记 = 台账.get("件") or {}
        if not isinstance(登记, dict):
            raise ValueError("「件」字段不是对象")
    except Exception as 异:
        记("C23", 条款, "FAIL", "编码存量豁免清单缺失或不可解析",
           f"{清单路}：{type(异).__name__}: {异}（清单不在则本项判不了，按 fail-closed 记 FAIL）")
        return

    跟踪集 = set(跟踪)
    for rel in 跟踪:
        路 = os.path.join(ZHC, *rel.split("/"))
        try:
            原 = io.open(路, "rb").read()
        except OSError as 异:
            问题.append(f"{rel} 读取失败：{异}")
            continue
        有BOM = 原.startswith(BOM)
        CR数 = 原.count(b"\r")
        if rel in 登记:
            旧 = 登记[rel] or {}
            旧BOM = bool(旧.get("BOM"))
            旧CR = int(旧.get("CR") or 0)
            if (有BOM and not 旧BOM) or CR数 > 旧CR:
                问题.append(f"{rel} 在豁免清单内却继续劣化（BOM {旧BOM}→{有BOM}、CR {旧CR}→{CR数}）："
                            f"豁免只减免量、不减免增量，不得在豁免名下加重")
            elif 有BOM != 旧BOM or CR数 != 旧CR:
                建议.append(f"{rel} 已改善（BOM {旧BOM}→{有BOM}、CR {旧CR}→{CR数}）："
                            f"请从清单删除该条，避免清单单向变长后无人可辨真伪")
            明细.append(f"{rel}: 现 BOM={有BOM} CR={CR数} / 登记 BOM={旧BOM} CR={旧CR}")
        else:
            if 有BOM or CR数:
                问题.append(f"{rel} 不在豁免清单内却带 BOM / CR（BOM={有BOM}、CR={CR数}）："
                            f"新件零容忍——写盘时用 `io.open(..., encoding='utf-8', newline='\\n')` "
                            f"或 `[IO.File]::WriteAllText`，不要用 PS 5.1 的 `Out-File -Encoding utf8`"
                            f"（默认带 BOM）与 CRLF 另存；确属历史成因须显式登记，不得放宽判据")
            明细.append(f"{rel}: 清单外 BOM={有BOM} CR={CR数}")

    for rel in sorted(登记):
        if rel not in 跟踪集:
            建议.append(f"清单条目 {rel} 已不在被跟踪清单内（改名或删除）：请清账")

    BOM件 = sum(1 for v in 登记.values() if isinstance(v, dict) and v.get("BOM"))
    摘要 = (f"被跟踪 .py {len(跟踪)} 件；豁免 {len(登记)} 件（BOM {BOM件} / 仅 CR "
            f"{len(登记) - BOM件}）；"
            + ("清单外件零偏差、清单内件无劣化" if not 问题 else f"存在 {len(问题)} 处越界"))
    记("C23", 条款, "FAIL" if 问题 else ("WARN" if 建议 else "PASS"), 摘要,
       "；".join(问题) if 问题 else ("；".join(建议) if 建议 else "；".join(明细)))


def c24():
    """C23 管的是 `.py` 的字节（BOM / CR 存量），但它只管「这件带了什么字节」，不管
    「git 认不认这个字节」。两者不是一回事：`*.py` 的 `text eol=lf` 会让 git 在比较内容前
    先把工作区的 CRLF 规范化成 LF，再跟 index 里的 blob 比——若 blob 存的就是当年的 CRLF，
    规范化后必然全行不等，于是**只要这件被任何工具按原字节重写过一次，就出现整件假 diff**。

    2026-12-12 实测（`验证/第6级/门禁_契约_6.9.py`）：把读到的字节原样写回，`git status`
    立刻报 ` M`，`git diff --numstat` 报 91/91 全行改动，字节与 blob 逐字节相同，
    `git update-index --refresh` 也消不掉——差异不在内容，在换行规范化这条路径本身。平时
    之所以看不见，是 stat 缓存（mtime + size 命中即跳过内容比较）把它盖住了；一旦 mtime
    变化就长期暴露，直接污染 C11 的工作区清洁计数与收口核验读数。39.44.27 只补了被反向
    实测撞上的 `推理/_探针41.py` 一件，同类的其余 24 件当时未处置，本项即为此而设。

    故本项判的是「属性与字节同源」，且**只判一个方向**：
    ① 工作区字节含 CR 的 `.py`，其 `text` 属性必须是 `unset`（即显式 `-text`）；否则 FAIL。
       这类件处在「一碰就假 M」的状态——不是风格问题，是会让机器读数失真的机械故障；
    ② 不含 CR 的件即使被 `-text` 覆盖也不报。方向不对称是刻意的：`-text` 对纯 LF 件没有
       副作用（不做转换就等于不做转换），而 `推理/真机验证_*.py` 这条通配正压在 24 件已归
       LF 的历史实测脚本上——它们的字节要护，属性留着不伤人。反过来要求「LF 件不得 `-text`」
       只会逼人去动证据件，那是拿判据换整齐。

    真值读工作区字节，属性值经 `git check-attr text --stdin` 一次批量现取（不逐件起进程，
    也不硬编码件数）；git 不可用记 WARN 不记 FAIL。本项不写死文件清单——豁免在
    `.gitattributes` 里，本项只核它是否覆盖到了该覆盖的件。
    """
    条款 = ("`.py` 换行属性与字节同源：工作区字节含 CR 的被跟踪 `*.py`，其 git `text` 属性须为 "
            "`unset`（显式 `-text`）——否则 `*.py text eol=lf` 会在一次字节完全不变的重写之后制造整件"
            "假 diff，污染工作区清洁读数；反向（不含 CR 的件带 `-text`）不判")

    问题, 建议, 明细 = [], [], []

    try:
        出 = subprocess.run([GIT, "ls-files", "*.py"], cwd=ZHC, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120)
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
        跟踪 = [x for x in 出.stdout.decode("utf-8", "ignore").split("\n") if x.strip()]
    except Exception as 异:
        记("C24", 条款, "WARN", "git 不可用，被跟踪 .py 清单与属性均无从现取",
           f"{type(异).__name__}: {异}（本项不判 FAIL，避免无 git 环境被误判为架构漂移）")
        return
    if not 跟踪:
        记("C24", 条款, "FAIL", "`git ls-files '*.py'` 返回空",
           "无被跟踪件则本项无从判，等同放行；须确认是否在仓库根运行")
        return

    含CR = []
    for rel in 跟踪:
        路 = os.path.join(ZHC, *rel.split("/"))
        try:
            原 = io.open(路, "rb").read()
        except OSError as 异:
            问题.append(f"{rel} 读取失败：{异}")
            continue
        if 原.count(b"\r"):
            含CR.append(rel)

    if not 含CR:
        记("C24", 条款, "PASS", f"被跟踪 .py {len(跟踪)} 件，无一含 CR；本项无需豁免即可成立",
           "全仓 .py 已无 CR，`*.py text eol=lf` 与字节一致，无假 M 通道")
        return

    try:
        出 = subprocess.run([GIT, "check-attr", "text", "--stdin"], cwd=ZHC,
                            input="\n".join(含CR).encode("utf-8"),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
    except Exception as 异:
        记("C24", 条款, "WARN", "git check-attr 不可用，含 CR 件的 text 属性无从现取",
           f"{type(异).__name__}: {异}")
        return

    属性 = {}
    for 行 in 出.stdout.decode("utf-8", "ignore").splitlines():
        段 = 行.rsplit(": ", 2)
        if len(段) == 3:
            属性[段[0]] = 段[2]

    未配 = [rel for rel in 含CR if 属性.get(rel) != "unset"]
    for rel in 未配:
        问题.append(f"{rel} 含 CR 却未登记 `-text`（现 text={属性.get(rel, '缺读数')}）："
                    f"该件任何一次字节不变的重写都会变成整件假 diff，"
                    f"须在 `.gitattributes` 显式加「{rel} -text」，只加属性、不动字节")

    缺读 = [rel for rel in 含CR if rel not in 属性]
    if 缺读:
        建议.append(f"{len(缺读)} 件未取得 text 属性读数（git 版本或路径转义差异）："
                    + "、".join(缺读[:5]) + ("…" if len(缺读) > 5 else ""))

    摘要 = (f"被跟踪 .py {len(跟踪)} 件；含 CR {len(含CR)} 件，其中已登记 -text "
            f"{len(含CR) - len(未配)} 件、未登记 {len(未配)} 件")
    记("C24", 条款, "FAIL" if 问题 else ("WARN" if 建议 else "PASS"), 摘要,
       "；".join(问题) if 问题 else ("；".join(建议) if 建议 else
                                     "；".join(f"{rel}: text={属性.get(rel)}" for rel in 含CR[:8])
                                     + ("…" if len(含CR) > 8 else "")))


# ---------------------------------------------------------------- C25 分发副本编码同源
def c25():
    """C23 判的是「这件自己带了什么字节」，本项判的是「同一逻辑件的两个副本还站不站在同一条
    口径上」——两者不重叠：前者逐件看自身 BOM / CR，后者看「分发副本 ↔ 仓根主件」这对路径的
    读数是否同步。

    为什么需要这一项（39.44.28 遗留项二）：`知识库/知识库.py` 是主件，`分发/skill/laomeng-zhc/
    scripts/知识库/知识库.py` 与 `分发/skill/laomeng-zhc-agent/scripts/知识库/知识库.py` 是它的
    两份分发副本，三者当前字节完全相同（BOM=False、CR=302），在台账 `py编码_存量豁免.json`
    里各占一条「分发副本」类记录。只要将来某一轮把主件清成纯 LF 并注销主件那一条，而副本没
    跟着清，副本就在台账里孤悬——C23 只认「清单内的件不许劣化」，它不会因为主件已经干净就
    要求副本跟进，孤条于是可以长期存在而不触发任何 FAIL。本项即为此而设。

    判据强度刻意只到「编码读数」而非「字节」，两条理由：
    ① 全仓 `分发/.../scripts/` 下与仓根同名的主件副本共 32 对，其中 16 对字节完全相同
       （`分发/skill` 整树），另 16 对是异版本（`clawhub` / `skillhub` / `skillhub_cn` 下的
       `zhc.py` 与 `桥/zhc_bridge.py`，有意发不同的内核版本）。若强判字节相同，等于把发布
       节奏判成架构漂移；而 BOM / CR 是全仓统一的编码口径，跨版本也该一致；
    ② 只判「仓根存在同 rel 主件」的副本。`scripts/zhc_lsp.py`、`scripts/mcp/zhc_mcp_server.py`
       的主件在 `编辑器/zhc-lsp/`、`智能/` 而不在仓根，路径规则推不出来，硬判就得写死清单，
       那是把结论抄进代码。这类副本本项显式不判，并计入摘要的「无根对应件」。

    与 C01 的分工：C01 域外说明里写的是「副本对源件的漂移由打包门禁按 SHA 逐件核对」，那是
    出包那一刻的字节核对；本项管的是编码口径在仓内长期同源——C01 不兜这一层，打包门禁也不
    管台账孤条。真值读工作区字节；git 不可用记 WARN 不记 FAIL；不写死任何文件名与件数。
    """
    条款 = ("分发副本与主件编码同源：`分发/<渠道>/<skill>/scripts/<rel>` 下被跟踪的 `.py`，"
            "若仓根存在同 `<rel>` 的 `.py`，两侧 BOM 与 CR 读数须一致——主件清账而副本不跟，"
            "C23 的「改善须清账」会把副本留成孤条；异版本副本不判字节，只判编码口径")

    问题, 建议, 分歧, 明细 = [], [], [], []

    try:
        出 = subprocess.run([GIT, "ls-files", "*.py"], cwd=ZHC, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120)
        if 出.returncode != 0:
            raise OSError(出.stderr.decode("utf-8", "ignore")[:120])
        跟踪 = [x for x in 出.stdout.decode("utf-8", "ignore").split("\n") if x.strip()]
    except Exception as 异:
        记("C25", 条款, "WARN", "git 不可用，分发副本与仓根主件的路径清单无从现取",
           f"{type(异).__name__}: {异}（本项不判 FAIL，避免无 git 环境被误判为架构漂移）")
        return
    if not 跟踪:
        记("C25", 条款, "FAIL", "`git ls-files '*.py'` 返回空",
           "无被跟踪件则本项无从判，等同放行；须确认是否在仓库根运行")
        return

    跟踪集 = set(跟踪)
    配对, 无根 = [], []
    for rel in 跟踪:
        if not rel.startswith("分发/") or "/scripts/" not in rel:
            continue
        主 = rel.split("/scripts/", 1)[1]
        if 主 in 跟踪集 and not 主.startswith("分发/"):
            配对.append((rel, 主))
        else:
            无根.append(rel)

    if not 配对:
        记("C25", 条款, "WARN", "未找到任何「分发副本 ↔ 仓根主件」配对",
           "分发树的 `scripts/` 层级或仓根主件布局可能已变，本项口径失效，须复核路径规则")
        return

    def 读数(rel):
        路 = os.path.join(ZHC, *rel.split("/"))
        原 = io.open(路, "rb").read()
        return (原.startswith(b"\xef\xbb\xbf"), 原.count(b"\r"), 原)

    同字节 = 0
    for 副, 主 in 配对:
        try:
            副读, 主读 = 读数(副), 读数(主)
        except OSError as 异:
            问题.append(f"{副} ↔ {主} 读取失败：{异}")
            continue
        if 副读[2] == 主读[2]:
            同字节 += 1
        if (副读[0], 副读[1]) != (主读[0], 主读[1]):
            分歧.append(f"{副}（BOM={副读[0]}、CR={副读[1]}）与主件 {主}（BOM={主读[0]}、"
                        f"CR={主读[1]}）编码口径分歧：同一逻辑件两侧不得一边已清成纯 LF、"
                        f"一边仍留存量，须让副本跟随主件同批清理并在台账同批清账")
        else:
            明细.append(f"{副} = {主}（BOM={主读[0]}、CR={主读[1]}"
                        + ("，同字节" if 副读[2] == 主读[2] else "，异版本") + "）")

    摘要 = (f"分发副本 ↔ 仓根主件 {len(配对)} 对（字节相同 {同字节} 对、异版本 "
            f"{len(配对) - 同字节} 对），BOM/CR 读数一致 {len(配对) - len(分歧)} 对、"
            f"分歧 {len(分歧)} 对；无根对应件 {len(无根)} 件不判")
    记("C25", 条款, "FAIL" if (问题 or 分歧) else ("WARN" if 建议 else "PASS"), 摘要,
       "；".join(问题 + 分歧) if (问题 or 分歧)
       else ("；".join(建议) if 建议 else
             ("；".join(明细[:6]) + ("…" if len(明细) > 6 else ""))))


def c26():
    """留档分支台账清单 ≡ 裸库实物：把「留档只在裸库里有」改成「清单入库、可离线重建」。

    设此项的由来（2026-12-12）：39.44.29 收口后，备份裸库 `pre-squash/` 下 10 个新分支里有 9 个
    ref 消失（loose refs 只剩 `refs/heads/main`、packed-refs 停在 12-11 10:29），而 C18 只会报
    「反向需留档 11 节、缺 9」——它说得出「少了几个」，说不出「少的是哪几个、原本指向哪个提交、
    怎么复原」。当时只能靠 `git fsck --unreachable` 从悬空对象里按 subject 逐个比对捞回来，
    恢复凭据是「悬空对象还没被 gc 吃掉」这一运气，不是制度。

    故把留档台账从「裸库独有」改成「库内清单 + 裸库实物」双份：
      ① 清单 `方案/基线数据/留档台账.json` 登记 分支名 → tip sha，入库随版本走、克隆即带；
      ② 裸库 ref 一旦丢失，按清单逐条 `update-ref` 即可复原，不必再赌悬空对象还在；
      ③ 两者分叉即判：清单有而裸库无（ref 丢失）判 FAIL 并附现成的恢复命令；裸库有而清单无
         （新留档尚未补登）只判 WARN——判 FAIL 会让「推新留档」那一次推送被本项自己拦死（自锁）。

    边界：裸库不在本机（CI、新克隆）时本项照跑，只判清单口径与说明.md 同源、不判实物。这正是
    C18 的盲区——C18 依赖裸库，离开本机只能降 WARN；清单在库里，任何时候都能核。
    """
    条款 = ("留档分支台账清单 ≡ 裸库实物：`方案/基线数据/留档台账.json` 逐个登记 `pre-squash/` "
            "分支的 tip sha，作为裸库 refs 丢失后的离线重建凭据；清单键须合 `39.44.<序号>[字母][-序号]` "
            "口径、sha 为 40 位小写十六进制且互不重复、每个版本须在 `分发/说明.md` 有版本小节标题；"
            "裸库在本机时与实物双向核对：清单有而裸库无（ref 丢失）判 FAIL 并给出 `update-ref` 恢复命令，"
            "裸库有而清单无（新留档未补登）判 WARN")
    台账文件 = os.path.join(基线目录, "留档台账.json")
    if not os.path.isfile(台账文件):
        记("C26", 条款, "FAIL",
          "方案/基线数据/留档台账.json 缺失（留档只剩裸库一份，ref 一丢就无从复原）",
          "本清单是库内唯一的重建凭据，缺失等同于没有台账")
        return
    try:
        册 = json.load(io.open(台账文件, encoding="utf-8"))
    except Exception as 错:
        记("C26", 条款, "FAIL", "留档台账.json 无法解析为 JSON", str(错)[:300])
        return
    条目 = 册.get("分支") if isinstance(册, dict) else None
    if not isinstance(条目, dict) or not 条目:
        记("C26", 条款, "FAIL", "留档台账.json 无可用的「分支」映射",
          '期望形态 {"分支": {"39.44.29": "<40 位 sha>"}}，实得 ' + str(type(条目).__name__))
        return

    def 基准(名):
        命 = re.match(r"(39\.44\.\d+)", str(名))
        return 命.group(1) if 命 else ""

    问题, 摘要 = [], []
    版式 = re.compile(r"39\.44\.\d+[a-z]?(?:-\d+)?")
    坏键 = sorted(k for k in 条目 if not 版式.fullmatch(str(k)))
    if 坏键:
        问题.append("台账键不合口径（应为 39.44.<序号>[字母][-序号]）：" + "、".join(坏键))
    坏值 = sorted(k for k, v in 条目.items()
                if not (isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40}", v)))
    if 坏值:
        问题.append("台账 sha 非 40 位小写十六进制：" + "、".join(坏值))
    合法 = {str(k): v for k, v in 条目.items()
            if str(k) not in 坏键 and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40}", v)}

    反查 = {}
    for 键, 值 in 合法.items():
        反查.setdefault(值, []).append(键)
    for 值, 键组 in sorted(反查.items()):
        if len(键组) > 1:
            问题.append("台账内多个分支登记同一提交（重复留档）：" + "、".join(sorted(键组))
                      + " → " + 值[:8])

    说明 = os.path.join(ZHC, "分发", "说明.md")
    标题基准, 缺登 = set(), []
    if not os.path.isfile(说明):
        问题.append("分发/说明.md 缺失，台账分支的版本无登记处")
    else:
        文 = io.open(说明, encoding="utf-8").read()
        for 行 in re.findall(r"^#{2,6}\s.*$", 文, re.M):
            标题基准.update(re.findall(r"39\.44\.\d+", 行))
        缺登 = sorted(k for k in 合法 if 基准(k) not in 标题基准)
        for 键 in 缺登:
            问题.append("台账分支 " + 键 + " 在说明.md 无对应版本小节标题"
                      "（分支登记在案却查不到它的版本记录）")

    镜像 = (os.environ.get("ZHC_MIRROR")
          or os.path.join(os.path.dirname(ZHC), os.path.basename(ZHC) + "-mirror.git"))
    未登 = []
    if os.path.isdir(镜像):
        完成 = subprocess.run([GIT, "--git-dir", 镜像, "for-each-ref",
                             "--format=%(refname:short) %(objectname)", "refs/heads/pre-squash"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if 完成.returncode != 0:
            摘要.append("备份裸库存在但不可读（git for-each-ref 非零退出），本项降级为只核清单口径")
        else:
            实物 = {}
            for 行 in 完成.stdout.strip().splitlines():
                段 = 行.split()
                if len(段) == 2 and "pre-squash/" in 段[0]:
                    实物[段[0].split("pre-squash/", 1)[1]] = 段[1]
            丢失 = sorted(set(合法) - set(实物))
            挪动 = sorted(k for k in set(合法) & set(实物) if 合法[k] != 实物[k])
            未登 = sorted(set(实物) - set(合法))
            if 丢失:
                命令 = "；".join("git --git-dir " + 镜像 + " update-ref refs/heads/pre-squash/"
                                + k + " " + 合法[k] for k in 丢失[:3])
                问题.append("台账在案而裸库已无此 ref（留档丢失，squash 后该版历史不可回溯）："
                          + "、".join(丢失) + "；按台账复原：" + 命令
                          + ("；其余同理" if len(丢失) > 3 else ""))
            if 挪动:
                问题.append("留档分支 tip 与台账不符（分支被挪动或改写，台账证据失真）：" + "、".join(挪动))
            摘要.append("裸库实物 " + str(len(实物)) + " 个 / 台账在案 " + str(len(合法)) + " 个")
    else:
        摘要.append("备份裸库不在本机，只核清单口径与说明.md 同源（C18 在此只能降 WARN，本项照判）")

    摘要.insert(0, "说明.md 版本标题基准 " + str(len(标题基准)) + " 个 / 缺登记 "
                + str(len(缺登)) + " 个")
    if 未登:
        摘要.append("裸库有台账未登记 " + str(len(未登)) + " 个（" + "、".join(未登)
                  + "），下次 docs 提交补登")
    判定 = "FAIL" if 问题 else ("WARN" if 未登 else "PASS")
    记("C26", 条款, 判定, "；".join(摘要), "；".join(问题))


# ------------------------------------------- C27 受控文件工作区在场 ≡ HEAD 树
def c27():
    """受控文件在工作区「无声消失」时，任何只读文件的动作都看不出来——本项封这个空档。

    设此项的由来（2026-12-12，第四次记录）：本轮开工时 `方案/` 下 2007 个受控文件集体变 ` D`
    （`HEAD` 树完好、索引未改、磁盘上没了），而当时连跑 26 项架构自检仍全绿——受检的关键件
    恰好在场，缺的正是自检不读的那两千件。同型事件此前已有三次：39.32（钩子件消失，两道本地
    门禁静默失效）、39.40.4（2006 件，`pre-push` 因找不到 `架构自检.py` 才暴露）、39.42.4
    （`sync-origin-ref.ps1` 消失，完全无感），三次都不是人工删除，触发动作两次至今未定位。

    已有防护 `githooks/check-worktree-integrity.sh` 只在 commit / push 那一刻生效：只读文件的
    场合（架构自检、CI、开工前的现状核对、脚本调用）一次都拦不到。本项把同一判据搬进自检，
    让「工作区缺件」在任何一次自检里当场现形，而不是等下一次提交才发现。

    判据双路取并：
      ① `git status --porcelain` 里 ` D`（第 1 列空格、第 2 列 D：索引未改、工作区缺失）
         —— 与钩子同口径，保证两处对「缺失」的定义不会各说一套；
      ② `git ls-tree -r HEAD` 逐件核对在场 —— 兜住 `--assume-unchanged` / `core.ignoreStat`
         一类把 ① 判哑的设置（此时 status 照报干净，文件却是真没了）。
    只判在场不判字节：字节口径归 C24 / C25，` M` / `??` 等其余形态不属本项。
    git 不可用记 WARN 不记 FAIL，理由同 C20~C26：无 git 环境不该被误判为架构漂移。
    """
    条款 = ("受控文件工作区在场：已入库文件不得在工作区无声消失——`git status --porcelain` 中不得存在 "
            "` D` 条目（索引未改、工作区缺失），且 `git ls-tree -r HEAD` 逐件须在工作区在场"
            "（兜住 `--assume-unchanged` 等把状态判哑的设置）；缺失即 FAIL 并给出恢复命令，"
            "证据须按顶层目录给出缺失分布（各目录缺失数 / 该目录受控件数），单目录缺失 ≥20 件且"
            "占缺失总量 ≥80% 时判「成批消失」并点名该子树、否则判「散落缺失」并照常 FAIL；"
            "只判在场不判字节（字节口径归 C24 / C25）；git 不可用记 WARN")
    try:
        状 = subprocess.run([GIT, "-c", "core.quotepath=false", "status", "--porcelain"],
                           cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        if 状.returncode != 0:
            raise OSError("git status EXIT=" + str(状.returncode) + "："
                          + 状.stderr.decode("utf-8", "ignore")[:160])
        树 = subprocess.run([GIT, "ls-tree", "-r", "-z", "--name-only", "HEAD"],
                           cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        if 树.returncode != 0:
            raise OSError("git ls-tree EXIT=" + str(树.returncode) + "："
                          + 树.stderr.decode("utf-8", "ignore")[:160])
    except Exception as 异:
        记("C27", 条款, "WARN", "git 不可用，受控文件在工作区的在场率无从现取",
          type(异).__name__ + "：" + str(异)[:200] + "（无 git 环境不该被误判为架构漂移）")
        return

    全 = [x for x in 树.stdout.decode("utf-8", "ignore").split("\0") if x]
    if not 全:
        记("C27", 条款, "FAIL", "`git ls-tree -r HEAD` 返回空",
          "`HEAD` 树无法枚举则本项无从判、等同放行；须确认是否在仓库根运行、`HEAD` 是否有效")
        return
    状缺 = [行[3:] for 行 in 状.stdout.decode("utf-8", "ignore").splitlines()
            if 行.startswith(" D ")]
    树缺 = [rel for rel in 全 if not os.path.lexists(os.path.join(ZHC, *rel.split("/")))]
    缺失 = sorted(set(状缺) | set(树缺))

    # 顶层目录读数：在「缺了多少件」之外补一个「缺在哪、是不是整棵子树没了」的维度。
    # 39.44.33 那次 2008 件全落在 `方案/` 子树、其他目录 0 件，而摘要只报总数 + 前 10 件名字，
    # 光看摘要分不出「成批消失」还是「散落误删」——这两种形态的处置完全不同，故单列。
    def 顶层(rel):
        return rel.split("/")[0] if "/" in rel else "(仓库根)"

    目录全 = {}
    for rel in 全:
        目录全[顶层(rel)] = 目录全.get(顶层(rel), 0) + 1

    if 缺失:
        目录缺 = {}
        for rel in 缺失:
            目录缺[顶层(rel)] = 目录缺.get(顶层(rel), 0) + 1
        分布 = sorted(目录缺.items(), key=lambda kv: (-kv[1], kv[0]))
        分布文 = "；".join(
            k + " " + str(v) + "/" + str(目录全.get(k, v)) + " 件（占该目录 "
            + "%.1f" % (v * 100.0 / 目录全[k] if 目录全.get(k) else 100.0) + "%，占缺失 "
            + "%.1f" % (v * 100.0 / len(缺失)) + "%）"
            for k, v in 分布[:8])
        if len(分布) > 8:
            分布文 += "；另有 " + str(len(分布) - 8) + " 个顶层目录各缺少量"
        成批 = [k for k, v in 分布 if v >= 20 and v * 5 >= len(缺失) * 4]
        形态 = ("成批消失：缺失集中在 " + "、".join(成批) + " 内，与 39.32 / 39.40.4 / 39.42.4 / "
                "39.44.33 四次的共同形态一致（均非人工删除）" if 成批
                else "散落缺失：无单目录 ≥20 件且占缺失 ≥80% 的集中形态，按零星缺失处理")
        示例 = []
        for k, _ in 分布:
            示例.extend([r for r in 缺失 if 顶层(r) == k][:3])
            if len(示例) >= 10:
                break
        示例 = 示例[:10]
        记("C27", 条款, "FAIL",
          "`HEAD` 受控 " + str(len(全)) + " 件，工作区缺失 " + str(len(缺失)) + " 件（status 报 ` D` "
          + str(len(状缺)) + " 件、ls-tree 逐件核缺 " + str(len(树缺)) + " 件）；" + 形态,
          "缺失分布（顶层目录 缺失/受控）：" + 分布文
          + "；缺失件示例（每目录至多 3 件：" + "、".join(示例)
          + ("…" if len(缺失) > len(示例) else "") + "）；恢复：git restore --worktree -- ."
          "（或旧写法 git checkout -- .）；禁止 git add / checkout -f / 重建索引——这类消失已四次发生"
          "且都不是人工删除，缺文件不会让 commit / push 报错，只会让门禁静默失效；"
          "要定位「哪一步动作让它消失」用 方案/工具/工作区在场快照.py record 与 diff")
        return
    记("C27", 条款, "PASS",
      "`HEAD` 受控 " + str(len(全)) + " 件全部在工作区在场（分属 " + str(len(目录全))
      + " 个顶层目录）；` D` 0 件、ls-tree 逐件核缺 0 件",
      "与 githooks/check-worktree-integrity.sh 同口径（缺失形态均为 ` D`），但本项在每次自检与 CI "
      "上都判，不依赖 commit / push 触发；字节口径不归本项（C24 判行尾属性、C25 判副本与主件）")


# ------------------------------------------- C28 本地引用在场 ≡ 远端实物
def c28():
    """引用「无声消失」和文件「无声消失」是同一种病，只是这次丢的是 `.git` 里的 ref。

    设此项的由来（2026-12-12，第五次记录的同型事件，首次落在引用层）：39.44.31 收口时
    `git rev-parse origin/main` 报 `fatal: Needed a single revision`，再看
    `git for-each-ref refs/remotes/` 只剩 `backup/*`——`refs/remotes/origin/` 下的跟踪引用
    整体没了，而此前每一次 fetch 都成功过。`git fetch origin` 一次即复原，说明远端与对象都在，
    丢的只是本地这几行 ref 记录。

    危害在于它**不报错**：此后 `git status` 照报「基于 origin/main，但 upstream 已消失」，
    `git log --oneline origin/main..HEAD` 之类比对静默变成空结果，收口时「三方对齐」这句
    话变成一句无人能证的断言——C27 管工作区文件、C26 管裸库分支，都不管本地这几个锚点。

    判据：
      ① `refs/heads/<主干>`、`refs/remotes/origin/<主干>`、`refs/remotes/backup/<主干>`
         三个引用须存在（主干默认 `main`，可用环境变量 `ZHC_TRUNK` 覆盖）；
      ② 主干不得落后于 `origin/<主干>`：`origin/<主干>` 须等于主干或是主干的祖先
         （本地领先未推属正常，不判；远端有本地没有的提交才判 FAIL，此时须先 fetch + merge）；
      ③ 已配置 `remote.origin.url` 而 `origin/<主干>` 缺失判 FAIL 并给显式 refspec
         `git fetch origin +refs/heads/<主干>:refs/remotes/origin/<主干>`——普通 `git fetch origin`
         在引用被 `--prune` 整片清空后不保证重建（39.44.40 实测，见收口速查 6.8）；
         `remote.backup.url` 指向本机且目录存在时同理给 `git fetch backup`，指向别处或不可达
         则降 WARN（网络类问题不该阻断提交）；
      ④ git 不可用记 WARN 不记 FAIL，理由同 C20~C27。
    """
    条款 = ("本地引用在场：`refs/heads/<主干>`、`refs/remotes/origin/<主干>`、`refs/remotes/backup/<主干>` "
            "三个引用须存在且主干不落后于 `origin/<主干>`（远端须等于主干或为其祖先，本地领先未推不判）；"
            "已配置远端而跟踪引用缺失判 FAIL 并给显式 refspec 恢复命令（普通 fetch 在引用被 prune 清空后"
            "不保证重建），备份远端不在本机降 WARN；git 不可用记 WARN")
    主干名 = os.environ.get("ZHC_TRUNK", "main")

    def 取引(引用):
        r = subprocess.run([GIT, "rev-parse", "--verify", "--quiet", 引用],
                           cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return r.stdout.decode("utf-8", "ignore").strip() if r.returncode == 0 else ""

    def 取配(键):
        r = subprocess.run([GIT, "config", "--get", 键],
                           cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return r.stdout.decode("utf-8", "ignore").strip() if r.returncode == 0 else ""

    def 是祖先(早, 晚):
        r = subprocess.run([GIT, "merge-base", "--is-ancestor", 早, 晚],
                           cwd=ZHC, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return r.returncode == 0

    try:
        主干 = 取引("refs/heads/" + 主干名)
        源引 = 取引("refs/remotes/origin/" + 主干名)
        备引 = 取引("refs/remotes/backup/" + 主干名)
        源址 = 取配("remote.origin.url")
        备址 = 取配("remote.backup.url")
    except Exception as 异:
        记("C28", 条款, "WARN", "git 不可用，本地引用在场率无从现取",
          type(异).__name__ + "：" + str(异)[:200] + "（无 git 环境不该被误判为架构漂移）")
        return

    if not 主干:
        记("C28", 条款, "FAIL", "本地主干引用 `refs/heads/" + 主干名 + "` 不存在",
          "分支名不符（可用 ZHC_TRUNK 指定）或提取失败；主干引用是收口比对的原点，缺了后面几项都无从判")
        return

    问题 = []
    事实 = []
    降级 = []
    事实.append("主干 " + 主干名 + " " + 主干[:7])

    if 源引:
        事实.append("origin " + 源引[:7])
        if 源引 != 主干 and not 是祖先(源引, 主干):
            问题.append("主干落后或分叉于 origin/" + 主干名 + "（远端有本地没有的提交），"
                        "须 git fetch origin 后 git merge --ff-only origin/" + 主干名)
    else:
        if 源址:
            问题.append("`refs/remotes/origin/" + 主干名 + "` 缺失（远端 " + 源址[:60]
                        + " 已配置）；恢复：git fetch origin +refs/heads/" + 主干名
                        + ":refs/remotes/origin/" + 主干名
                        + "（普通 fetch 在引用被 prune 整片清空后不保证重建，见收口速查 6.8）")
        else:
            事实.append("origin 未配置")

    if 备引:
        事实.append("backup " + 备引[:7])
    else:
        if 备址:
            本地备 = os.path.isdir(备址) if not (备址.startswith("http") or 备址.startswith("git@")) else False
            if 本地备:
                问题.append("`refs/remotes/backup/" + 主干名 + "` 缺失（本机裸库 " + 备址
                            + " 在场）；恢复：git fetch backup")
            else:
                降级.append("备份远端 " + 备址[:50] + " 非本机路径或不可达，backup 跟踪引用缺失只记 WARN")
        else:
            事实.append("backup 未配置")

    if 问题:
        记("C28", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题)
          + "；引用无声消失不会让任何 git 命令报错，只会让「三方对齐」这类比对静默变空")
        return
    if 降级:
        记("C28", 条款, "WARN", "；".join(事实), "；".join(降级))
        return
    记("C28", 条款, "PASS", "；".join(事实) + " 三个引用齐备且主干不落后于 origin",
      "与 C26（裸库 pre-squash 分支 ≡ 台账）、C27（工作区文件 ≡ HEAD 树）同属「实物在场」一族，"
      "差别只在被核对象：本项核 `.git` 里的引用锚点")

# ------------------------------------------- C29 在场快照钩子在位且 fail-open
def c29():
    """「文件在工作区无声成批消失」已发生五次，每次现场都只剩结果、没有过程。

    39.44.34 那次的窗口已被两条前后快照夹住：fetch --prune 之后缺失 0，`git switch main`
    之后 2009 件全失（全落 `方案/`，且该目录 CreationTime 与其他顶层目录不同，判为整目录被删后
    由 restore 重建）。可 E1 受控实验（main <-> feat 来回切两次）复现不出来，说明还缺前置条件 ——
    事后反推只能到「大概是切换」，钉不到秒级，更钉不到具体子命令。

    根因一天不定，「事后查得清是哪一步干的」就必须先到位：post-checkout / post-merge 在每次
    检出、合并之后无条件落一条在场快照，下次消失时 diff 相邻两条即知。本项核这两件钩子
    自身四个不能失真的点：
      a) 真调 方案/工具/工作区在场快照.py record —— 换工具、或只留说明不真调，快照就没有了；
      b) 从仓库根执行（git rev-parse --show-toplevel）—— 子目录里检出时相对路径错位，
         快照会落到别处的 temp 下，等于没落；
      c) fail-open —— 快照是取证手段不是门禁：python 缺失、工具缺失、写盘失败都不许阻断
         检出与合并，故须兜底 exit 0 且不得出现非零退出；
      d) 备注标记互异（hook:post-checkout / hook:post-merge）—— 否则快照里分不清是检出
         还是合并留下的，物证价值减半。

    与 C16 的分工：C16 只核九件在位与门禁语义，不判这两件的取证口径；本项专判取证口径。
    两件钩子若被削成「只打印不落盘」，C16 照样 PASS（文件在、hooksPath 对），只有本项会红。
    """
    条款 = ("在场快照钩子在位：`githooks/post-checkout` 与 `githooks/post-merge` 两件齐备、"
            "均真调 `方案/工具/工作区在场快照.py record`、均从仓库根执行（`git rev-parse --show-toplevel`）、"
            "均 fail-open（兜底 `exit 0` 且无任何非零退出，绝不阻断检出与合并）、"
            "备注标记以 `hook:` 开头且两件互异、均带 `:late` 延后二次采样（0 秒那条永远落在故障窗口之前，"
            "窗口内的实况只有延迟采样看得见）、均 `export GIT_OPTIONAL_LOCKS=0`（钩子期 git 主进程正在收尾索引，"
            "快照内任何 git 子命令都不得抢 `.git/index.lock`，否则留下 0 字节残留锁让后续 git 命令无声失败）")
    钩 = os.path.join(ZHC, "githooks")
    工具 = os.path.join(ZHC, "方案", "工具", "工作区在场快照.py")
    件 = ("post-checkout", "post-merge")
    缺件 = [n for n in 件 if not os.path.isfile(os.path.join(钩, n))]
    if 缺件:
        记("C29", 条款, "FAIL", "在场快照钩子缺失：" + "、".join(缺件),
          "这两件是「工作区无声成批消失」唯一的过程物证来源；缺一件即该动作类型的发生时刻不再有快照，"
          "下次消失又只能看结果")
        return
    if not os.path.isfile(工具):
        记("C29", 条款, "FAIL", "快照工具缺失：" + 工具,
          "钩子在位而工具不在，等于每次检出都空跑一遍；工具受 HEAD 控制，恢复用 git restore --worktree -- .")
        return
    问题 = []
    事实 = []
    for n in 件:
        文 = io.open(os.path.join(钩, n), encoding="utf-8", errors="replace").read()
        if "工作区在场快照.py" not in 文:
            问题.append(n + " 未调用 方案/工具/工作区在场快照.py")
        if not re.search(r"\brecord\b", 文):
            问题.append(n + " 未传 record 子命令（diff / list 只读旧数据，不落快照）")
        if "rev-parse --show-toplevel" not in 文:
            问题.append(n + " 未从仓库根执行：子目录里检出时相对路径错位，快照会落到别处")
        if not re.search(r"(?m)^\s*exit\s+0\s*$", 文):
            问题.append(n + " 缺兜底 exit 0：快照失败会连带阻断检出/合并（快照是取证手段，不是门禁）")
        if re.search(r"(?m)^\s*exit\s+[1-9]", 文):
            问题.append(n + " 存在非零退出：违反 fail-open 约定")
        if ("hook:" + n) not in 文:
            问题.append(n + " 备注未带 `hook:" + n + "`：快照里分不清是检出还是合并留下的")
        if ":late" not in 文:
            问题.append(n + " 缺 `:late` 延后二次采样：0 秒那条永远采在故障窗口之前，"
                      "窗口内的实况只有延迟采样才看得见（post-checkout 实测：0 秒记「缺失 0 件」，"
                      "而批删之后的写回发生在钩子返回之后）")
        if "GIT_OPTIONAL_LOCKS=0" not in 文:
            问题.append(n + " 未 `export GIT_OPTIONAL_LOCKS=0`：钩子期 git 主进程正在收尾索引，"
                      "快照里的 `git status` 会去刷新索引、抢 `.git/index.lock`，留下 0 字节残留锁，"
                      "下一次 add / commit / switch 无声失败（实测复现过）")
        事实.append(n + " " + str(len(文.encode("utf-8"))) + " 字节")
    if 问题:
        记("C29", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题))
        return
    记("C29", 条款, "PASS",
      "；".join(事实) + " 两件均调快照 record 且 fail-open，备注标记互异",
      "与 C27（工作区文件 ≡ HEAD 树）同属「实物在场」一族：C27 判「此刻在不在」，"
      "本项保证「每次检出/合并都留下时刻与形态」。第 5 次消失（39.44.34）已把窗口收窄到 "
      "git switch 一步，但受控实验复现不出 —— 根因未定之前先把取证点固化，避免第 6 次又只剩结果")


def c30():
    """门禁执行副本与入库正本同源：钩子不能只在工作区里「有一份」。

    由来（39.44.36）：E1~E8 受控实验确认本机 Git 2.47.1.windows 在「目标目录内文件集
    减少时」会整目录删除且不重建 —— 第 5 次 2009 件（整个 方案/ 被删后重建）、第 6 次
    6 件（githooks/ 被删）都是这个形状：checkout 之后 status 只剩 ` D`、rc=0、stderr 空。
    门禁因此拆成三层：C27 判「此刻受控文件在不在」，C29 判「消失时留没留证」，
    本项判「门禁自身还有没有一份删不掉的可执行副本」。

    `.git/zhc-hooks` 不参与检出，同一缺陷删不到它；正本 `githooks/` 仍入库、仍逐件可回溯，
    镜像只是执行副本，由 `githooks/install.ps1` 安装。

    判据（一律现读，不硬编码行号与措辞）：
    a) 镜像在役时九件必须逐件 SHA256 与 `githooks/` 正本相符 —— 改了正本忘了重跑
       install.ps1，在役执行的是旧版，门禁「说的」和「做的」是两回事，而这种漂移
       不会让任何其他项变红；
    b) `core.hooksPath` 已指向 `.git/zhc-hooks` 而目录不在 = 在役执行体为空，FAIL；
    c) 镜像整体缺失（CI 干净检出、换机后未安装）记 WARN 不阻断：CI 由服务端整跑可验证
       子集兜底，本地未安装态另由 C16 的干净检出分支覆盖。
    """
    条款 = ("门禁执行副本与入库正本同源：`githooks/install.ps1` 把九件安装到 `.git/zhc-hooks` 并令 "
            "`core.hooksPath` 指向该目录；镜像在役时九件逐件 SHA256 ≡ `githooks/` 正本，缺件或字节漂移一律 FAIL；"
            "镜像整体缺失（干净检出态）记 WARN 并提示安装命令")
    钩 = os.path.join(ZHC, "githooks")
    镜像 = os.path.join(ZHC, ".git", "zhc-hooks")
    必件 = ("pre-commit", "pre-push", "commit-msg", "check-git-version.sh",
            "check-worktree-integrity.sh", "install.ps1", "sync-origin-ref.ps1",
            "post-checkout", "post-merge")
    安装路径 = os.path.join(钩, "install.ps1")
    安装文 = (io.open(安装路径, encoding="utf-8", errors="replace").read()
              if os.path.isfile(安装路径) else "")
    由安装脚本承载 = (".git/zhc-hooks" in 安装文)

    配置 = os.path.join(ZHC, ".git", "config")
    在役 = None  # None = 未安装口径
    if os.path.isfile(配置):
        配置文 = io.open(配置, encoding="utf-8", errors="replace").read()
        m_钩 = re.search(r"^\s*hooksPath\s*=\s*(\S+)\s*$", 配置文, re.M)
        if m_钩 is not None:
            在役 = m_钩.group(1)

    if not os.path.isdir(镜像):
        if 在役 == ".git/zhc-hooks":
            记("C30", 条款, "FAIL", "core.hooksPath 指向 .git/zhc-hooks，但该目录不存在",
              "在役执行体为空：所有钩子都不会被调用，门禁静默失效。"
              "修复：powershell -ExecutionPolicy Bypass -File githooks/install.ps1")
            return
        记("C30", 条款, "WARN",
          "镜像未安装（干净检出态 / 换机后未安装）；core.hooksPath = " + (在役 or "未设置"),
          "本项未阻断：CI 由服务端整跑可验证子集兜底。本地要装门禁镜像："
          "powershell -ExecutionPolicy Bypass -File githooks/install.ps1")
        return

    缺件 = [n for n in 必件 if not os.path.isfile(os.path.join(镜像, n))]
    漂移 = []
    for n in 必件:
        a = os.path.join(钩, n)
        b = os.path.join(镜像, n)
        if not os.path.isfile(a) or not os.path.isfile(b):
            continue
        ha = hashlib.sha256(io.open(a, "rb").read()).hexdigest()
        hb = hashlib.sha256(io.open(b, "rb").read()).hexdigest()
        if ha != hb:
            漂移.append(n)
    问题 = []
    if 缺件:
        问题.append("镜像缺件：" + "、".join(缺件))
    if 漂移:
        问题.append("镜像与正本字节不一致：" + "、".join(漂移) + "（改了正本未重跑 install.ps1）")
    if not 由安装脚本承载:
        问题.append("install.ps1 未承载镜像安装（.git/zhc-hooks 不是它的产物，换机即丢）")
    if 问题:
        记("C30", 条款, "FAIL",
          "镜像在位 %d/%d 件 / 漂移 %d 件" % (len(必件) - len(缺件), len(必件), len(漂移)),
          "；".join(问题) + "。修复：powershell -ExecutionPolicy Bypass -File githooks/install.ps1")
        return
    记("C30", 条款, "PASS",
      "镜像 .git/zhc-hooks %d 件逐件 SHA256 ≡ githooks/ 正本；core.hooksPath = %s"
      % (len(必件), 在役 or "未设置"),
      "与 C27（此刻在不在）、C29（消失时留没留证）同属「实物在场」一族：本项守的是"
      "「门禁自身删不掉的那一份」。第 6 次消失后判据已从 switch/pull 换成「目标目录内文件集减少」，"
      "而 .git/ 不在检出范围，镜像正是该判据的对策")

# ------------------------------------------- C31 钩子运行期自足（镜像不依赖正本）
def c31():
    """C30 管住了「镜像 ≡ 正本」，没管「镜像能不能独立跑」。

    九件逐件 SHA256 同源只说明 .git/zhc-hooks 与 githooks/ 字节一致；而 pre-commit /
    pre-push 里的 source 原先写死 `$root/githooks/...` —— 那是「按仓库根拼正本路径」，
    不是「按钩子自己的位置找同目录件」。这个差别只在正本缺失那一刻显形：
    39.44.36 实测 T6 把 githooks/ 整体删掉后 `bash .git/zhc-hooks/pre-commit` rc=1，
    err 报 `D:/DevEnv/zhc/githooks/check-git-version.sh: No such file or directory`。
    挡住是对的（宁挡不放行），但拒绝理由是「缺件」而非「不合规」：门禁本体还在镜像里，
    却因为去正本取共用件而整体停摆。判据没错，错的是取件路径。

    判据：
    a) 两钩子须以钩子自身目录（`dirname "$0"`）定位共用件，落成 hook_dir=；
    b) 两处 source（check-git-version.sh / check-worktree-integrity.sh）须走 `$hook_dir/...`；
    c) 须保留 `hook_dir="$root/githooks"` 回退：正本直跑态（旧 hooksPath=githooks）与
       镜像缺共用件时兜底，两态都成立；
    d) 镜像在场时实测两共用件确在镜像目录内 —— 自足前提是「镜像里真有这两件」。

    边界：不判共用件内部语义（C16 判）、不判镜像与正本同源（C30 判）、不真跑钩子
    （真跑需要一次可提交的改动，代价过高，静态判据已足以卡住回退）。
    """
    条款 = ("钩子运行期自足：`pre-commit` / `pre-push` 须以钩子自身目录（`dirname \"$0\"`）定位 "
            "`check-git-version.sh` / `check-worktree-integrity.sh` 并保留 `$root/githooks` 回退；"
            "镜像在场时两件须随镜像安装 —— 否则正本 `githooks/` 一旦缺失，镜像里的门禁整体停摆")
    钩 = os.path.join(ZHC, "githooks")
    问题 = []
    细节 = {}
    for f in ("pre-commit", "pre-push"):
        p = os.path.join(钩, f)
        if not os.path.isfile(p):
            问题.append(f + " 缺失（C16 判九件齐备，本项判其取件路径）")
            continue
        文 = io.open(p, encoding="utf-8", errors="replace").read()
        细节[f] = 文
        if not re.search(r'hook_dir=\$\(\s*cd\s+"\$\(dirname\s+"\$0"\)"', 文):
            问题.append(f + " 无 `hook_dir=$(cd \"$(dirname \"$0\")\" ...)`：共用件仍按仓库根拼正本路径，"
                        "镜像态依赖 githooks/ 在场")
        for n in ("check-git-version.sh", "check-worktree-integrity.sh"):
            if not re.search(r'\.\s*"\$hook_dir/' + re.escape(n) + r'"', 文):
                问题.append(f + " 未从钩子自身目录 source " + n + "：镜像自足失效")
            if re.search(r'\.\s*"\$root/githooks/' + re.escape(n) + r'"', 文):
                问题.append(f + " 仍以 $root/githooks 单一路径 source " + n + "：正本缺失即整体停摆")
        if 'hook_dir="$root/githooks"' not in 文:
            问题.append(f + ' 缺 `hook_dir="$root/githooks"` 回退：正本直跑态 / 镜像缺件时无兜底')

    镜像 = os.path.join(ZHC, ".git", "zhc-hooks")
    if os.path.isdir(镜像):
        缺镜 = [n for n in ("check-git-version.sh", "check-worktree-integrity.sh")
                if not os.path.isfile(os.path.join(镜像, n))]
        if 缺镜:
            问题.append("镜像内缺共用件：" + "、".join(缺镜) + "（自足前提不成立，重跑 install.ps1）")
        摘要镜 = "镜像在场，共用件 " + ("齐备" if not 缺镜 else "缺") + "；"
    else:
        摘要镜 = "镜像未安装（干净检出态）；"
    摘要 = (摘要镜 + "；".join(f"{f} {len(v.encode('utf-8'))} B" for f, v in 细节.items())
            + "；取件路径 " + ("自足" if not 问题 else "存疑"))
    记("C31", 条款, "PASS" if not 问题 else "FAIL", 摘要, "；".join(问题))


def c32():
    """门禁链再稳，也架不住「git 命令根本没跑起来」被静默吞掉。

    39.44.37 收口当轮踩到：GitHub Desktop 进程反复创建 `.git/index.lock`，
    `git add` / `git commit` 遇锁即失败，但 PowerShell 重定向把输出吞掉之后，
    表现成了「钩子全绿、就是没提交」——门禁 PASS 却什么都没落地，是最难自查的一类假绿。
    锁本身不是错误（并发操作瞬间必然存在），但**滞留**的锁一定是上一轮的残骸，
    且它会让后续每一次自动化提交继续无声失败。

    判据：
    a) 扫 `.git/` 下的 `*.lock` 与 `refs/**/*.lock`、`worktrees/**/*.lock`；
    b) 锁龄 ≥ 10 分钟判 WARN（残留），证据给相对路径、字节数、锁龄（分钟）；
    c) 锁龄 < 10 分钟视为并发操作在途，记 PASS 但列出，便于对照「到底谁在用」；
    d) 无锁 PASS。

    只判 WARN 不判 FAIL：git 自身在 add/commit/fetch 期间合法持有锁，CI 并发跑多份
    自检时也会瞬时出现，判 FAIL 会把正常并发误判成故障。本项也不清锁（本脚本只读）、
    不判工作区完整性（C16 / C27 判）、不判门禁语义（C16 判）。
    """
    条款 = ("git 操作前置自检：`.git/` 下不得滞留陈旧锁文件（`*.lock` / `refs/**/*.lock` / "
            "`worktrees/**/*.lock`）；锁龄 ≥ 10 分钟判 WARN 并给出路径、字节数与锁龄——"
            "滞留锁会让 add / commit 无声失败而钩子照旧全绿")
    git目录 = os.path.join(ZHC, ".git")
    if not os.path.isdir(git目录):
        记("C32", 条款, "WARN", "`.git` 不在（干净导出态或非仓库）", "无 .git 目录，本项无从判定")
        return
    候选 = glob.glob(os.path.join(git目录, "*.lock"))
    for pat in ("refs/**/*.lock", "worktrees/**/*.lock"):
        候选.extend(glob.glob(os.path.join(git目录, pat), recursive=True))
    现在 = time.time()
    陈旧, 在途 = [], []
    for p in sorted(set(候选)):
        try:
            龄 = 现在 - os.path.getmtime(p)
            字节 = os.path.getsize(p)
        except OSError:
            continue
        条 = "%s（%d B，锁龄 %.0f 分钟）" % (
            os.path.relpath(p, ZHC).replace("\\", "/"), 字节, 龄 / 60.0)
        (陈旧 if 龄 >= 600 else 在途).append(条)
    if 陈旧:
        记("C32", 条款, "WARN",
           "陈旧锁 %d 件、在途锁 %d 件" % (len(陈旧), len(在途)),
           "；".join(陈旧) + "。滞留锁会让 `git add` / `commit` 以非零码失败且常无提示，"
           "自动化若重定向了输出就表现为「钩子通过却没提交」；确认无进程在用后移走该锁再重试")
    elif 在途:
        记("C32", 条款, "PASS",
           "锁 %d 件，锁龄均 < 10 分钟，判为并发操作在途" % len(在途),
           "；".join(在途))
    else:
        记("C32", 条款, "PASS", "`.git` 下无滞留锁文件",
           "已扫 `.git/*.lock`、`refs/**/*.lock`、`worktrees/**/*.lock`")


# ------------------------------------------- C33 缺失自愈只按清单、不冲未提交改动
def c33():
    """「补回被删文件」这一步本身，差点又变成一次数据损失。

    39.44.39 实测：heal 分支写的是整目录 `git restore --worktree -- .`，补回缺失 1 件的同时，
    把工作区里刚改好的 `githooks/post-checkout` 一并还原成了 HEAD 旧版 —— 自愈办了故障该办的事，
    却顺手抹掉未提交的工作。同理，钩子自噬那类事故里一旦有稿子在改，损失会远超故障本身。

    判据（两件钩子逐件核）：
      a) 有 heal_once，且由快照报「缺失」的分支触发，不无条件跑；
      b) 按清单执行：须出现 `git ls-files -d` 与 `xargs -0` —— 前者只取「索引有、工作区无」的条目，
         后者保证中文与空格路径不被拆词；
      c) 不得出现执行态的整目录 `git restore --worktree -- .`（注释与提示文案里提及不判）；
      d) 自愈后补一条 `:heal` 快照，事后可追溯补了什么、补完还剩几件；
      e) `ZHC_AUTOHEAL=0` 可临时关闭；f) 失败 fail-open（return 0，绝不因自愈阻断检出与合并）。
    """
    条款 = ("缺失自愈口径：`githooks/post-checkout` 与 `githooks/post-merge` 的 heal_once 仅在快照报"
            "「缺失」时触发，须按 `git ls-files -d` 清单配合 `xargs -0` 逐件 `git restore --worktree`"
            "（禁止执行态的整目录 `git restore --worktree -- .`——那会连未提交修改一起冲掉）、"
            "自愈后补一条 `:heal` 快照、`ZHC_AUTOHEAL=0` 可关、失败 fail-open")
    钩 = os.path.join(ZHC, "githooks")
    件 = ("post-checkout", "post-merge")
    缺件 = [n for n in 件 if not os.path.isfile(os.path.join(钩, n))]
    if 缺件:
        记("C33", 条款, "FAIL", "钩子缺失，无从判定：" + "、".join(缺件),
          "先补 githooks 两件（C16 / C29 亦会红）")
        return
    问题, 事实 = [], []
    for n in 件:
        文 = io.open(os.path.join(钩, n), encoding="utf-8", errors="replace").read()
        if "heal_once" not in 文:
            问题.append(n + " 无 heal_once：缺失后只能靠人工补，第 7 次仍要人手恢复")
        if not re.search(r'\*"缺失 "\*', 文):
            问题.append(n + " 未按「快照报缺失」触发自愈：无条件自愈会在正常检出时白跑并留噪音")
        if "git ls-files -d" not in 文:
            问题.append(n + " 未按 `git ls-files -d` 清单自愈：整目录还原会把未提交的修改一并冲掉")
        if "xargs -0" not in 文:
            问题.append(n + " 未用 `xargs -0`：中文与空格路径会被拆词，只能补回一部分")
        for 行 in 文.splitlines():
            s = 行.strip()
            if not s or s.startswith("#") or re.search(r"printf|echo", s):
                continue
            if re.search(r"git\s+restore\s+--worktree\s+--\s+\.", s):
                问题.append(n + " 存在执行态整目录 `git restore --worktree -- .`："
                          "会连未提交修改一并还原（39.44.39 实测踩到）")
                break
        if ":heal" not in 文:
            问题.append(n + " 自愈后未补 `:heal` 快照：补了什么、补完剩几件，事后无从追溯")
        if "ZHC_AUTOHEAL" not in 文:
            问题.append(n + " 无 `ZHC_AUTOHEAL=0` 关闭开关：自愈不可临时停用")
        if "return 0" not in 文:
            问题.append(n + " 自愈失败未 fail-open（缺 return 0）")
        事实.append(n + " " + str(len(文.encode("utf-8"))) + " 字节")
    if 问题:
        记("C33", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题))
        return
    记("C33", 条款, "PASS",
      "；".join(事实) + " 两件均按缺失清单自愈且 fail-open、开关可用",
      "与 C27 / C29 / C30 同族：C27 判「在不在」，C29 判「消失时留没留证」，C30 判「门禁副本删不掉」，"
      "本项判「补回时不许伤到别人」。实测闭环：制造缺失 3 件 → 钩子自愈 → 缺失 0 件、三件全回、"
      "且同轮未提交的钩子改动原样保留（旧版整目录还原会把它们冲掉）；`ZHC_AUTOHEAL=0` 时按预期跳过")


# ------------------------------------------- C34 远端手径与恢复口径同源
def c34():
    """纪律只写在文档里，执行态上下文照旧推荐那条命令，等于没写。

    39.44.40 的由来：6.8 那次事故记下的是「本仓库不再单独执行带 `--prune` 的 fetch」——
    实测它把 `refs/remotes/origin/*` 整片清空，连 `origin/main` 一起。纪律写进了收口速查，
    可两处执行态上下文仍在推荐那条命令：快照工具的「典型用法」把带 `--prune` 的 fetch
    写成收口链路的第一步，照着抄就是照着再踩一遍；C28 的恢复提示只给普通 fetch，
    而引用被 prune 清空后普通 fetch 不保证重建（当时是靠显式 refspec 才复原的）。
    文档改了、工具与门禁的提示没改——这正是「写的和用的不是同一套」。

    判据（三处实物现读，不硬编码行号）：
      a) 执行态文件（`.py` / `.ps1` / `.bat` / `.cmd` / `.sh`，排除 `.git` / `temp` / `分发`）
         的非注释行里不得出现 fetch 与 prune 开关（`--prune` 或 `-p`）同行的命令形态——
         注释里陈述历史不算，docstring 与示例里当用法给出则算；
      b) `方案/收口速查_1.0.md` 须同源登记五件：第 6.8 条、显式 refspec `+refs/heads/`、
         `ls-remote --heads` 核远端手径、「不再单独」的纪律措辞、以及删单条 origin 引用
         （`update-ref -d`）后必复验 `origin/main` 的口径（同日第二次复现，见 6.8 末条）；
      c) C28 实现段须给出显式 refspec 兜底（含 `+refs/heads/`）——提示若只剩普通 fetch，
         等于把人引向一条已知失效的恢复路径。
    """
    条款 = ("远端手径与恢复口径同源：执行态文件（`.py`/`.ps1`/`.bat`/`.cmd`/`.sh`，除 `.git`/`temp`/`分发`）"
            "的非注释行不得把带 `--prune` 的 fetch 当可用手径（本仓库实测会整片清空 `refs/remotes/origin/*`）；"
            "`方案/收口速查_1.0.md` 须登记第 6.8 条、显式 refspec `+refs/heads/`、`ls-remote --heads` 与"
            "「不再单独」纪律，以及删单条 origin 引用（`update-ref -d`）后必复验 `origin/main` 的口径；"
            "C28 的恢复提示须含显式 refspec 兜底")
    速查 = os.path.join(ZHC, "方案", "收口速查_1.0.md")
    问题, 事实 = [], []
    注释头 = ("#", "//", "::", "REM ", "rem ", ";")
    扫数 = 0
    命中 = []
    for r, ds, fs in os.walk(ZHC):
        ds[:] = [d for d in ds if d not in (".git", "node_modules", "__pycache__", "temp", "样本_base")]
        for f in fs:
            if not f.lower().endswith((".py", ".ps1", ".bat", ".cmd", ".sh")):
                continue
            p = os.path.join(r, f)
            rel = os.path.relpath(p, ZHC).replace("\\", "/")
            if rel.startswith("分发/"):
                continue
            扫数 += 1
            try:
                文 = io.open(p, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            for 行 in 文.splitlines():
                s = 行.strip()
                if not s or s.startswith(注释头):
                    continue
                if re.search(r"git\s+fetch\b[^\r\n]*?(--prune\b|(?<![\w-])-p(?![\w-]))", s):
                    命中.append(rel)
                    break
    事实.append("执行态 " + str(扫数) + " 件，prune 手径 " + str(len(set(命中))) + " 处")
    if 命中:
        问题.append("执行态仍把带 `--prune` 的 fetch 当可用手径：" + "、".join(sorted(set(命中)))
                    + "（核远端改用 `git ls-remote --heads origin`，引用重建用显式 refspec）")

    if not os.path.isfile(速查):
        问题.append("收口速查缺席：`方案/收口速查_1.0.md` 不在场，纪律无处可落、亦无从同源核")
        速查文 = ""
    else:
        速查文 = io.open(速查, encoding="utf-8").read()
        for 标, 名 in (("6.8", "第 6.8 条"),
                       ("+refs/heads/", "显式 refspec 恢复口径"),
                       ("ls-remote --heads", "远端实物核查手径"),
                       ("不再单独", "「不再单独 --prune」纪律措辞"),
                       ("update-ref -d", "删单条 origin 引用后必复验的口径")):
            if 标 not in 速查文:
                问题.append("收口速查缺「" + 名 + "」（未找到 `" + 标 + "`）")
        事实.append("速查 %d 字节" % len(速查文.encode("utf-8")))

    源文 = io.open(os.path.abspath(__file__), encoding="utf-8").read()
    m28 = re.search(r"def c28\(\):(.*?)\ndef c29\(", 源文, re.S)
    if not m28:
        问题.append("无法切出 c28 实现段（格式改动后须同步本项判据）")
    elif "+refs/heads/" not in m28.group(1):
        问题.append("C28 恢复提示未给显式 refspec：引用被 prune 清空后普通 fetch 不保证重建，"
                    "提示会把人引向已知失效的恢复路径")

    if 问题:
        记("C34", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题))
        return
    记("C34", 条款, "PASS", "；".join(事实) + " 执行态无 prune 手径、速查五件齐备、C28 提示带显式 refspec",
      "与 C17（清单 ≡ 实现）、C19（说明.md ≡ 实现）同属「同源」一族，差别在被核对象："
      "C17 核「服务端跑的与本地实现同源」，本项核「文档纪律与执行态提示同源」。"
      "反向实测两例：在 `方案/工具/` 下投一个含带 `--prune` 的 fetch 的探针脚本 → FAIL 并点出相对路径"
      "（注释里的同形文本不触发）；删除探针 → 复原 PASS")


def c35():
    """纪律停在「人记得做」等于没做：39.44.43 之前两轮收尾都靠人肉先 pack-refs 再删远端分支，
    没有一处强制；同一台机器换个会话、换个人手，照旧直删——而本机删一条带斜杠 ref 就递归清父目录，
    一次可带走 refs/remotes/backup/pre-squash 下全部 39 条留档定位符。
    本项把该纪律从文档钉进 pre-push，并核「写的与拦的是同一套」。
    判据（三处实物现读）：
      a) githooks/pre-push 须含防线 2-5 段：删除项判定（$ZERO）、带斜杠层级判定（tr -cd '/'）、
         loose 递归实读（scan_loose，纯 sh——本机 `find` 解析到 Windows find.exe，语义不符且会静默放行）、
         `git pack-refs --all` 手径提示、status=1 硬阻断，且该段须位于统一收口
         `if [ "$status" -ne 0 ]` 之前（写在收口之后＝写了不参与阻断）；
      b) 分发/说明.md 须登记 C35 与「防线 2-5」（不锚节号：中文序节在 39.44 版本块已排至十二，
         新增节号会与首块「一…三十九」重号而触发 C19 歧义；且「十三、」早在 1.0.3 变更记录里就有，
         拿它当锚点会永久假命中）；
      c) 方案/收口速查_1.0.md 6.8 须登记第七次条与「防线 2-5」。
    """
    条款 = ("删除带斜杠 ref 前的 pack 门禁须真实在场：pre-push 含防线 2-5（删除项判定、斜杠层级判定、"
            "loose 递归实读、pack-refs --all 手径、status=1 阻断，且位于统一收口之前），"
            "说明.md 登记 C35 与防线 2-5，收口速查 6.8 登记第七次条")
    钩子 = os.path.join(ZHC, "githooks", "pre-push")
    说明 = os.path.join(ZHC, "分发", "说明.md")
    速查 = os.path.join(ZHC, "方案", "收口速查_1.0.md")
    问题, 事实 = [], []
    钩文, 说文, 速文 = "", "", ""
    if not os.path.isfile(钩子):
        问题.append("门禁钩子缺席：`githooks/pre-push` 不在场，防线 2-5 无处落地")
    else:
        钩文 = io.open(钩子, encoding="utf-8", errors="replace").read()
        for 标, 名 in (("防线 2-5", "防线编号段"),
                   ('[ "$local_sha" = "$ZERO" ]', "删除项判定"),
                   ("tr -cd '/'", "带斜杠层级判定"),
                   ("scan_loose", "loose 递归实读（纯 sh，不依赖 find）"),
                   ("git pack-refs --all", "防护手径提示"),
                   ("status=1", "硬阻断")):
            if 标 not in 钩文:
                问题.append("pre-push 缺「" + 名 + "」（未找到 `" + 标 + "`）")
        收口 = 'if [ "$status" -ne 0 ]'
        if "防线 2-5" in 钩文 and 收口 in 钩文 and 钩文.index("防线 2-5") > 钩文.index(收口):
            问题.append("防线 2-5 段落在统一收口 `if [ \"$status\" -ne 0 ]` 之后——写了也不参与阻断")
    if not os.path.isfile(说明):
        问题.append("说明缺席：`分发/说明.md` 不在场，C35 登记无处落")
    else:
        说文 = io.open(说明, encoding="utf-8", errors="replace").read()
        for 标, 名 in (("C35", "C35 落位登记"), ("防线 2-5", "门禁落点")):
            if 标 not in 说文:
                问题.append("说明.md 缺「" + 名 + "」（未找到 `" + 标 + "`）")
    if not os.path.isfile(速查):
        问题.append("速查缺席：`方案/收口速查_1.0.md` 不在场，第七次条无处登记")
    else:
        速文 = io.open(速查, encoding="utf-8").read()
        for 标, 名 in (("第七次条", "第七次条登记"), ("防线 2-5", "门禁落点")):
            if 标 not in 速文:
                问题.append("收口速查 6.8 缺「" + 名 + "」（未找到 `" + 标 + "`）")
    事实.append("pre-push %d 字节 / 说明 %d 字节 / 速查 %d 字节"
               % (len(钩文.encode("utf-8")), len(说文.encode("utf-8")), len(速文.encode("utf-8"))))
    if 问题:
        记("C35", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题))
        return
    记("C35", 条款, "PASS", "；".join(事实) + " 防线 2-5 六件齐备且在收口之前、说明 C35 登记与速查第七次条同源",
      "与 C34 同属「文档纪律 ≡ 执行态」一族，差别在落点：C34 核「提示不许推荐已知失效的手径」，"
      "本项核「防护要求必须由钩子硬拦，而不是靠人记得」。"
      "反向实测：把 pre-push 里 `scan_loose` 段删掉 → FAIL 并点出「loose 递归实读」缺失；"
      "把防线 2-5 整段移到统一收口之后 → FAIL 并点出「写了也不参与阻断」；复原 → PASS")


def c36():
    """`packed-refs` 里的远端跟踪引用是「陈旧真值」的温床——本项把温床封口。

    设此项的由来：39.44.43 到 39.44.44 两轮收尾反复踩同一处——删远端分支后本地跟踪引用没清，
    `rev-parse --verify` 的表现分两种，危险的是后者：
    ① 引用整片消失 → 报 `unknown revision`，属显性错误，C28 当场拦下；
    ② `packed-refs` 里躺着旧 SHA、loose 已无覆盖 → 同一命令照样退出 0 并返回一个早已被
       force-push 覆盖的旧 SHA，判据据此放行，全链无人察觉。
    C35 管「删带斜杠 ref 之前先 pack」，把①的触发器拆掉；本项管「pack 之后 packed 与远端
    真值是否同源」——两侧合围，②这类静默陈旧值才真正无处藏。

    判两类，均判 FAIL：
    - 幽灵：packed 内有 `refs/remotes/<rm>/<分支>`、远端已无该分支（远端删了本地没清）；
    - 静默陈旧值：packed 有、远端有、SHA 不同，且 `.git/<ref>` 无 loose 覆盖——此时
      `rev-parse` 取到的就是那个旧 SHA。
    有 loose 覆盖的值差异只记明细不判：loose 优先于 packed，取到的是 loose 的正确值。
    远端不可达只记 WARN 并明示「未取证、不据此判绿」：取不到不等于没问题，但也不假装查到。
    """
    条款 = ("`packed-refs` 内远端跟踪引用须与远端真值同源：无幽灵条目（远端已删的分支）、"
            "无静默陈旧值（packed 旧 SHA 且无 loose 覆盖，`rev-parse` 会静默返回旧值）；"
            "幽灵判 FAIL 并给「先 `git pack-refs --all` 再 `git update-ref -d`」手径（顺序颠倒会连带清空，见 C35 防线 2-5）；"
            "陈旧值判 FAIL 并给显式 refspec 的 fetch 手径；有 loose 覆盖的值差异只记明细；远端不可达记 WARN 并明示未取证")
    问题, 降级, 事实 = [], [], []
    try:
        r = subprocess.run([GIT, "rev-parse", "--git-dir"], cwd=ZHC,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        if r.returncode != 0:
            记("C36", 条款, "WARN", "git 不可用，无法解析 git-dir",
              r.stderr.decode("utf-8", "ignore")[:200])
            return
        目录 = r.stdout.decode("utf-8", "ignore").strip()
        if not os.path.isabs(目录):
            目录 = os.path.join(ZHC, 目录)
        包文 = os.path.join(目录, "packed-refs")
        if not os.path.exists(包文):
            记("C36", 条款, "PASS", "无 `.git/packed-refs`（引用全以 loose 存放），本项无对象", "")
            return
        包原 = io.open(包文, encoding="utf-8", errors="replace").read()
    except Exception as e:
        记("C36", 条款, "WARN", "读取 packed-refs 失败：" + type(e).__name__, str(e)[:200])
        return

    包 = {}
    for 行 in 包原.splitlines():
        行 = 行.strip()
        if not 行 or 行.startswith("#") or 行.startswith("^"):
            continue
        段 = 行.split(" ", 1)
        if len(段) != 2 or not re.match(r"^[0-9a-f]{40}$", 段[0].strip()):
            continue
        if 段[1].strip().startswith("refs/remotes/"):
            包[段[1].strip()] = 段[0].strip()
    if not 包:
        记("C36", 条款, "PASS", "`.git/packed-refs` 内无远端跟踪引用，本项无对象", "")
        return

    分组 = {}
    for 名, 指纹 in 包.items():
        余 = 名[len("refs/remotes/"):]
        if "/" not in 余:
            continue
        远端, 支 = 余.split("/", 1)
        分组.setdefault(远端, {})[支] = (名, 指纹)

    for 远端 in sorted(分组):
        try:
            r = subprocess.run([GIT, "ls-remote", "--heads", 远端], cwd=ZHC,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        except Exception as e:
            降级.append(远端 + " 远端未取证（" + type(e).__name__ + "），本项对其跟踪引用不作判定")
            continue
        if r.returncode != 0:
            降级.append("%s 远端未取证（ls-remote 退出码 %d：%s），本项对其跟踪引用不作判定"
                      % (远端, r.returncode, r.stderr.decode("utf-8", "ignore").strip()[:80]))
            continue
        真 = {}
        for 行 in r.stdout.decode("utf-8", "ignore").splitlines():
            if "\trefs/heads/" in 行:
                哈, 引 = 行.split("\t", 1)
                真[引.strip()[len("refs/heads/"):]] = 哈.strip()
        事实.append("%s 跟踪引用 %d 条 / 远端分支 %d 条" % (远端, len(分组[远端]), len(真)))
        for 支 in sorted(分组[远端]):
            名, 指纹 = 分组[远端][支]
            if 支 not in 真:
                问题.append("幽灵：" + 名 + "（远端 " + 远端 + " 已无 " + 支
                          + "）；清除须先 `git pack-refs --all` 再 `git update-ref -d " + 名
                          + "`（顺序颠倒会连带清空同层其他引用，见 C35 防线 2-5）")
                continue
            if 真[支] == 指纹:
                continue
            if os.path.exists(os.path.join(目录, 名.replace("/", os.sep))):
                事实.append("packed 与远端值不同但 loose 在场（" + 支 + "），rev-parse 取 loose 值")
            else:
                问题.append("静默陈旧值：" + 名 + " packed=" + 指纹[:7] + " 远端=" + 真[支][:7]
                          + " 且无 loose 覆盖，`rev-parse --verify` 会退出 0 并返回旧 SHA；修复：git fetch "
                          + 远端 + " +refs/heads/*:refs/remotes/" + 远端 + "/*")
    if 问题:
        记("C36", 条款, "FAIL", "；".join(事实), "问题：" + "；".join(问题))
        return
    if 降级:
        记("C36", 条款, "WARN", "；".join(事实) + "（" + "；".join(降级) + "）——未取证不据此判绿，须人工复核")
        return
    记("C36", 条款, "PASS", "；".join(事实) + " 幽灵 0 条、静默陈旧值 0 条",
      "与 C35 是同一处温床的两侧：C35 断「删之前有没有先 pack」，本项断「pack 之后 packed 与远端是否同源」。"
      "反向实测：往 packed-refs 塞一条远端已无的 backup/ghost-probe → FAIL 并给 pack 后的 update-ref -d 手径；"
      "把 backup/main 的 SHA 改成旧值且不建 loose → FAIL 并点出「静默陈旧值」，并给显式 refspec 的 fetch 手径；复原 → PASS")


def c37():
    """「内核到底能不能跑」此前没有任何一条判据真跑过一次——本项把这条盲区封口。

    设此项的由来：39.44.59 收口复核时，36 项判据全绿，而 `python -X utf8 zhc.py --version`
    当场退出 3（启动校验拦截）。根因不是内核被改，是成对判定条件只入库了一半：
    `安全/发行标记.txt` 在库（内核据此判定为发行态、强制要求授权），而 `安全/授权.json`
    被 `.gitignore` 的 `**/授权.json*` 排除、永远不入库——干净检出一开即死。既有判据全是
    静态读数（哈希同源、契约反射、文件在场），没有一条真跑内核，于是"门禁全绿、内核不可跑"
    可以被长期掩盖，壳 GUI 上的表现只是状态栏一句「内核 --」。

    判据一条：真跑一次内核 `--version`，以退出码与输出实证「可执行」。
    - 退出 0 且输出命中 `ZHC-LANG` 版本行 → PASS（顺手记下发行标记与授权件的在场态）；
    - 退出 3（启动校验拦截）→ FAIL，并按授权件是否在场分给两种手径；
    - 其它非零 → FAIL；
    - 解释器不可用、超时或异常 → WARN 并明示未取证、不据此判绿。
    只调 `--version`（只读、不产生产物），不调 `--run`：门禁不得写盘。
    """
    条款 = ("内核 CLI 须真跑一次 `--version` 实证「可执行」：退出 0 且输出命中 `ZHC-LANG` 版本行判 PASS；"
            "退出 3（启动校验拦截）判 FAIL，授权件缺失给「`安全工厂.py 授权签发`」，授权件在场仍被拒给「核机器码 / 到期日 / 指纹清单重建」；"
            "其它非零判 FAIL；解释器不可用、超时或异常记 WARN 并明示未取证")
    内核 = os.path.join(ZHC, "zhc.py")
    if not os.path.isfile(内核):
        记("C37", 条款, "FAIL", "工程根无 `zhc.py`，内核入口缺失", 内核)
        return
    try:
        r = subprocess.run([sys.executable, "-X", "utf8", 内核, "--version"], cwd=ZHC,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    except subprocess.TimeoutExpired:
        记("C37", 条款, "WARN", "内核 `--version` 超时（120s）未取证，本项不据此判绿", "")
        return
    except Exception as e:
        记("C37", 条款, "WARN", "内核无法启动（" + type(e).__name__ + "），本项未取证", str(e)[:200])
        return
    出 = (r.stdout or b"").decode("utf-8", "replace").strip()
    错 = (r.stderr or b"").decode("utf-8", "replace").strip()
    首行 = (出.splitlines() or [""])[0][:120]
    授权件 = os.path.join(ZHC, "安全", "授权.json")
    标记件 = os.path.join(ZHC, "安全", "发行标记.txt")
    在场 = lambda p: "在场" if os.path.isfile(p) else "缺失"
    if r.returncode == 0:
        if "ZHC-LANG" in 出:
            记("C37", 条款, "PASS", "内核 CLI 可执行：" + 首行,
              "退出 0；发行标记 %s / 授权件 %s" % (在场(标记件), 在场(授权件)))
        else:
            记("C37", 条款, "FAIL", "内核退出 0 但输出无 `ZHC-LANG` 版本行，版本输出口径已漂移",
              (出 or 错)[:200])
        return
    if r.returncode == 3:
        解法 = ("授权件缺失（`安全/授权.json` 未生成，按 `.gitignore` 不入库，干净检出必然走到这里）："
                "本机执行 `python 方案\\工具\\安全工厂.py 授权签发`，或改走开发模式 "
                "`python 方案\\工具\\安全工厂.py 发行 --清除`"
                if not os.path.isfile(授权件) else
                "授权件在场仍被拒：核机器码是否本机、到期日是否已过、`安全/指纹清单.json` 是否需 "
                "`python 方案\\工具\\安全工厂.py 构建` 重建")
        记("C37", 条款, "FAIL", "内核被启动校验拦截（退出 3），当前工作区内核不可执行",
          "手径：" + 解法 + "；实测输出：" + (错 or 出)[:160])
        return
    记("C37", 条款, "FAIL", "内核 `--version` 非零退出（%d），CLI 不可用" % r.returncode,
      (错 or 出)[:200])


def main():
    c01(); c02(); c03(); c04(); c05(); c06(); c07(); c08(); c09(); c10(); c11(); c12(); c13(); c14(); c15(); c16(); c17(); c18(); c19(); c20(); c21(); c22(); c23(); c24(); c25(); c26(); c27(); c28(); c29(); c30(); c31(); c32(); c33(); c34(); c35(); c36(); c37()
    # 调用链自证：C17 核「实现 ＝ 调用」，但若被漏调的恰是 c17() 自己，它不执行就无人核。
    # 故由 main 自己把「文件内 def cNN() 集合」与「本轮已收集结果集合」对齐，差一个即判不通过。
    应跑 = {x.upper() for x in re.findall(r"(?m)^def (c\d{2})\(", io.open(os.path.abspath(__file__), encoding="utf-8").read())}
    实跑 = {r[0] for r in 结果}
    if 应跑 != 实跑:
        记("C00", "调用链自证：main() 须逐个调用全部 def cNN()（漏调项在本地与 CI 均不执行）", "FAIL",
          f"应跑 {len(应跑)} 项 / 实跑 {len(实跑)} 项",
          "漏调：" + ("、".join(sorted(应跑 - 实跑)) or "无") + "；多余：" + ("、".join(sorted(实跑 - 应跑)) or "无"))
    fails = [r for r in 结果 if r[2] == "FAIL"]
    warns = [r for r in 结果 if r[2] == "WARN"]
    if "--json" in sys.argv:
        print(json.dumps({"总体": "FAIL" if fails else "PASS",
                          "FAIL": len(fails), "WARN": len(warns),
                          "结果": [{"编号": a, "条款": b, "判定": c, "摘要": d, "证据": e}
                                   for a, b, c, d, e in 结果]},
                         ensure_ascii=False, indent=1))
    else:
        详 = "-v" in sys.argv
        print("架构自检 · ZHC 生态\n" + "=" * 96)
        for 编号, 条款, 判定, 摘要, 证据 in 结果:
            print(f"[{判定}] {编号}  {条款}")
            print(f"        {摘要}")
            if 详 and 证据:
                print(f"        证据：{证据}")
        print("=" * 96)
        print(f"合计 {len(结果)} 项：PASS {len(结果)-len(fails)-len(warns)} / WARN {len(warns)} / FAIL {len(fails)}")
        print("总体：" + ("不通过 —— 架构漂移，禁止在此基础上冻结新层" if fails else "通过"))
    return 1 if fails else 0


def _入口():
    """CLI 入口分流：`--check-msg <消息文件>` 只跑提交消息字节判据，其余参数跑全量自检。

    分流的原因：githooks/commit-msg 每次提交都要跑，钩子里不该为了一条判据重跑 22 项；
    而判据本体仍是 校验消息字节() 那一份，与 C22 判 HEAD 同源，不存在第二套口径。
    """
    if "--check-msg" in sys.argv:
        i = sys.argv.index("--check-msg")
        return 检查消息文件(sys.argv[i + 1] if i + 1 < len(sys.argv) else "")
    return main()


if __name__ == "__main__":
    sys.exit(_入口())
