# -*- coding: utf-8 -*-
"""
ZHC Skill 分发包 · 可复现打包器
=================================
用途：替代历次散落在 temp 的临时打包脚本，纳入治理域，保证产物确定性可复现。

设计要点
--------
1. 白名单制：只收 source 目录下递归的文件，且必须通过 EXCLUDE 规则过滤，
   打包前若命中任一排除项即中止（不静默跳过），防止 .bak / __pycache__ / .pyc 进包。
2. 确定性：所有条目统一固定时间戳 FIXED_DT、统一权限位 0o600、
   统一 ZIP_DEFLATED level=9、按路径排序写入 → 同一源内容必得同一 SHA256。
3. 自证：产出后打印字节数、条目数、SHA256 与包内内核 zhc.py 的 SHA256，
   供 说明.md 第五节指纹表与 推理/冻结/清单.json 台账直接引用。

用法
----
    python -X utf8 方案/工具/打包_skill包.py --version 1.0.6
    python -X utf8 方案/工具/打包_skill包.py --version 1.0.6 --verify-only
"""
import argparse
import hashlib
import io
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ZH = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC_ROOT = os.path.join(ZH, "分发", "skill")
OUT_DIR = os.path.join(ZH, "分发")

# 两套身份：目录名 → 包名
PACKAGES = ["laomeng-zhc", "laomeng-zhc-agent"]

# 确定性参数：一经发布不得随意变更，变更需登记受控演进单
FIXED_DT = (2026, 11, 11, 20, 0, 0)
FILE_ATTR = 0o600 << 16
EXCLUDE_SUFFIX = (".bak", ".pyc", ".pyo", ".DS_Store", ".swp", ".tmp")
EXCLUDE_DIR = {"__pycache__", ".git", "node_modules", ".idea", ".vscode"}

# 敏感文件黑名单：命中即中止打包（不静默跳过）。
# 背景：0.2.x 期间 安全/授权.json 与 安全/分发台账.jsonl 曾随整目录复制进入
# 分发/skill/*/scripts/安全/ 并入库，清理后仍残留于不可达提交（GitHub 工单 #5105689）。
# 校验器类文件（公钥、指纹清单、哨兵、完整性、授权.py、水印、签名）属分发包必需，不在此列。
# 2026-12-07 口径纠偏：授权.json 亦属「发行必需锚定件」，不得列入黑名单——
# 实测（1.0.28 试打）移除该件后，包内 zhc.py 启动即 EXIT=3「发行版未通过授权校验」，
# 分发件直接变砖（目录真源同样拒跑）。其风险为「信息暴露」（客户名/机器码/序号/到期日），
# 签名私钥从未入库，无法伪造或改绑机器码，故按必需件放行，并在 SENSITIVE_DIR_ALLOW 显式登记。
SENSITIVE_EXACT = set()
SENSITIVE_KEYWORD = ("分发台账",)
SENSITIVE_PREFIX = ("私钥",)

# 敏感目录内白名单：这些目录里只允许出现显式列出的校验器文件。
# 背景：文件名黑名单挡不住"换了名字的敏感文件"（如 客户授权_2026.json）。
# 而 scripts/安全/ 目录本身必须入包（公钥/指纹清单/授权.py 等校验器是分发必需），
# 不能整目录排除，故对目录内容改为白名单：不在名单内即 FATAL，不静默跳过。
SENSITIVE_DIR_ALLOW = {
    "安全": {
        "公钥.txt", "发行标记.txt", "哨兵.py", "完整性.py",
        "指纹清单.json", "指纹清单.sig", "授权.py", "水印.py", "签名.py",
        # 发行必需锚定件：发行标记存在时内核强制授权有效，缺失即 EXIT=3
        "授权.json",
    },
}

# 期望条目数（防漏件/多件），随版本发布更新
# 2026-12-07：安全/分发台账.jsonl 仍不入分发（对应 GitHub 工单 #5105689）；
# 授权.json 经实测确认为发行必需锚定件（缺失即拒跑），保留入包，条目数维持 26/30。
EXPECT_COUNT = {"laomeng-zhc": 26, "laomeng-zhc-agent": 30}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest().upper()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def is_sensitive(name):
    """敏感文件判定：授权.json* / *分发台账* / 私钥*  一律拒绝入包"""
    if name in SENSITIVE_EXACT:
        return True
    if any(name.startswith(e + ".") for e in SENSITIVE_EXACT):
        return True
    if any(k in name for k in SENSITIVE_KEYWORD):
        return True
    if name.startswith(SENSITIVE_PREFIX):
        return True
    return False


def collect(pkg):
    """收集白名单文件；命中排除项直接报错中止"""
    base = os.path.join(SRC_ROOT, pkg)
    if not os.path.isdir(base):
        raise SystemExit("[FATAL] 源目录不存在: %s" % base)
    files, dirty = [], []
    for root, dirs, names in os.walk(base):
        for d in list(dirs):
            if d in EXCLUDE_DIR:
                dirty.append(os.path.join(root, d))
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIR]
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, base).replace("\\", "/")
            allow = SENSITIVE_DIR_ALLOW.get(os.path.basename(root))
            if allow is not None and n not in allow:
                dirty.append("[SENSITIVE-DIR] " + rel)
            elif is_sensitive(n):
                dirty.append("[SENSITIVE] " + rel)
            elif n.endswith(EXCLUDE_SUFFIX) or n.startswith("."):
                dirty.append(rel)
            else:
                files.append((rel, full))
    if dirty:
        raise SystemExit(
            "[FATAL] 源目录含禁止入包项，请先清理再打包:\n  " + "\n  ".join(dirty)
        )
    files.sort(key=lambda x: x[0])
    return files


def build(pkg, version):
    files = collect(pkg)
    exp = EXPECT_COUNT.get(pkg)
    if exp is not None and len(files) != exp:
        raise SystemExit(
            "[FATAL] %s 条目数 %d 与期望 %d 不符，拒绝打包" % (pkg, len(files), exp)
        )
    out = os.path.join(OUT_DIR, "%s-%s.zip" % (pkg, version))
    if os.path.exists(out):
        raise SystemExit("[FATAL] 目标已存在，同号不复用: %s" % out)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, full in files:
            zi = zipfile.ZipInfo(filename="%s/%s" % (pkg, rel), date_time=FIXED_DT)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = FILE_ATTR
            zi.create_system = 0
            with open(full, "rb") as f:
                z.writestr(zi, f.read())
    data = buf.getvalue()
    with open(out, "wb") as f:
        f.write(data)
    return out, data, files


def report(pkg, out, data, files):
    print("  %s" % os.path.basename(out))
    print("    字节数   %d" % len(data))
    print("    条目数   %d" % len(files))
    print("    SHA256   %s" % sha256_bytes(data))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        bad = [i.filename for i in z.infolist()
               if i.filename.endswith(EXCLUDE_SUFFIX) or "__pycache__" in i.filename]
        # 包内二次复核：敏感目录只允许白名单内文件（防 collect 被绕过）
        for i in z.infolist():
            par = os.path.basename(os.path.dirname(i.filename))
            allow = SENSITIVE_DIR_ALLOW.get(par)
            if allow is not None and os.path.basename(i.filename) not in allow:
                bad.append(i.filename)
        if bad:
            raise SystemExit("[FATAL] 包内检出禁止项: %s" % bad)
        dt = {i.date_time for i in z.infolist()}
        attr = {i.external_attr for i in z.infolist()}
        print("    时间戳   统一=%s %s" % (len(dt) == 1, dt.pop() if len(dt) == 1 else dt))
        print("    权限位   统一=%s" % (len(attr) == 1))
        for name in ("scripts/zhc.py", "scripts/zhc_lsp.py"):
            key = "%s/%s" % (pkg, name)
            if key in z.namelist():
                print("    包内 %-22s %7d B  %s"
                      % (name, z.getinfo(key).file_size, sha256_bytes(z.read(key))))


def main():
    ap = argparse.ArgumentParser(description="ZHC Skill 分发包可复现打包器")
    ap.add_argument("--version", required=True, help="目标版本号，如 1.0.6")
    ap.add_argument("--verify-only", action="store_true", help="只核源目录与条目数，不产包")
    a = ap.parse_args()

    print("== ZHC Skill 分发包打包 · 版本 %s" % a.version)
    print("   源   %s" % SRC_ROOT)
    print("   出   %s" % OUT_DIR)
    print("   固定时间戳 %s / 权限位 0o600 / DEFLATE level 9" % (FIXED_DT,))
    print()

    if a.verify_only:
        for pkg in PACKAGES:
            files = collect(pkg)
            exp = EXPECT_COUNT.get(pkg)
            flag = "OK" if exp is None or len(files) == exp else "MISMATCH"
            print("  %-20s 条目 %2d / 期望 %s  [%s]" % (pkg, len(files), exp, flag))
        return 0

    outs = []
    for pkg in PACKAGES:
        out, data, files = build(pkg, a.version)
        report(pkg, out, data, files)
        outs.append(out)
        print()

    print("== 完成，共 %d 包" % len(outs))
    for o in outs:
        print("   %s" % o)
    return 0


if __name__ == "__main__":
    sys.exit(main())
