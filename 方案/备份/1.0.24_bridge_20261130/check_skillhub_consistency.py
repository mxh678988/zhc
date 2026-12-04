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

# 计数基线（语言面冻结口径）
BASELINE = {"keywords": 44, "reserved": 72, "builtins": 39, "types": 11}
ERRORCODES = 39

# 完整包必须具备的文件（A7：防止静默空壳）
REQUIRED = {
    "laomeng-zhc": ["scripts/zhc.py", "scripts/桥/zhc_bridge.py", "scripts/run_noos.js",
                    "scripts/示例/基础.zc", "references/契约_1.8_全量参考.md",
                    "references/错误码表_E_1.5.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-agent": ["scripts/zhc.py", "scripts/zhc_lsp.py", "scripts/桥/zhc_bridge.py",
                          "scripts/run_noos.js", "references/LSP协议.md",
                          "references/契约_1.8_全量参考.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-kb": ["references/契约_1.8_全量参考.md", "references/知识库导航.md",
                       "references/版本与冻结口径.md", "SKILL.md", "README.md", "LICENSE.txt"],
    "laomeng-zhc-tutorial": [f"samples/第0{i}课_" for i in range(1, 8)],
}

# reference 同源组：必须逐字节一致的文件
SAME_SOURCE = ["references/快速参考.md", "references/错误码表_E_1.5.md", "references/契约_1.8_全量参考.md"]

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
    add(slug, "A3", "计数口径与基线一致", not bad_cnt, "; ".join(bad_cnt) if bad_cnt else "一致")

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
        check_pkg(slug)
    check_same_source()

    fail = [r for r in results if not r["ok"]]
    skip = [r for r in results if r["level"] == "SKIP"]
    print(f"{'包':22s}{'项':5s}{'结果':6s} 说明")
    print("-" * 96)
    for r in results:
        tag = "PASS" if r["ok"] else "FAIL"
        print(f"{r['slug']:22s}{r['code']:5s}{tag:6s} {r['name']} — {r['detail']}")
    print("-" * 96)
    print(f"合计 {len(results)} 项，FAIL {len(fail)}，SKIP {len(skip)}，结论：{'通过' if not fail else '不通过，禁止发布'}")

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
