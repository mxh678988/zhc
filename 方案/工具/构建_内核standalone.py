# -*- coding: utf-8 -*-
"""内核 standalone 目录形态受控构建（裁剪参数固化 + 构建 + 验证一体化）

背景与实测依据见 方案\\防逆向与防盗用_1.0.md 第 9.9 节。

设计要点
  1. 裁剪清单写死在本文件，不靠命令行临时拼参数，避免漏项与漂移；
  2. 裁剪白名单严格互斥于 9.1 节的必需模块清单（动态外部导入所需模块不得裁）；
  3. 每次构建使用唯一 NUITKA_CACHE_DIR，规避 Nuitka 全局缓存 SCons 僵尸锁（9.4）；
  4. 构建后自动跑验证矩阵，任一失败即以非零码退出，不产出可交付结论。

用法
    python 方案\\工具\\构建_内核standalone.py                    # 构建并验证
    python 方案\\工具\\构建_内核standalone.py --仅验证 <dist目录>  # 只验现有产物
    python 方案\\工具\\构建_内核standalone.py --不验证             # 只构建

退出码
    0 成功  1 参数错误  2 构建失败  3 验证失败
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

工程根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
解释器 = r"D:\DevEnv\venv-train\Scripts\python.exe"
内核 = os.path.join(工程根, "zhc.py")

# 显式包含（9.1 清单：动态外部导入无法被静态分析捕获的模块）
包含 = [
    "hashlib", "hmac", "ctypes", "winreg", "glob", "secrets",
    "uuid", "base64", "struct", "datetime", "shutil", "tempfile",
]

# 裁剪清单：全部为内核未使用的模块。_hashlib/_ssl 使 dlbcrypto-3.dll(4.95MB) 不再随包，
# 前提是代码内不使用 md5（Python 3.11 无内置 md5，依赖 openssl 后端）；sha1/sha256/sha512
# 由 python311.dll 内置提供，裁掉 openssl 后端不影响。
裁剪 = [
    "_hashlib", "_ssl", "ssl",
    "tkinter", "unittest", "email", "http", "urllib", "xml",
    "pydoc", "doctest", "pdb", "test", "lib2to3",
    "asyncio", "multiprocessing", "concurrent", "sqlite3",
    "decimal", "lzma", "bz2", "_socket", "html", "unicodedata",
]

# 禁裁红线（与 9.1 必需清单对齐，防止后续误加）
禁裁 = set(包含) | {
    "encodings", "codecs", "io", "os", "sys", "re", "json", "zlib",
    "argparse", "bisect", "difflib", "subprocess", "_sha256", "_sha512", "_sha1",
}


def 说(标记, 文本):
    print("[%s] %s" % (标记, 文本), flush=True)


def 跑(cmd, 超时=3600, 环境=None, 工作目录=None):
    e = dict(os.environ)
    if 环境:
        e.update(环境)
    r = subprocess.run(cmd, capture_output=True, timeout=超时, env=e, cwd=工作目录)
    return (r.returncode,
            (r.stdout or b"").decode("utf-8", "replace"),
            (r.stderr or b"").decode("utf-8", "replace"))


def 校验裁剪清单():
    冲突 = 禁裁 & set(裁剪)
    if 冲突:
        说("拦", "裁剪清单含禁裁模块：%s" % "、".join(sorted(冲突)))
        return False
    return True


def 构建(输出根, 缓存根):
    ts = time.strftime("%H%M%S")
    out = os.path.join(输出根, "sa_" + ts)
    cache = os.path.join(缓存根, "nc_" + ts)
    os.makedirs(out, exist_ok=True)
    os.makedirs(cache, exist_ok=True)

    cmd = [解释器, "-m", "nuitka", "--standalone", 内核,
           "--output-dir=%s" % out, "--assume-yes-for-downloads",
           "--quiet", "--lto=no", "--jobs=8"]
    cmd += ["--nofollow-import-to=%s" % m for m in 裁剪]
    cmd += ["--include-module=%s" % m for m in 包含]

    说("构建", "输出=%s" % out)
    说("构建", "裁剪 %d 项 / 包含 %d 项，独立缓存=%s" % (len(裁剪), len(包含), cache))
    rc, 出, 错 = 跑(cmd, 超时=3600, 环境={"NUITKA_CACHE_DIR": cache})

    log = os.path.join(输出根, "构建_%s.log" % ts)
    with open(log, "w", encoding="utf-8") as f:
        f.write(出)
        f.write("\n\n===== stderr =====\n")
        f.write(错)

    dist = os.path.join(out, "zhc.dist")
    if rc != 0 or not os.path.isdir(dist):
        说("失败", "构建未产出 dist，rc=%s，日志=%s" % (rc, log))
        print(错[-1200:], flush=True)
        return None
    return dist


def 体积(dist):
    文 = [os.path.join(dp, f) for dp, _, fs in os.walk(dist) for f in fs]
    总 = sum(os.path.getsize(p) for p in 文)
    表 = sorted(((os.path.basename(p), os.path.getsize(p)) for p in 文), key=lambda x: -x[1])
    return len(文), 总, 表


def 验证(dist, 树外=True):
    exe = os.path.join(dist, "zhc.exe")
    if not os.path.exists(exe):
        说("失败", "缺少 zhc.exe")
        return False

    def 洁净():
        return {k: v for k, v in os.environ.items() if k != "ZHC_HOME"}

    样本 = None
    for 名 in sorted(os.listdir(工程根)):
        if 名.endswith(".zc") and os.path.isfile(os.path.join(工程根, 名)):
            样本 = os.path.join(工程根, 名)
            break

    用例 = []

    def 记(名, 期望, rc, 出):
        用例.append((名, 期望, rc, 出))

    rc, 出, 错 = 跑([exe, "--版本"], 超时=300, 环境=洁净(), 工作目录=工程根)
    记("工程树内·无ZHC_HOME --版本", 0, rc, (出 or 错).strip()[:60])

    rc, 出, 错 = 跑([exe, "--版本"], 超时=300,
                   环境={"ZHC_HOME": 工程根}, 工作目录=工程根)
    记("ZHC_HOME --版本", 0, rc, (出 or 错).strip()[:60])

    if 样本:
        for 名, 参数 in (("--诊断", ["--诊断", 样本]), ("--emit-c", ["--emit-c", 样本]), ("编译源码", [样本])):
            rc, 出, 错 = 跑([exe] + 参数, 超时=600,
                           环境={"ZHC_HOME": 工程根}, 工作目录=工程根)
            摘 = (出 or 错).strip().replace("\n", " ")
            if 名 == "--emit-c":
                摘 = "含烧录宏" if "BURN" in 摘 else 摘
            记(名, 0, rc, 摘[:60])

    rc, 出, 错 = 跑([exe, "--版本"], 超时=300,
                   环境={"ZHC_HOME": 工程根}, 工作目录=os.environ.get("SystemRoot", "C:\\Windows"))
    记("外部cwd+ZHC_HOME --版本", 0, rc, (出 or 错).strip()[:60])

    if 树外:
        外 = os.path.join(os.environ.get("TEMP", r"D:\DevEnv\zhc\temp"),
                          "zhc_树外_" + time.strftime("%H%M%S"))
        try:
            os.makedirs(外, exist_ok=True)
            shutil.copytree(dist, os.path.join(外, "zhc.dist"))
            r = subprocess.run([os.path.join(外, "zhc.dist", "zhc.exe"), "--版本"],
                               capture_output=True, timeout=300, env=洁净(),
                               cwd=os.path.join(外, "zhc.dist"))
            出 = ((r.stdout or b"") + (r.stderr or b"")).decode("utf-8", "replace").strip()
            记("树外·无ZHC_HOME fail-closed", 3, r.returncode, 出[:60])
        except Exception as ex:  # 隔离目录不可用时不阻断主结论
            记("树外 fail-closed", 3, -1, "跳过：%s" % ex)

    print("", flush=True)
    全过 = True
    for 名, 期望, 实, 摘 in 用例:
        判 = "通过" if 实 == 期望 else "不一致"
        if 实 != 期望:
            全过 = False
        print("  %-4s %-28s rc=%-4s 期望=%-2s %s" % (判, 名, 实, 期望, 摘), flush=True)
    return 全过


def main():
    p = argparse.ArgumentParser(description="内核 standalone 目录形态受控构建")
    p.add_argument("--仅验证", dest="仅验证", default=None, help="只验证已有 dist 目录")
    p.add_argument("--不验证", dest="不验证", action="store_true", help="只构建不验证")
    p.add_argument("--输出根", default=os.path.join(工程根, "temp"))
    p.add_argument("--缓存根", default=os.path.join(工程根, "temp"))
    args = p.parse_args()

    if not os.path.exists(解释器):
        说("失败", "解释器不存在：%s" % 解释器)
        return 1
    if not 校验裁剪清单():
        return 1

    if args.仅验证:
        dist = args.仅验证
        说("验证", "对象=%s" % dist)
        return 0 if 验证(dist) else 3

    dist = 构建(args.输出根, args.缓存根)
    if not dist:
        return 2

    n, b, 表 = 体积(dist)
    说("体积", "%d 文件 / %.2f MB" % (n, b / 1024 / 1024))
    for 名, 字节 in 表:
        print("       %-28s %8.2f MB" % (名, 字节 / 1024 / 1024), flush=True)

    if args.不验证:
        return 0

    说("验证", "开始跑验证矩阵")
    return 0 if 验证(dist) else 3


if __name__ == "__main__":
    sys.exit(main())
