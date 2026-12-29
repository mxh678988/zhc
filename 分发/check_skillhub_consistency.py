#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ZHC 四包发布前一致性门禁（源目录 → 声明是否属实）。

背景：历次事故均为「文档声明与包内实际不符」，且平台侧全都不报错：
  A1 版本表写 1.0.11 而 frontmatter/内核为 1.0.12
  A2 README/SKILL 索引指向 references/契约_1.7_全量参考.md，包内实为 1.8
  A3 README 写「错误码表 38 个码位」，实为 39
  A4 写「scripts/ 不在本包内」，包内实际包含内核
  A5 SKILL 示例命令把中文注释写进命令本体，照抄必报错
  A6 教程 SKILL 引用 samples/*.zc，打包后实为 .zc.txt
  A7 源目录缺 scripts/，重打包会静默发出空壳包

本门禁逐条自动核验，任何一条 FAIL 即阻断发布。

用法：
  python -X utf8 check_skillhub_consistency.py
  python -X utf8 check_skillhub_consistency.py --md <报告输出路径>
  python -X utf8 check_skillhub_consistency.py --src <包目录>   # 负向自检用
  python -X utf8 check_skillhub_consistency.py --src <包目录> --pkgs laomeng-zhc,laomeng-zhc-agent
      # 只校验指定包（渠道差异场景：如 ClawHub 渠道只发布 zhc / zhc-agent 两包，
      # 不指定时会因缺 kb/tutorial 目录报 2 项结构性 FAIL，属噪音）
"""
import os
import re
import sys
import json
import hashlib
import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "skillhub")
SLUGS = ["laomeng-zhc", "laomeng-zhc-agent", "laomeng-zhc-kb", "laomeng-zhc-tutorial"]
# 本次实际校验的包集合（--pkgs 可收窄）；SLUGS 仍保留全量，供跨包引用判定使用
ACTIVE = list(SLUGS)

# 计数基线（语言面冻结口径）——从最新 方案\契约_<族>.json 现算，禁止硬编码。
# 由来（1.0.30，2026-12-29）：硬编码在契约扩容后必然静默滞后——1.0.29 期内置 39→44、保留词 72→77，
# 本脚本仍按 72/39 判红，把「契约已扩、文档已跟上」误报成「文档与基线不符」，等于门禁自己造噪音，
# 真正的不符反而被噪音淹没。改为现算后，契约一变门禁自动跟上，不需要改脚本。读不到契约即 fail-closed。
def _契约真值():
    import glob
    def _键(路):
        m = re.search(r"契约_(\d+)\.(\d+)\.json$", 路)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    候选 = sorted(glob.glob(os.path.join(os.path.dirname(BASE), "方案", "契约_*.json")), key=_键)
    if not 候选:
        raise SystemExit("一致性门禁：找不到 方案\\契约_*.json，无法取得计数真值（fail-closed）")
    路 = 候选[-1]
    _d = json.load(open(路, encoding="utf-8"))
    法 = _d.get("\u2460语法集", {})
    内 = _d.get("\u2461内置函数表", {})
    错 = _d.get("\u2462错误结构", {})
    return ({"keywords": 法.get("纯关键字"), "reserved": 法.get("保留词总数"),
             "builtins": 内.get("总数"), "types": len(法.get("类型映射") or {})},
            len(错.get("已落地码位") or {}), os.path.basename(路))


BASELINE, ERRORCODES, BASELINE_SRC = _契约真值()

# 完整包必须具备的文件（A7：防止静默空壳）
REQUIRED = {
    "laomeng-zhc": ["scripts/zhc.py", "scripts/桥/zhc_bridge.py", "scripts/run_noos.js",
                    "scripts/示例/基础.zc", "references/契约_1.9_全量参考.md", "references/契约_1.8_全量参考.md",
                    "references/错误码表_E_1.5.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-agent": ["scripts/zhc.py", "scripts/zhc_lsp.py", "scripts/桥/zhc_bridge.py",
                          "scripts/run_noos.js", "references/LSP协议.md",
                          "references/契约_1.9_全量参考.md", "references/契约_1.8_全量参考.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-kb": ["references/契约_1.9_全量参考.md", "references/契约_1.8_全量参考.md", "references/知识库导航.md",
                       "references/版本与冻结口径.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-tutorial": [f"samples/第0{i}课_" for i in range(1, 8)],
}

# reference 同源组：必须逐字节一致的文件
SAME_SOURCE = ["references/快速参考.md", "references/错误码表_E_1.5.md",
               "references/契约_1.9_全量参考.md", "references/契约_1.8_全量参考.md", "references/桥报文协议.md"]

# A15 安全目录同源组：包内 scripts/安全/ 下这些件必须与工程根 安全/ 同名件逐字节一致。
# 为什么单列：zhc.py 与 桥/zhc_bridge.py 是「发行变体」，与主件本就不同源，不能放进 SAME_SOURCE；
# 而 安全/ 下这些件是直接拷贝件，一旦滞后就成了「包内指纹清单自洽、但与工程根不同源」的隐蔽隐患：
# 2026-12-29 实测到 授权.py 落后一个缺陷修复版（机器码在服务/非登录 shell 下取空串而漂移）、
# 授权.json 版本上限写死 2.1 而包内内核已是 ZHC-LANG 2.6、哨兵.py 硬编码的授权.py 摘要为旧值。
# 只比对包内实际存在的件（kb / tutorial 无 scripts，跳过），不新增 REQUIRED 要求。
SAFETY_SAME_SOURCE = ["scripts/安全/授权.py", "scripts/安全/哨兵.py", "scripts/安全/签名.py",
                      "scripts/安全/完整性.py", "scripts/安全/水印.py", "scripts/安全/发行标记.txt"]

# A12 文件类型白名单：每包允许出现的扩展名（按 2026-12-03 实际内容登记）。
# 定位：A11 是「黑名单枚举」，只能拦住已列举的编译产物（.exe/.dll/.pdb…），
# .so / .dylib / .whl / .class / .node 等未列举类型会被静默放过；
# A12 反过来做「白名单受控」——只允许此处登记的类型出现，任何新类型必须先显式登记，
# 否则 FAIL。两者是互补关系：A11 拦已知，A12 拦未知，缺一不可。
# 与打包器 build_skillhub_zip.py 的分工：打包器的 SKIP_* 黑名单是「出包时静默清理」兜底，
# 本门禁 A12 是「出包前报错卡点」；过滤器不得升级为白名单，否则新类型会被静默丢弃而无感。
ALLOWED_EXTS = {
    "laomeng-zhc": {".md", ".txt", ".json", ".js", ".py", ".zc", ".png"},
    "laomeng-zhc-agent": {".md", ".txt", ".json", ".js", ".py", ".zc", ".png"},
    "laomeng-zhc-kb": {".md", ".txt", ".png"},
    "laomeng-zhc-tutorial": {".md", ".txt", ".zc", ".png"},
}

results = []


def add(slug, code, name, ok, detail="", level="FAIL"):
    results.append({"slug": slug, "code": code, "name": name,
                    "ok": bool(ok), "level": level if not ok else "OK", "detail": detail})


def walk_files(root):
    out = []
    for dp, _, fs in os.walk(root):
        for f in sorted(fs):
            p = os.path.join(dp, f)
            out.append(os.path.relpath(p, root).replace("\\", "/"))
    return out


# 编译产物 / 版本库元数据 / 系统垃圾：口径与打包器 build_skillhub_zip.py 的
# SKIP_DIRS / SKIP_EXT / SKIP_NAMES 保持一致；改一处必须同步另一处。
JUNK_DIRS = {"__pycache__", ".git", ".svn", ".idea", ".vscode", ".pytest_cache"}
JUNK_EXT = {".exe", ".pdb", ".dll", ".obj", ".o", ".lib", ".exp", ".ilk",
            ".pyc", ".pyo", ".log", ".tmp", ".bak", ".zip"}
JUNK_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}


def _is_junk(rel):
    """rel 为 walk_files 的 / 分隔相对路径；命中任一黑名单即为残留。"""
    parts = rel.split("/")
    name = parts[-1]
    if name in JUNK_NAMES:
        return True
    if os.path.splitext(name)[1].lower() in JUNK_EXT:
        return True
    return bool(set(parts[:-1]) & JUNK_DIRS)


def _ext_of(rel):
    """文件类型归一化：.zc.txt 与 .zc 视为同一类内容（打包只改名不改内容）。"""
    low = rel.split("/")[-1].lower()
    if low.endswith(".zc.txt"):
        return ".zc"
    return os.path.splitext(low)[1]



def _resolvable(ref, files):
    """引用的包内路径是否真实存在。兼容 * / … 通配与 .zc / .zc.txt 双写。"""
    import fnmatch
    pats = [ref, ref + ".txt"]
    if ref.endswith(".zc.txt"):
        pats.append(ref[:-4])
    for pat in pats:
        if not ("*" in pat or "…" in pat):
            if pat in files:
                return True
            continue
        fpat = pat.replace("…", "*")
        if fnmatch.fnmatch(fpat, fpat) and any(fnmatch.fnmatch(f, fpat) for f in files):
            return True
    # 省略号是「跨课/跨文件」的合法概括写法，只要前缀能命中实际文件即视为可解析
    if "…" in ref:
        pre = ref.split("…")[0]
        if pre and any(f.startswith(pre) for f in files):
            return True
    # 通配/省略号降级：取前缀与后缀做区间匹配
    if "*" in ref or "…" in ref:
        core = ref.replace("…", "*")
        pre = core.split("*")[0]
        suf = core.split("*")[-1]
        if any(f.startswith(pre) and f.endswith(suf) for f in files):
            return True
        if suf == "" and any(f.startswith(pre) for f in files):
            return True
    return False


def _cross_pkg(ref, line, slug):
    """该引用是否被正文显式标注为「由同行包提供」，属合法跨包引用。"""
    if "同行包" in line:
        return True
    for other in SLUGS:
        if other != slug and other in line and ("提供" in line or "见 " in line or "见`" in line):
            return True
    return False


def frontmatter(text):
    m = re.search(r"\A---\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    d = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"\s{2}([\w_]+):\s*(.+?)\s*$", line)
        if mm:
            d[mm.group(1)] = mm.group(2)
    return d


def strip_history(text):
    """去掉 > **1.0.x … 的历史 changelog 引用块，只留当前有效正文。"""
    kept = []
    for line in text.splitlines():
        if re.match(r"^>\s*\*\*1\.0\.\d+", line.strip()):
            continue
        kept.append(line)
    return "\n".join(kept)


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def check_pkg(slug):
    root = os.path.join(SRC, slug)
    if not os.path.isdir(root):
        add(slug, "P0", "真源目录存在", False, root)
        return
    add(slug, "P0", "真源目录存在", True)
    files = walk_files(root)
    fset = set(files)

    # A7 完整性
    miss = []
    for req in REQUIRED.get(slug, []):
        if req.endswith("_"):
            if not any(f.startswith(req) for f in files):
                miss.append(req + "*")
        elif req not in fset:
            miss.append(req)
    add(slug, "A7", "必需文件齐全", not miss, "缺: " + ", ".join(miss) if miss else f"{len(files)} 文件")

    skills = open(os.path.join(root, "SKILL.md"), encoding="utf-8").read()
    readme_p = os.path.join(root, "README.md")
    readme = open(readme_p, encoding="utf-8").read() if os.path.exists(readme_p) else ""
    fm = frontmatter(skills)
    ver = fm.get("version", "?")

    # A1 SKILL frontmatter 版本 == README 声明的当前版本
    cur_ver = None
    for pat in [r"(?:技能版本|Skill\s*版本|内容版本|当前版本)[^\d]{0,8}([\d.]+\.[\d.]+)",
                r"^\|\s*版本\s*\|\s*([\d.]+)\s*\|",
                r"\*\*([\d.]+\.[\d.]+)（\d{4}-\d{2}-\d{2}）\*\*"]:
        m = re.search(pat, readme, re.M)
        if m:
            cur_ver = m.group(1)
            break
    ok1 = (cur_ver is None) or (cur_ver == ver)
    add(slug, "A1", "README 版本 == SKILL frontmatter", ok1,
        f"README={cur_ver} / SKILL={ver}")

    # A5 命令示例污染（命令行本体里出现中文括号注释）
    bad_cmd = [ln.strip() for ln in skills.splitlines()
               if re.search(r"zhc\.py\s*[（(]", ln) or re.search(r"zhc\.py\s+（", ln)]
    add(slug, "A5", "示例命令无注释污染", not bad_cmd,
        "; ".join(bad_cmd[:3]) if bad_cmd else "clean")

    # A2 / A6 包内路径引用必须存在（历史 changelog 区豁免）
    body = strip_history(skills) + "\n" + strip_history(readme)
    # 逐行提取引用，便于按上下文豁免「同行包提供」的跨包引用
    ref_rows = []
    for line in body.splitlines():
        for m in re.finditer(r"(?:references|scripts|lessons|samples|assets)/[^\s`）)、，。|`\"']+", line):
            ref_rows.append((m.group(0).rstrip("：:；;）)"), line))
    c2_skip = []
    broken = []
    seen = set()
    for ref, line in ref_rows:
        if ref in seen:
            continue
        seen.add(ref)
        if _cross_pkg(ref, line, slug):
            c2_skip.append(ref)
            continue
        if not _resolvable(ref, files):
            broken.append(ref)
    add(slug, "A2", "正文包内路径引用可解析", not broken,
        ("悬空: " + ", ".join(broken)) if broken else
        (f"{len(seen)} 条引用全解析" + (f"（跨包豁免 {len(c2_skip)} 条）" if c2_skip else "")))

    # A3 错误码计数与关键字口径
    bad_cnt = []
    for k, v in BASELINE.items():
        got = fm.get(k)
        if got is None:
            continue
        if str(got).strip() != str(v):
            bad_cnt.append(f"{k}: 声明{got} 应为{v}")
    ec = fm.get("errorcodes") or fm.get("error_codes")
    if ec is not None and str(ec).strip() != str(ERRORCODES):
        bad_cnt.append(f"errorcodes: 声明{ec} 应为{ERRORCODES}")
    for txt, name in [(skills, "SKILL"), (readme, "README")]:
        live = strip_history(txt)
        if re.search(r"\b38\s*个码位", live):
            bad_cnt.append(f"{name} 正文仍写「38 个码位」")
        m38 = re.search(r"(?:码位|错误码|errorcodes)\s*(?:为|是|=|：)?\s*38\b", live)
        if m38:
            bad_cnt.append(f"{name} 正文仍把错误码位写成 38（命中 {m38.group(0)!r}）")
    add(slug, "A3", "计数口径与基线一致", not bad_cnt,
        "; ".join(bad_cnt) if bad_cnt else f"与 {BASELINE_SRC} 一致")

    # A4 「不含内核」类声明与实际相反
    claims = []
    live_all = strip_history(skills) + strip_history(readme)
    has_kernel = "scripts/zhc.py" in fset
    if has_kernel and re.search(r"(?:不在本包内|仅含文档，不含语言内核|不含语言内核)", live_all):
        claims.append("包内含 scripts/zhc.py 却声明「不含内核」")
    if (not has_kernel) and re.search(r"含语言内核\s*`?scripts/zhc\.py", live_all):
        claims.append("包内无 scripts/zhc.py 却声明含内核")
    add(slug, "A4", "是否含内核的声明与实际一致", not claims, "; ".join(claims) if claims else
        ("含内核" if has_kernel else "不含内核（声明一致）"))

    # A8 内核指纹（若含内核则必须与正文声明一致）
    kp = os.path.join(root, "scripts/zhc.py")
    if os.path.exists(kp):
        size = os.path.getsize(kp)
        h = md5(kp).upper()
        decl_size = set(re.findall(r"(\d{6})\s*[B字节]", live_all))
        bad = []
        if decl_size and str(size) not in decl_size:
            bad.append(f"字节 {size} 不在声明集合 {sorted(decl_size)}")
        decl_md5 = set(re.findall(r"\b([0-9A-F]{10,12})\b", live_all))
        if decl_md5 and not any(h.startswith(x) for x in decl_md5):
            bad.append(f"md5 {h[:12]} 未在正文出现（声明集合 {sorted(decl_md5)[:4]}）")
        add(slug, "A8", "内核指纹自洽", not bad,
            "; ".join(bad) if bad else f"{size} B / {h[:12]}")
    else:
        add(slug, "A8", "内核指纹自洽", True, "本包不含内核，跳过", level="SKIP")

    # A9 源目录不应残留 .zc（真源允许 .zc 原名，此处仅提示打包会改名）
    zc = [f for f in files if f.endswith(".zc")]
    add(slug, "A9", "源目录 .zc 原名（打包自动转 .zc.txt）", True,
        f"{len(zc)} 个待改名" if zc else "无", level="INFO")

    # A11 真源目录不得残留编译产物/垃圾
    # skillhub 侧由打包器 collect() 排除兜底，clawhub 侧走目录直发、不经打包器，
    # 故唯一两道渠道都覆盖的卡点是本门禁：真源层必须干净，不能依赖下游过滤。
    junk = [f for f in files if _is_junk(f)]
    add(slug, "A11", "真源目录无编译产物残留", not junk,
        (f"命中 {len(junk)} 件：" + ", ".join(junk[:6]) + ("…" if len(junk) > 6 else ""))
        if junk else "无残留")

    # A12 文件类型白名单受控：A11 拦「已知产物」，本条拦「未知类型」。
    # 出现未登记类型即 FAIL 并指名首个样本文件，避免新产物类型悄悄混入并随后发到线上。
    allowed = ALLOWED_EXTS.get(slug, set())
    seen = {}
    for f in files:
        seen.setdefault(_ext_of(f), []).append(f)
    unlisted = sorted(set(seen) - allowed)
    missing = sorted(allowed - set(seen))
    if unlisted:
        ex = [f"{e or '(无扩展名)'}×{len(seen[e])}（{seen[e][0]}）" for e in unlisted]
        detail = "未登记类型：" + ", ".join(ex)
    else:
        detail = f"{len(seen)} 类已登记"
        if missing:
            detail += f"；登记未出现：{', '.join(missing)}"
    add(slug, "A12", "文件类型受控（白名单）", not unlisted, detail)


# A13 真源根条目受控：SRC 顶层只允许「4 个包目录 + 已登记的历史停用件」。
# 为何要这一项：A11 / A12 都是「按 slug 下钻」，SRC 根自身从未被任何机检覆盖——
# 往真源根丢一个 exe、一个新目录、一个旧版包，四个包的 A11 / A12 照样全绿，
# 而真源已被污染；下一次有人把 SRC 当「干净源」复制或整目录上传就会连带脏件。
# 下面这 12 件 *-doc*.zip 是 1.0.0 / 1.0.1 / 1.0.12 期本地直发的文档版包，
# 说明.md 第二节已登记「已停用、保留不复用、不进台账」，且属唯一副本，
# 故以白名单形式冻结在册（不移动、不删除）；白名单外任何新增条目一律 FAIL。
# 注意本条只管「多了」，不管「少了」和「换了」——A13 的在册件数按实际读到件数动态生成，
# 少一件只是读数变小、判定照旧 PASS。缺失与内容被替换由下面的 A14 哈希锁定负责。
SRC_ROOT_ALLOW_DIRS = set(SLUGS)


def _src_root_allow_files():
    """真源根允许存在的历史件：8 件 1.0.0 / 1.0.1 期 + 4 件 1.0.12 期文档版包。"""
    out = set()
    for slug in ("laomeng-zhc", "laomeng-zhc-agent"):
        for ver, rev in (("1.0.0", ""), ("1.0.0", "-r2"),
                         ("1.0.1", ""), ("1.0.1", "-r3")):
            out.add(f"{slug}-{ver}-doc{rev}.zip")
    for slug in SLUGS:
        out.add(f"{slug}-1.0.12-doc.zip")
    return out


def check_src_root():
    allow_files = _src_root_allow_files()
    if not os.path.isdir(SRC):
        add("-", "A13", "真源根条目受控", False, f"真源目录不存在：{SRC}")
        return
    extra, n_dir, n_hist = [], 0, 0
    for name in sorted(os.listdir(SRC)):
        p = os.path.join(SRC, name)
        if os.path.isdir(p):
            if name in SRC_ROOT_ALLOW_DIRS:
                n_dir += 1
            else:
                extra.append(name + "/")
        elif name in allow_files:
            n_hist += 1
        else:
            extra.append(name)
    ok = not extra
    head = f"{n_dir} 个包目录 + {n_hist} 件在册历史件（白名单 {len(allow_files)} 件）"
    add("-", "A13", "真源根条目受控", ok,
        head + "，无多余条目" if ok else head + f"；未登记条目 {len(extra)} 项：{extra[:6]}")


# A14 真源历史件哈希锁定：A13 只核「名字在不在册」，不核「件还在不在、内容还是不是原件」。
# 为何要这一项：A13 的 detail 按「实际读到的在册件数」动态生成，少一件只会让读数从 12 变 11，
# 判定仍旧 PASS——即 12 件唯一副本被删掉一件、或被同名件替换成别的版本，两条机检都不会响。
# 下面按件锁定 SHA256：缺失 → FAIL（唯一副本丢失）；哈希不符 → FAIL（被替换 / 损坏）。
# 基线来源：1.0.12 四件与 上架提交单_1.0.12.md 逐件一致（说明.md 第二节 ④，2026-11-26 现算）；
# 1.0.0 / 1.0.1 期 8 件无提交单哈希记录，以 2026-12-03 盘上现存件为基线冻结（现存即唯一副本）。
SRC_ROOT_HIST_SHA = {
    "laomeng-zhc-1.0.0-doc.zip": "5BFE57FAFAB3B584157CCB1B1815F5E73E01431BFC290B01C750F16307DF06B8",
    "laomeng-zhc-1.0.0-doc-r2.zip": "8501B1768B4B36E6A3EF1E849D09A8B19771946A7697B24804AC2E7F9FC41FD7",
    "laomeng-zhc-1.0.1-doc.zip": "7429AE18BC03AE17DD1220789CAED8CBE4E982D25AF0C181F3F72074345401A3",
    "laomeng-zhc-1.0.1-doc-r3.zip": "446D871E31D499A1935141983DE1604428ED371E532E00E61B74650FA6BD0408",
    "laomeng-zhc-1.0.12-doc.zip": "E658E431DFDFE5A94702B71E9BC383461CDBB7BC4011747D065A345EEE11D1A9",
    "laomeng-zhc-agent-1.0.0-doc.zip": "4731618A80C4878AF0E9EEE405CD94AD8412DC4A624F8C387A90CC4B60DADAC3",
    "laomeng-zhc-agent-1.0.0-doc-r2.zip": "BFF35745BA28926CF682BA6F1A501F4CC941FCBE97B364ADC20F92696BE786C7",
    "laomeng-zhc-agent-1.0.1-doc.zip": "D6070F25FE17F2C4258E946810ED045D11022159F4AF45097785BFF6E97A9A9F",
    "laomeng-zhc-agent-1.0.1-doc-r3.zip": "4F5ECAAF37C4943EB48A4058A08AC37576D708F0F09A9619D1EC7B8D698732CC",
    "laomeng-zhc-agent-1.0.12-doc.zip": "9E7C79CE791754E400B8A55E710A2EAC171E6C131909E29FFB6C9DD2607AA94B",
    "laomeng-zhc-kb-1.0.12-doc.zip": "37730703498A900FC4AD71F839526405CAE2E4B1804F117B7CC067539FAF1729",
    "laomeng-zhc-tutorial-1.0.12-doc.zip": "16C5955664A21D0376CEC80D8935C9239E11B5137F155D0623B3CE59A27EC108",
}

# 基线所属渠道：这 12 件只存在于 skillhub 真源根。clawhub 真源根本无此件，
# 对它核这套基线属错误指控，故按目录名判渠道，非本渠道记「不适用」。
SRC_ROOT_HIST_CHANNEL = "skillhub"

# 已裁定永久遗失（2026-12-08 裁定）：下列 12 件经四路独立取证——本地全盘按名与按 SHA 双向扫描、
# 回收站、全部 git 历史对象（含已删除分支/不可达对象）、skillhub 平台侧按版本取件——均无回补来源。
# 其中平台侧 1.0.0 / 1.0.1 版本不存在（404），1.0.12 期 4 件平台包字节数与 SHA256 与 -doc 基线全不符，
# 属异构件，不能顶替回补。故 12 件判为「永久不可恢复」的既成事实，非待办缺陷。
#
# 裁定口径（不放宽判据、不移除基线、不伪造件）：
#   ① 本集内缺失 → 不再阻断发布，但 detail 每次运行都完整列出件数与裁定依据，红灯改常驻声明；
#   ② 本集之外缺失 → 仍判 FAIL，属非裁定范围，必须立即追查；
#   ③ 本集内某件重新出现但 SHA256 不符 → 仍判 FAIL（被替换/损坏），防止用异构件冒充原件充数；
#   ④ 基线哈希表 SRC_ROOT_HIST_SHA 一字不改，件一旦真的找回，自动回到 ① 之外的正常核验。
# 留档：分发\说明.md 39.26 节；推理\冻结\清单.json 2026-12-08 状态键。
SRC_ROOT_HIST_LOST_DECLARED = {
    "laomeng-zhc-1.0.0-doc.zip",
    "laomeng-zhc-1.0.0-doc-r2.zip",
    "laomeng-zhc-1.0.1-doc.zip",
    "laomeng-zhc-1.0.1-doc-r3.zip",
    "laomeng-zhc-1.0.12-doc.zip",
    "laomeng-zhc-agent-1.0.0-doc.zip",
    "laomeng-zhc-agent-1.0.0-doc-r2.zip",
    "laomeng-zhc-agent-1.0.1-doc.zip",
    "laomeng-zhc-agent-1.0.1-doc-r3.zip",
    "laomeng-zhc-agent-1.0.12-doc.zip",
    "laomeng-zhc-kb-1.0.12-doc.zip",
    "laomeng-zhc-tutorial-1.0.12-doc.zip",
}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def check_src_root_hash():
    # ① 基线自洽：A13 白名单与 A14 哈希表必须逐件对齐，改一处忘改另一处即报错，
    #    避免出现「白名单冻结了 12 件、哈希表只锁 11 件」这类静默少锁。
    allow = _src_root_allow_files()
    locked = set(SRC_ROOT_HIST_SHA)
    if allow != locked:
        add("-", "A14", "真源历史件哈希锁定", False,
            f"基线自身不一致：A13 白名单 {len(allow)} 件 / A14 哈希表 {len(locked)} 件；"
            f"仅白名单 {sorted(allow - locked)[:4]}；仅哈希表 {sorted(locked - allow)[:4]}")
        return
    # ①b 声明集必须落在基线内：防止「凭空声明一件不存在于基线的件已遗失」。
    stray = SRC_ROOT_HIST_LOST_DECLARED - locked
    if stray:
        add("-", "A14", "真源历史件哈希锁定", False,
            f"已裁定遗失声明集越界：{sorted(stray)[:4]} 不在 {len(locked)} 件基线内")
        return
    # ② 目录不存在优先于渠道判定：否则 --src 指向不存在的 clawhub 会被判「不适用」而漏报。
    if not os.path.isdir(SRC):
        add("-", "A14", "真源历史件哈希锁定", False, f"真源目录不存在：{SRC}")
        return
    # ③ 非本渠道不适用（记 OK 而非 SKIP：main 把 ok=False 一律计入 FAIL）。
    if os.path.basename(os.path.normpath(SRC)) != SRC_ROOT_HIST_CHANNEL:
        add("-", "A14", "真源历史件哈希锁定", True,
            f"本渠道非 {SRC_ROOT_HIST_CHANNEL} 真源根，无在册历史件基线，不适用")
        return
    # ④ 缺失分两堆：已裁定永久遗失（不阻断、常驻声明）与未声明缺失（仍 FAIL 阻断）。
    #    哈希不符不分堆，一律 FAIL：重新出现的件若不是原件，比缺失更危险，必须拦。
    miss, bad, lost = [], [], []
    for name, exp in sorted(SRC_ROOT_HIST_SHA.items()):
        p = os.path.join(SRC, name)
        if not os.path.isfile(p):
            (lost if name in SRC_ROOT_HIST_LOST_DECLARED else miss).append(name)
        elif sha256(p) != exp:
            bad.append(name)
    total = len(SRC_ROOT_HIST_SHA)
    declared = (f"其中 {len(lost)} 件为已裁定永久遗失（2026-12-08 四路取证不可回补，"
                f"登记见说明.md 39.26，不阻断发布但持续声明）")
    if not miss and not bad:
        if lost:
            add("-", "A14", "真源历史件哈希锁定", True,
                f"{total} 件在册件基线：{total - len(lost)} 件在盘且 SHA256 逐件一致；{declared}")
        else:
            add("-", "A14", "真源历史件哈希锁定", True,
                f"{total} 件在册件全在且 SHA256 逐件一致")
        return
    seg = []
    if miss:
        seg.append(f"未声明缺失 {len(miss)} 件（非裁定范围，必须追查）：{miss[:4]}")
    if bad:
        seg.append(f"哈希不符（被替换或损坏）{len(bad)} 件：{bad[:4]}")
    tail = f"；{declared}" if lost else ""
    add("-", "A14", "真源历史件哈希锁定", False, f"{total} 件在册件基线；" + "；".join(seg) + tail)


def check_same_source():
    if len(ACTIVE) < 2:
        return  # 单包场景无同源可比，直接跳过（不算 FAIL）
    for f in SAME_SOURCE:
        hs = {}
        for slug in ACTIVE:
            p = os.path.join(SRC, slug, f)
            if os.path.exists(p):
                hs[slug] = md5(p)
        uniq = set(hs.values())
        ok = len(uniq) <= 1
        add("-", "A10", f"同源校验 {f}", ok, f"{len(hs)} 包 / {len(uniq)} 个不同内容")


def check_safe_source():
    """A15：包内 scripts/安全/ 直接拷贝件必须与工程根 安全/ 同名件逐字节一致。

    根目录由 BASE（本脚本所在的 分发 目录）的父级推出，不随 --src 漂移。
    扫描范围是 分发/<渠道>/<包>/ 全渠道，而不是只看 SRC：安全目录当前只存在于
    分发/skill 渠道两包，默认 SRC 指向 skillhub 时若只看 SRC 会整组空转而失去门禁意义。
    包内不存在的件跳过——kb / tutorial 包不带 scripts，不属于缺件。
    """
    根 = os.path.dirname(BASE)
    根安全 = os.path.join(根, "安全")
    if not os.path.isdir(根安全):
        add("-", "A15", "安全目录同源校验", False, f"工程根安全目录缺失：{根安全}", level="WARN")
        return
    扫描 = 0
    for 渠道 in sorted(os.listdir(BASE)):
        渠道p = os.path.join(BASE, 渠道)
        if not os.path.isdir(渠道p) or 渠道 in ("__pycache__",):
            continue
        for slug in sorted(os.listdir(渠道p)):
            包p = os.path.join(渠道p, slug)
            if not os.path.isdir(os.path.join(包p, "scripts")):
                continue
            标签 = f"{渠道}/{slug}"
            for rel in SAFETY_SAME_SOURCE:
                p = os.path.join(包p, rel)
                if not os.path.isfile(p):
                    continue
                扫描 += 1
                名 = os.path.basename(rel)
                q = os.path.join(根安全, 名)
                if not os.path.isfile(q):
                    add(标签, "A15", f"安全件同源 {名}", False, "工程根同名件缺失，无法比对")
                    continue
                hp, hq = sha256(p), sha256(q)
                add(标签, "A15", f"安全件同源 {名}", hp == hq,
                    f"包 {os.path.getsize(p)} B / 根 {os.path.getsize(q)} B，"
                    f"摘要{'一致' if hp == hq else '不同（包内件滞后或被改动）'}")
    if 扫描 == 0:
        add("-", "A15", "安全目录同源校验", False, "全渠道未发现任何 scripts/安全 拷贝件，检查空转", level="WARN")


def main():
    global SRC, ACTIVE
    md_out = None
    a = sys.argv[1:]
    if "--src" in a:
        SRC = a[a.index("--src") + 1]
    if "--md" in a:
        md_out = a[a.index("--md") + 1]
    if "--pkgs" in a:
        i = a.index("--pkgs") + 1
        if i >= len(a) or a[i].startswith("--"):
            print("错误：--pkgs 需要逗号分隔的包名列表", file=sys.stderr)
            return 2
        want = [s.strip() for s in a[i].split(",") if s.strip()]
        unknown = [s for s in want if s not in SLUGS]
        if unknown:
            print(f"错误：未知包名 {unknown}；可选 {SLUGS}", file=sys.stderr)
            return 2
        if not want:
            print("错误：--pkgs 不能为空", file=sys.stderr)
            return 2
        ACTIVE = want
    for slug in ACTIVE:
        # 包结构被破坏（文件被删、路径错位）时，check_pkg 内部大量是直接读文件 / 求哈希，
        # 若不兜异常会直接抛到顶层：门禁崩成 Traceback、--md 报告只剩表头，
        # 读起来像「脚本坏了」而不是「包坏了」，复盘时极易误判方向。
        # 这里统一兜成一条 A00 FAIL 项，保证任何情况下都输出明确结论并阻断发布。
        try:
            check_pkg(slug)
        except Exception as e:
            import traceback
            tb = traceback.extract_tb(e.__traceback__)
            where = f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}" if tb else "?"
            add(slug, "A00", "包校验异常中断", False,
                f"{type(e).__name__} @ {where}：{e}")
    check_src_root()
    check_src_root_hash()
    check_same_source()
    check_safe_source()

    fail = [r for r in results if not r["ok"]]
    skip = [r for r in results if r["level"] == "SKIP"]
    print(f"{'包':22s}{'项':5s}{'结果':6s} 说明")
    print("-" * 96)
    for r in results:
        tag = "PASS" if r["ok"] else "FAIL"
        print(f"{r['slug']:22s}{r['code']:5s}{tag:6s} {r['name']} — {r['detail']}")
    print("-" * 96)
    print(f"合计 {len(results)} 项，FAIL {len(fail)}，SKIP {len(skip)}，结论：{'通过' if not fail else '不通过，禁止发布'}")
    # A14 常驻声明：裁定为「不阻断」不等于「不声张」。每次运行都在结论行后完整打一次，
    # 避免红灯消失后无人再记得这 12 件唯一副本已永久丢失。
    if SRC_ROOT_HIST_LOST_DECLARED:
        print(f"注意：A14 有 {len(SRC_ROOT_HIST_LOST_DECLARED)} 件真源历史件已裁定永久遗失"
              f"（2026-12-08，四路取证不可回补；不伪造、不回填；登记见分发\\说明.md 39.26）。")

    if md_out:
        lines = ["# ZHC 四包发布前一致性门禁报告", "",
                 f"- 生成时间：{datetime.datetime.now().isoformat(timespec='seconds')}",
                 f"- 真源目录：`{SRC}`",
                 f"- 结论：**{'通过' if not fail else '不通过（禁止发布）'}**（{len(results)} 项 / FAIL {len(fail)}）", "",
                 "| 包 | 项 | 结果 | 检查内容 | 说明 |", "|---|---|---|---|---|"]
        for r in results:
            lines.append(f"| {r['slug']} | {r['code']} | {'PASS' if r['ok'] else '**FAIL**'} | {r['name']} | {r['detail']} |")
        os.makedirs(os.path.dirname(os.path.abspath(md_out)), exist_ok=True)
        open(md_out, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
        print("报告已写入:", md_out)
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
