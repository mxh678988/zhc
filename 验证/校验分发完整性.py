# -*- coding: utf-8 -*-
"""分发完整性校验（规则族 R-G 产物完整性 / 门禁 4.6）。

判据：分发区里的每一份内核副本，必须与主内核逐字节相同。
背景：曾发生副本滞后 6233 字节、缺失全部缺陷修复却仍被当作成品发出的事故，
故把「副本 SHA256 == 主内核 SHA256」做成硬门禁，不再依赖人肉比对。

用法：
    python 验证\\校验分发完整性.py          只校验，PASS/FAIL 并返回退出码
    python 验证\\校验分发完整性.py --sync   先把副本同步为主内核（旧件备份到 temp），再校验
"""
import hashlib
import json
import os
import shutil
import sys
import time

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
主内核 = os.path.join(根, "zhc.py")
分发根 = os.path.join(根, "分发")
清单路径 = os.path.join(根, "验证", "分发完整性清单.json")
跳过目录 = {"temp", "__pycache__", ".git", "历史产物", "门禁证据"}


def 哈希(路径):
    with open(路径, "rb") as f:
        数据 = f.read()
    return hashlib.sha256(数据).hexdigest().upper(), len(数据)


def 找副本():
    结果 = []
    for 目录, 子目录, 文件 in os.walk(分发根):
        子目录[:] = [d for d in 子目录 if d not in 跳过目录]
        for f in 文件:
            if f.lower() == "zhc.py":
                结果.append(os.path.join(目录, f))
    return sorted(结果)


def 扫残留():
    """分发区不应出现 .zhc_tmp 与 __pycache__：前者是原子落盘残留，后者会随包发出。"""
    命中 = []
    for 目录, 子目录, 文件 in os.walk(分发根):
        子目录[:] = [d for d in 子目录 if d not in 跳过目录]
        for d in 子目录:
            if d == "__pycache__":
                命中.append(os.path.join(目录, d))
        for f in 文件:
            if f.endswith(".zhc_tmp"):
                命中.append(os.path.join(目录, f))
    return 命中


def 主():
    if not os.path.isfile(主内核):
        print("[FAIL] 主内核不存在：" + 主内核)
        return 1
    主哈希, 主大小 = 哈希(主内核)
    print("主内核  %s" % 主内核)
    print("        %d 字节  SHA256 %s" % (主大小, 主哈希))

    副本 = 找副本()
    if not 副本:
        print("[FAIL] 分发区未找到任何内核副本：%s" % 分发根)
        return 1

    同步 = "--sync" in sys.argv
    通过 = 0
    失败 = []
    清单 = []
    for 路径 in 副本:
        相对 = os.path.relpath(路径, 根)
        哈希值, 大小 = 哈希(路径)
        if 哈希值 == 主哈希:
            通过 += 1
            print("  [PASS] %s  %d 字节" % (相对, 大小))
        elif 同步:
            备份目录 = os.path.join(根, "temp", "分发同步备份_" + time.strftime("%Y%m%d_%H%M%S"))
            os.makedirs(备份目录, exist_ok=True)
            shutil.copy2(路径, os.path.join(备份目录, 相对.replace("\\", "_")))
            shutil.copy2(主内核, 路径)
            新哈希, 新大小 = 哈希(路径)
            if 新哈希 == 主哈希:
                通过 += 1
                print("  [同步] %s  %d -> %d 字节（旧件备份 temp\\分发同步备份_*）"
                      % (相对, 大小, 新大小))
            else:
                失败.append((相对, "同步后哈希仍不一致"))
                print("  [FAIL] %s 同步后哈希仍不一致" % 相对)
        else:
            失败.append((相对, "副本滞后 %d 字节，SHA256 与主内核不符" % (大小 - 主大小)))
            print("  [FAIL] %s  %d 字节（与主内核差 %d 字节，SHA256 不符）"
                  % (相对, 大小, 大小 - 主大小))
        清单.append({"副本": 相对, "字节": 哈希(路径)[1], "SHA256": 哈希(路径)[0]})

    残留 = 扫残留()
    临时残留 = len(残留)
    for 路径 in 残留:
        print("  [FAIL] 分发区残留：%s" % os.path.relpath(路径, 根))

    print("-" * 64)
    print("内核副本 %d 份：一致 %d，异常 %d，分发区残留 %d"
          % (len(副本), 通过, len(失败), len(残留)))

    if not 失败 and not 残留:
        with open(清单路径, "w", encoding="utf-8") as f:
            json.dump({"生成时间": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "主内核": os.path.relpath(主内核, 根),
                       "主内核字节": 主大小,
                       "主内核SHA256": 主哈希,
                       "副本": 清单}, f, ensure_ascii=False, indent=2)
        print("结果：PASS  清单已写入 %s" % os.path.relpath(清单路径, 根))
        return 0
    print("结果：FAIL  请修好上述各项后再发布")
    return 1


if __name__ == "__main__":
    sys.exit(主())
