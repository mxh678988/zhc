#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""skillhub.cn 技能包一键打包器（ZHC 四包）。

真源目录：D:\\DevEnv\\zhc\\分发\\skillhub\\<slug>
打包规则：
  1. 自动把 .zc 源码改名为 .zc.txt（平台后缀白名单校验所需，内容零改动）；
  2. 校验平台限制：解压后 ≤ 10 MB、文件数 ≤ 200；
  3. 输出 <slug>-<内容版本>-full.zip + manifest.json + 控制台清单。

用法：
  python -X utf8 build_skillhub_zip.py                 # 输出到 分发/skillhub_cn/build/<时间戳>/
  python -X utf8 build_skillhub_zip.py --out <目录>     # 指定输出目录
  python -X utf8 build_skillhub_zip.py --verify <zip目录>  # 与已存在的包逐文件比对内容
"""
import os
import re
import sys
import json
import zipfile
import hashlib
import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "skillhub")
SLUGS = ["laomeng-zhc", "laomeng-zhc-agent", "laomeng-zhc-kb", "laomeng-zhc-tutorial"]
MAX_RAW = 10 * 1024 * 1024
MAX_FILES = 200


def content_version(slug_dir):
    """从 SKILL.md frontmatter 取版本，取不到再从 README 版本表兜底。"""
    p = os.path.join(slug_dir, "SKILL.md")
    t = open(p, encoding="utf-8").read()
    m = re.search(r"^\s*version:\s*([\d.]+)\s*$", t, re.M)
    if m:
        return m.group(1)
    p = os.path.join(slug_dir, "README.md")
    if os.path.exists(p):
        t = open(p, encoding="utf-8").read()
        m = re.search(r"(?:技能版本|Skill 版本)[^\d]{0,12}([\d.]+)", t)
        if m:
            return m.group(1)
    return "0.0.0"


# 编译产物与系统垃圾：一律不收进发布包（平台后缀白名单外，且体积会失控）
SKIP_DIRS = {"__pycache__", ".git", ".svn", ".idea", ".vscode", ".pytest_cache"}
SKIP_EXT = {".exe", ".pdb", ".dll", ".obj", ".o", ".lib", ".exp", ".ilk",
            ".pyc", ".pyo", ".log", ".tmp", ".bak", ".zip"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}


def collect(slug):
    root = os.path.join(SRC, slug)
    if not os.path.isdir(root):
        raise SystemExit(f"真源目录不存在: {root}")
    items = []
    skipped = []
    renamed = []
    for dp, dns, fs in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for f in sorted(fs):
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, root).replace("\\", "/")
            arc = f"{slug}/{rel}"
            if os.path.splitext(f)[1].lower() in SKIP_EXT or f in SKIP_NAMES:
                skipped.append(arc)
                continue
            if arc.endswith(".zc"):
                arc += ".txt"
                renamed.append((f"{slug}/{rel}", arc))
            items.append((full, arc))
    return items, skipped, renamed


def _source_file_total(slug):
    """真源目录文件总数（同样按下发口径排除 SKIP_DIRS），用于条目数守恒断言。"""
    root = os.path.join(SRC, slug)
    c = 0
    for dp, dns, fs in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        c += len(fs)
    return c


def audit_zip_vs_source(slug, items, zp):
    """出包后自证：zip 内条目必须与真源逐字节一致，且条目集合与预期完全相等。

    为何需要这一步：一致性门禁只审**真源目录**，不审**出包产物**。
    一旦 collect() 漏收（新增子目录被 SKIP_DIRS 误伤、os.walk 被过滤掉）、
    或改名产生撞名覆盖，门禁全绿而 zip 已经残缺，且下游无人比对。
    故在此把「打包器自证」补齐：漏收 / 多收 / 内容不符 任一非空即拒绝出包。
    """
    expect = {}
    for full, arc in items:
        with open(full, "rb") as fh:
            expect[arc] = fh.read()
    with zipfile.ZipFile(zp) as zf:
        got = {i.filename: zf.read(i.filename) for i in zf.infolist()}
    problems = []
    only_expect = sorted(set(expect) - set(got))
    only_got = sorted(set(got) - set(expect))
    diff = sorted(k for k in set(expect) & set(got) if expect[k] != got[k])
    if only_expect:
        problems.append(f"漏收 {len(only_expect)} 件: {only_expect[:5]}")
    if only_got:
        problems.append(f"多收 {len(only_got)} 件: {only_got[:5]}")
    if diff:
        problems.append(f"内容不符 {len(diff)} 件: {diff[:5]}")
    return problems


def build(slug, out_dir):
    root = os.path.join(SRC, slug)
    ver = content_version(root)
    items, skipped, renamed = collect(slug)
    # 改名撞名检查：.zc → .zc.txt 若与真源已有的同名 .zc.txt 相撞，后写覆盖前者且无感
    arcs = [a for _, a in items]
    collisions = sorted({a for a in arcs if arcs.count(a) > 1})
    if collisions:
        raise SystemExit(f"[{slug}] 条目撞名，拒绝出包: {collisions}")
    # 条目数守恒：收进来的 + 被排除的 必须等于真源文件总数
    total = _source_file_total(slug)
    if len(items) + len(skipped) != total:
        raise SystemExit(
            f"[{slug}] 条目数不守恒：收 {len(items)} + 排除 {len(skipped)} != 真源 {total}")
    zp = os.path.join(out_dir, f"{slug}-{ver}-full.zip")
    raw_total = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
        for full, arc in items:
            zf.write(full, arc)
            raw_total += os.path.getsize(full)
    n = len(items)
    if raw_total > MAX_RAW:
        raise SystemExit(f"[{slug}] 解压体积 {raw_total} 超限 {MAX_RAW}")
    if n > MAX_FILES:
        raise SystemExit(f"[{slug}] 文件数 {n} 超限 {MAX_FILES}")
    with zipfile.ZipFile(zp) as zf:
        if zf.testzip():
            raise SystemExit(f"[{slug}] zip 自检失败")
    problems = audit_zip_vs_source(slug, items, zp)
    if problems:
        raise SystemExit(f"[{slug}] 出包回验不通过，拒绝出包: " + "; ".join(problems))
    data = open(zp, "rb").read()
    rec = {
        "slug": slug,
        "content_version": ver,
        "zip": os.path.basename(zp),
        "zip_bytes": len(data),
        "raw_bytes": raw_total,
        "files": n,
        "sha256": hashlib.sha256(data).hexdigest().upper(),
        "verified_against_source": True,
        "src_file_total": total,
        "renamed_zc": len(renamed),
        "skipped": skipped,
        "entries": [a for _, a in items],
    }
    return rec, zp


def verify(built_zip, ref_dir):
    """built_zip 与 ref_dir 下同名包逐文件比对（比内容不比时间戳）。"""
    name = os.path.basename(built_zip)
    ref = os.path.join(ref_dir, name)
    if not os.path.exists(ref):
        return f"{name}: 参照包不存在，跳过"
    def snap(p):
        with zipfile.ZipFile(p) as zf:
            return {i.filename: hashlib.md5(zf.read(i.filename)).hexdigest() for i in zf.infolist()}
    a, b = snap(built_zip), snap(ref)
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    diff = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    if not (only_a or only_b or diff):
        return f"{name}: 内容一致（{len(a)} 文件）"
    return f"{name}: 差异 -> 仅新包{only_a} 仅旧包{only_b} 内容不同{diff}"


def _run_gate(out_dir):
    """出包前强制过一致性门禁，并把门禁结论落盘（gate.md / gate.log）供发布追溯。

    为何要落盘：门禁原先只把结论打到控制台，出包目录里没有任何「这四包是过了
    50 项门禁才出的」证据，事后复盘只能靠人回忆。故把报告、退出码、脚本指纹
    一并写进出包目录，并登记进 manifest.json 的 gate 字段。
    """
    import subprocess
    gate = os.path.join(BASE, "check_skillhub_consistency.py")
    md = os.path.join(out_dir, "gate.md")
    print("=== 出包前门禁 check_skillhub_consistency.py ===")
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", gate, "--src", SRC, "--md", md],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = (proc.stdout or "") + (proc.stderr or "")
    with open(os.path.join(out_dir, "gate.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# gate at {datetime.datetime.now().isoformat(timespec='seconds')}\n")
        fh.write(f"# rc={proc.returncode}\n")
        fh.write(log)
    print(log)
    md_text = ""
    if os.path.exists(md):
        with open(md, encoding="utf-8") as fh:
            md_text = fh.read()
    info = {
        "rc": proc.returncode,
        "md": os.path.basename(md) if os.path.exists(md) else None,
        "log": "gate.log",
        "script_sha256": hashlib.sha256(open(gate, "rb").read()).hexdigest().upper(),
    }
    # 结论只认「合计 N 项，FAIL n，SKIP n」这一行；宽松正则会把项数错抓成 FAIL 的 0
    for _t in (md_text, log):
        m = re.search(r"合计\s*(\d+)\s*项\s*[，,]\s*FAIL\s*(\d+)\s*[，,]\s*SKIP\s*(\d+)", _t)
        if m:
            info["items"] = int(m.group(1))
            info["FAIL"] = int(m.group(2))
            info["SKIP"] = int(m.group(3))
            break
    else:
        info["items"] = info["FAIL"] = info["SKIP"] = None
    return info


def _write_latest(out_dir, records, gate_info):
    """仅在默认 build 根下出包时刷新 latest.txt，标出「哪个目录是当前包」。

    不删除任何历史 build 目录（删除须人工走回收站），只解决「哪个是最新」不可读的问题。
    """
    build_root = os.path.join(BASE, "skillhub_cn", "build")
    if os.path.normcase(os.path.dirname(os.path.abspath(out_dir))) != os.path.normcase(build_root):
        return None
    # 守卫（A15）：只有门禁真跑通（rc == 0）的产物才配占用 latest 指针。
    # 否则一次 --no-gate 调试出包就会把「当前包」指向未过 A11~A14 的产物，
    # 而原指针被覆盖后不可追回 —— 属于不可逆损失，必须在写入前拦下。
    if gate_info.get("rc") != 0:
        print("提示：本次产物未经门禁通过（gate.rc=%r），不刷新 latest.txt，当前指针保持不变。"
              % (gate_info.get("rc"),))
        return None
    lines = [
        "# 由 build_skillhub_zip.py 自动生成，仅指向最近一次出包目录（记录，非符号链接）",
        f"dir={os.path.basename(os.path.abspath(out_dir))}",
        f"built_at={datetime.datetime.now().isoformat(timespec='seconds')}",
        f"gate_rc={gate_info.get('rc')}",
        f"gate_fail={gate_info.get('FAIL')}",
        f"gate_skip={gate_info.get('SKIP')}",
    ]
    for r in records:
        lines.append(f"pkg={r['zip']} ver={r['content_version']} sha256={r['sha256']}")
    p = os.path.join(build_root, "latest.txt")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return p


def main():
    args = sys.argv[1:]
    out_dir = None
    ref_dir = None
    i = 0
    while i < len(args):
        if args[i] == "--no-gate":
            i += 1
        elif args[i] == "--out":
            out_dir = args[i + 1]; i += 2
        elif args[i] == "--verify":
            ref_dir = args[i + 1]; i += 2
        else:
            raise SystemExit(f"未知参数: {args[i]}")
    # 守卫（A15）：--no-gate 只能出到显式指定的调试目录，不得占用 skillhub_cn/build 出包区。
    # 否则无门禁产物会顶着合法目录名混进发布链路，且 build 目录下全是「已过门禁」的历史包，
    # 事后无法从目录名分辨哪个是脏包。
    if "--no-gate" in args:
        build_root = os.path.join(BASE, "skillhub_cn", "build")
        if out_dir is None:
            raise SystemExit("--no-gate 仅供调试，必须显式 --out 指定临时目录；"
                             "不得使用 skillhub_cn/build 默认出包区。")
        try:
            inside = (os.path.normcase(os.path.commonpath([os.path.abspath(out_dir),
                                                           os.path.abspath(build_root)]))
                      == os.path.normcase(os.path.abspath(build_root)))
        except ValueError:
            inside = False
        if inside:
            raise SystemExit(f"--no-gate 出包目录不得位于 {build_root} 之下（当前：{out_dir}）；"
                             "请改用临时目录。")
    # 输出目录先定：门禁报告要落进出包目录，不能再等门禁跑完才解析（原顺序会导致报告无处可写）
    if out_dir is None:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = os.path.join(BASE, "skillhub_cn", "build", stamp)
    os.makedirs(out_dir, exist_ok=True)

    # 出包前强制过一致性门禁，任何 FAIL 一律拒绝打包（--no-gate 仅供调试）
    if "--no-gate" not in args:
        gate_info = _run_gate(out_dir)
        if gate_info["rc"] != 0:
            raise SystemExit(f"门禁不通过，已拒绝打包。门禁报告见 {out_dir}")
        print("")
    else:
        gate_info = {"rc": None, "skipped": "--no-gate"}
        print("注意：本次以 --no-gate 跳过门禁，产物不具备发布资格，"
              "manifest.publishable=false，且不会刷新 latest.txt。\n")

    records, zips = [], []
    for slug in SLUGS:
        rec, zp = build(slug, out_dir)
        records.append(rec); zips.append(zp)

    manifest = {"built_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "source": SRC,
                "gate": gate_info,
                # publishable 供下游脚本机判，避免只靠 gate.rc 是 null 还是 0 去猜
                "publishable": bool(gate_info.get("rc") == 0),
                "packages": records}
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)

    print(f"输出目录: {out_dir}\n")
    print(f"{'包':34s}{'内容版本':10s}{'文件':>4s}{'zip B':>9s}{'raw B':>9s}  SHA256(32)")
    for r in records:
        print(f"{r['zip']:34s}{r['content_version']:10s}{r['files']:>4d}{r['zip_bytes']:>9d}{r['raw_bytes']:>9d}  {r['sha256'][:32]}")
        print(f"  回验: 与真源逐字节一致（{r['files']} 条目 / 真源 {r['src_file_total']} 件 / .zc 改名 {r['renamed_zc']} 件）")
        if r["skipped"]:
            print(f"  -- 已排除编译产物/垃圾 {len(r['skipped'])} 件: {r['skipped']}")

    if ref_dir:
        print("\n=== 与参照包比对 ===")
        for zp in zips:
            print(" ", verify(zp, ref_dir))
    latest = _write_latest(out_dir, records, gate_info)
    if latest:
        print(f"\n最新指针: {latest}")
        print(f"  dir={os.path.basename(os.path.abspath(out_dir))}  gate_rc={gate_info.get('rc')}"
              f"  FAIL={gate_info.get('FAIL')}  SKIP={gate_info.get('SKIP')}")
    print("\n完成。平台限制：解压 ≤10MB / 文件 ≤200，本轮全部通过。")


if __name__ == "__main__":
    main()
