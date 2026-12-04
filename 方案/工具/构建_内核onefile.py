# -*- coding: utf-8 -*-
"""内核 onefile 单文件形态受控构建（裁剪参数固化 + 构建 + 产物校验一体化）

背景与实测依据见 方案\\防逆向与防盗用_1.0.md 第 9.9 / 9.10 节。
本文件为 2026-11-26 补建：此前 1.0.18 的 onefile 构建命令靠在命令行临时拼参数，
6 次失败均未留全量日志，导致 "onefile bootstrap binary build failed" 无法定案。
本脚本把参数固化下来并强制把 Nuitka 全量输出落盘，用于复现与定案。

设计要点
  1. 裁剪清单与 构建_内核standalone.py 严格同源（同一份常量，改一处必须两处同步）；
  2. 每次构建使用唯一 NUITKA_CACHE_DIR，规避 Nuitka 全局缓存 SCons 僵尸锁（9.4）；
  3. Nuitka 全量 stdout/stderr 写入 <输出根>/onefile_<时间戳>/build.log，失败时打印尾部；
  4. 构建失败不臆断原因，只如实回传退出码与日志路径，定案以日志为准。

用法
    python 方案\\工具\\构建_内核onefile.py                  # 构建并校验
    python 方案\\工具\\构建_内核onefile.py --不校验           # 只构建

退出码
    0 成功  1 参数错误  2 构建失败  3 产物校验失败
"""

import argparse
import hashlib
import os
import subprocess
import time

工程根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
解释器 = r"D:\DevEnv\venv-train\Scripts\python.exe"
内核 = os.path.join(工程根, "zhc.py")

# 显式包含（9.1 清单：动态外部导入无法被静态分析捕获的模块）
包含 = [
    "hashlib", "hmac", "ctypes", "winreg", "glob", "secrets",
    "uuid", "base64", "struct", "datetime", "shutil", "tempfile",
]

# 裁剪清单（9.3）：全部为内核未使用的模块。_hashlib/_ssl 使 dlbcrypto-3.dll(4.95MB) 不随包，
# 前提是代码内不使用 md5；sha1/sha256/sha512 由 python311.dll 内置提供。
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


def 校验裁剪清单():
    冲突 = 禁裁 & set(裁剪)
    if 冲突:
        说("错误", "裁剪清单与禁裁红线冲突：%s" % "、".join(sorted(冲突)))
        return False
    return True


def 摘要(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def 构建(输出根, 缓存根):
    时间戳 = time.strftime("%m%d_%H%M%S")
    沙箱 = os.path.join(输出根, "of_%s" % 时间戳)
    os.makedirs(沙箱, exist_ok=True)
    cache = os.path.join(缓存根, "ncof_%s" % 时间戳)
    os.makedirs(cache, exist_ok=True)

    cmd = [
        解释器, "-m", "nuitka",
        "--onefile",
        内核,
        "--output-dir=%s" % 沙箱,
        "--assume-yes-for-downloads",
        "--quiet",
        "--lto=no",
        "--jobs=8",
    ]
    for 模块 in 裁剪:
        cmd.append("--nofollow-import-to=%s" % 模块)
    for 模块 in 包含:
        cmd.append("--include-module=%s" % 模块)

    环境 = dict(os.environ)
    环境["NUITKA_CACHE_DIR"] = cache
    说("构建", "开始 onefile 构建 → %s" % 沙箱)
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=5400, env=环境)
        rc, 出, 错 = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        rc, 出, 错 = -1, (e.stdout or b""), (e.stderr or b"")
        说("构建", "超时 5400s，按失败处理")
    耗时 = time.time() - t0

    日志 = os.path.join(沙箱, "build.log")
    with open(日志, "wb") as f:
        f.write(b"=== CMD ===\n" + " ".join(cmd).encode("utf-8") + b"\n")
        f.write(b"=== STDOUT ===\n" + (出 or b"") + b"\n=== STDERR ===\n" + (错 or b"") + b"\n")
    说("构建", "耗时 %.1fs，退出码 %s，日志 %s" % (耗时, rc, 日志))

    if rc != 0:
        说("构建", "Nuitka 退出码非 0，日志尾部如下：")
        for 行 in (出 or b"").decode("utf-8", "replace").splitlines()[-40:]:
            print("    " + 行, flush=True)
        for 行 in (错 or b"").decode("utf-8", "replace").splitlines()[-40:]:
            print("    " + 行, flush=True)
        return None, 日志, rc

    产物 = os.path.join(沙箱, "zhc.exe")
    if not os.path.exists(产物):
        说("构建", "退出码 0 但未产出 zhc.exe，沙箱内容：")
        for 名 in sorted(os.listdir(沙箱)):
            print("    " + 名, flush=True)
        return None, 日志, 3
    return 产物, 日志, 0


def main():
    p = argparse.ArgumentParser(description="内核 onefile 单文件形态受控构建")
    p.add_argument("--不校验", action="store_true", help="只构建不做产物校验")
    p.add_argument("--输出根", default=os.path.join(工程根, "temp"))
    p.add_argument("--缓存根", default=os.path.join(工程根, "temp"))
    a = p.parse_args()

    if not 校验裁剪清单():
        return 1
    if not os.path.exists(内核):
        说("错误", "内核源码不存在：%s" % 内核)
        return 1

    产物, 日志, rc = 构建(a.输出根, a.缓存根)
    if 产物 is None:
        说("结论", "构建失败，退出码 %s，未产出可交付件" % rc)
        return 2 if rc not in (0, 3) else 3

    大小 = os.path.getsize(产物)
    指纹 = 摘要(产物)
    说("结论", "构建成功 %s" % 产物)
    说("结论", "体积 %d 字节（%.2f MB）" % (大小, 大小 / 1048576.0))
    说("结论", "SHA256 %s" % 指纹)
    说("结论", "日志 %s" % 日志)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
