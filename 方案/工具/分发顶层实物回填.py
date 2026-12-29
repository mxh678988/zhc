# -*- coding: utf-8 -*-
"""分发顶层交付实物回填。

背景（39.49）：合并 / 检出面曾四度被环境后台清理整批移走 `分发/` 顶层的未跟踪交付实物
（39.44、39.46、39.47、39.49）。顶层 zip 受 `.gitignore:36 *.zip` 覆盖、不入版本库，
受控性弱于跟踪件；但 skillhub 渠道四包可由 `build_skillhub_zip.py` 从真源确定性重建，
内容可复现（仅 zip 内时间戳导致 SHA 变化，故回填只从最近一次构建目录取件，不重新出包，
以保住台账登记的那一份 SHA）。

用法：
  python -X utf8 方案\\工具\\分发顶层实物回填.py            # 只检查
  python -X utf8 方案\\工具\\分发顶层实物回填.py --write    # 缺失即从构建目录回填

判定：
  退出 0  顶层实物齐备且 SHA256 与 latest.txt 登记一致
  退出 1  存在缺失或 SHA 不符（--write 时已尽力回填缺失件，SHA 不符一律不覆盖）
  退出 2  latest.txt 或所指构建目录不可达（需重新出包，本工具不重建）
"""
import argparse
import hashlib
import io
import os
import shutil
import sys

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
分发 = os.path.join(ZHC, "分发")
LATEST = os.path.join(分发, "skillhub_cn", "build", "latest.txt")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def 读指针():
    if not os.path.isfile(LATEST):
        return None, []
    dirn, pkgs = None, []
    for 行 in io.open(LATEST, encoding="utf-8"):
        行 = 行.strip()
        if 行.startswith("dir="):
            dirn = 行.split("=", 1)[1].strip()
        elif 行.startswith("pkg="):
            段 = 行.split("=", 1)[1].split()
            项 = {"文件": 段[0]}
            for s in 段[1:]:
                if s.startswith("sha256="):
                    项["SHA256"] = s.split("=", 1)[1].strip().upper()
            项.setdefault("SHA256", "")
            pkgs.append(项)
    return dirn, pkgs


def main():
    ap = argparse.ArgumentParser(description="分发顶层交付实物在场与指纹核对")
    ap.add_argument("--write", action="store_true", help="缺失件从构建目录回填（不覆盖已有件）")
    a = ap.parse_args()

    dirn, pkgs = 读指针()
    if not dirn or not pkgs:
        print("FAIL: latest.txt 缺失或无 pkg 行：%s" % LATEST)
        return 2
    构建 = os.path.join(分发, "skillhub_cn", "build", dirn)
    if not os.path.isdir(构建):
        print("FAIL: 构建目录不可达，需重新出包：%s" % 构建)
        return 2

    问题 = 0
    for 项 in pkgs:
        名, 声明 = 项["文件"], 项.get("SHA256", "")
        目标 = os.path.join(分发, 名)
        源 = os.path.join(构建, 名)
        if not os.path.isfile(目标):
            if a.write and os.path.isfile(源):
                shutil.copy2(源, 目标)
                实 = sha(目标)
                同 = (实 == 声明)
                print("回填 %s ← build/%s（%d B / %s，%s）" % (
                    名, dirn, os.path.getsize(目标), 实,
                    "与登记一致" if 同 else "与登记不符，请复核"))
                问题 += 0 if 同 else 1
            else:
                print("缺失 %s（构建目录内%s）" % (名, "有源件，可加 --write 回填" if os.path.isfile(源) else "亦无源件"))
                问题 += 1
            continue
        实 = sha(目标)
        if 声明 and 实 != 声明:
            print("不符 %s：登记 %s… 实际 %s…（不覆盖，需人工裁定）" % (名, 声明[:12], 实[:12]))
            问题 += 1
        else:
            print("在场 %s（%d B / %s…）" % (名, os.path.getsize(目标), 实[:12]))

    print("结论：%s（%d 项问题）" % ("通过" if not 问题 else "不通过", 问题))
    return 0 if not 问题 else 1


if __name__ == "__main__":
    sys.exit(main())
