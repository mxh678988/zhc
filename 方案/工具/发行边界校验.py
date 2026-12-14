# 发行边界校验（ZHC 生态）——把「归档不核盘」口径变成可执行的判定。
# 用法：python 方案/工具/发行边界校验.py            # 人读表格
# 机器读 JSON：python 方案/工具/发行边界校验.py --json
#
# 判定的三方：台账口径、提交单声明、磁盘实物。三者必须互相咬合，
# 任何一方单独正确都不算过——这正是 2026-12-08 口径变更后出现过的失真形态：
# 台账已登记「历史 zip 归档、不再核盘」，提交单仍写着「6 个历史 zip 保留不删、
# 删除会连坐 C08 与 C12」，而实物早已不在盘上。
#
# 真值一律现读，不含硬编码字节数、硬编码 SHA256、硬编码文件清单：
#   台账    推理/冻结/清单.json  以「归档包核盘口径_*」键为口径真值（取最新日期那一条）
#   提交单  分发/上架提交单_<版本>.md  以「二、交付件实测」表格为声明真值
#   实物    分发/*.zip  字节、条目数、SHA256、包内 scripts/安全/授权.json
# 台账或提交单一变而实物不改即 FAIL，否则检查项退化为把结论抄进代码再自己夸自己通过。
#
# 核验项：D01~D07。
#   D01 台账归档口径可解析且自洽（仍核盘 / 归档两组不相交、均非空）
#   D02 提交单声明包集合 ≡ 台账「仍核盘版本」对应身份（非 agent + agent 各一）
#   D03 当前发布件实物 ≡ 提交单声明（字节、条目数、SHA256 逐项）
#       ——mtime 不计入判定：它不是指纹字段，归档处置（复制 / 移动）会让它静默漂移，
#         拿它判红会把零字节改动的正确件判成失败。口径见 分发/说明.md 第四十一节第七点、
#         第四十二节（本轮把该口径前移到判定输出，防后人误加 mtime 比对）。
#   D04 包内 scripts/安全/授权.json 在位、两包同哈希、且 ≡ 目录真源
#   D05 归档版本不得重现于 分发/ 盘上（口径说归档，实物却还在，即矛盾）
#   D06 文档断言不得与台账口径冲突（当前件提交单 FAIL 级，说明.md 历史记录 WARN 级；
#       命中行附「追注 / 已归档 / 不再核盘 / 已失效」等标记时视为已追注，不计）
#   D07 归档版本 zip 实体不得留存于仓库盘上（判据按盘上实物收，不按 git 索引收）
#       ——D05 只看 分发/，而 .gitignore 把 /.zhc_tmp_superseded/ 整目录排除在 git 视野外，
#       「口径说已清理、实体还躺在被忽略目录里」这类矛盾在 D05 上完全不可见。
# 退出码：0 全部 PASS 或仅有 WARN；1 存在 FAIL。
# 本脚本只读，不修改任何文件。

import json
import os
import re
import sys
import hashlib
import zipfile
from pathlib import Path

仓库 = Path(__file__).resolve().parents[2]
分发 = 仓库 / "分发"
台账件 = 仓库 / "推理" / "冻结" / "清单.json"

口径键前缀 = "归档包核盘口径_"
追注标记 = ("追注", "已归档", "不再核盘", "已失效", "口径修订", "口径变更")
# 矛盾措辞：凡断言"归档版本的实体还在盘上/不能删"这类与归档不核盘相悖的写法。
# 2026-12-09（39.44.10）追补后三项「实体保留 / 保留标注 / 保留实体」：原正则只认「保留不删」，
# 于是提交单里「1.0.27 两包实体保留标注作废」这类同义断言整句逃逸——D06 报 0 冲突，
# 而盘上 1.0.27 双包早已清走。判据按语义收，不按措辞字面收。
矛盾措辞 = re.compile(r"保留不删|不得删|删除会连坐|自检降至|禁止删除|不可删|实体保留|保留标注|保留实体")

结果 = []
提示数 = 0


def 记(编号, 名称, 通过, 说明, 等级="FAIL"):
    """等级：FAIL 表示不通过即退出码 1；WARN 表示只提示不判死。"""
    结果.append({"编号": 编号, "名称": 名称, "通过": 通过,
                 "说明": 说明, "等级": 等级})


def 读口径():
    """取日期最新的归档口径块，返回 (键名, 块内容)。"""
    with open(台账件, encoding="utf-8") as f:
        清单 = json.load(f)
    候选 = [k for k in 清单 if k.startswith(口径键前缀)]
    if not 候选:
        return None, None
    候选.sort(key=lambda k: k[len(口径键前缀):])
    return 候选[-1], 清单[候选[-1]]


def 剥版本(台账号):
    """ZHC-DIST-1.0.28 -> 1.0.28"""
    m = re.search(r"(\d+\.\d+\.\d+)$", 台账号)
    return m.group(1) if m else None


def 版本序(版本):
    """按语义点分排序，避免 1.0.27 被排到 1.0.9 前面。"""
    return tuple(int(x) for x in 版本.split("."))


def 行内命中版本(行, 候选版本):
    """整段匹配，避免 1.0.25 把 1.0.2 也算命中。"""
    命中 = []
    for v in 候选版本:
        if re.search(r"(?<![\d.])" + re.escape(v) + r"(?![\d])", 行):
            命中.append(v)
    return 命中


def 算哈希(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def 包内件(路径, 尾巴):
    with zipfile.ZipFile(路径) as z:
        命中 = [n for n in z.namelist() if n.endswith(尾巴)]
        if not 命中:
            return None, 0
        return hashlib.sha256(z.read(命中[0])).hexdigest().upper(), len(z.read(命中[0]))


def 解析提交单(路径):
    """返回 {包名: {字节, 条目, sha256}} 与 授权件声明 (字节, sha256)。"""
    文本 = 路径.read_text(encoding="utf-8")
    包表 = {}
    for m in re.finditer(
            r"\|\s*`?(laomeng-zhc(?:-agent)?-\d+\.\d+\.\d+\.zip)`?\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*`?([0-9A-Fa-f]{64})`?",
            文本):
        包表[m.group(1)] = {"字节": int(m.group(2)), "条目": int(m.group(3)),
                          "sha256": m.group(4).upper()}
    授权 = None
    授权行 = None
    for 行 in 文本.splitlines():
        if "授权.json" in 行 and re.search(r"[0-9A-Fa-f]{64}", 行) and re.search(r"\d+\s*B", 行):
            授权行 = 行
            哈希 = re.search(r"([0-9A-Fa-f]{64})", 行).group(1).upper()
            字节 = re.search(r"(\d+)\s*B", 行).group(1)
            授权 = (int(字节), 哈希)
            break
    return 包表, 授权, 授权行


def 主流程():
    # ---------- D01 台账口径可解析且自洽 ----------
    键名, 块 = 读口径()
    if 块 is None:
        记("D01", "台账归档口径可解析", False,
           f"{台账件.name} 中无「{口径键前缀}*」键，无法判定发行边界口径")
        打印()
        return 1

    仍核盘 = [str(x) for x in (块.get("仍核盘版本") or [])]
    归档 = [str(x) for x in (块.get("归档版本") or [])]
    交集 = set(仍核盘) & set(归档)
    if not 仍核盘 or not 归档 or 交集:
        记("D01", "台账归档口径可解析", False,
           f"{键名}：仍核盘 {len(仍核盘)} 条 / 归档 {len(归档)} 条 / 交集 {sorted(交集) or '无'}")
        打印()
        return 1
    记("D01", "台账归档口径可解析", True,
       f"{键名}：仍核盘 {len(仍核盘)} 条 {仍核盘}、归档 {len(归档)} 条、生效 {块.get('生效')}、两组无交集")

    # ---------- D02 提交单包集合 ≡ 台账仍核盘版本 ----------
    版本集 = sorted({剥版本(x) for x in 仍核盘 if 剥版本(x)})
    if len(版本集) != 1:
        记("D02", "提交单声明包集合 ≡ 台账仍核盘版本", False,
           f"仍核盘版本对应 {len(版本集)} 个版本号 {版本集}，本脚本按单版本判定，需人工扩展")
        打印()
        return 1
    版本 = 版本集[0]
    提交单 = 分发 / f"上架提交单_{版本}.md"
    if not 提交单.exists():
        记("D02", "提交单声明包集合 ≡ 台账仍核盘版本", False,
           f"台账仍核盘 {版本}，但 {提交单.name} 不存在")
        打印()
        return 1

    包表, 授权声明, 授权行 = 解析提交单(提交单)
    期望包名 = {f"laomeng-zhc-{版本}.zip", f"laomeng-zhc-agent-{版本}.zip"}
    缺 = 期望包名 - set(包表)
    if 缺 or not 授权声明:
        记("D02", "提交单声明包集合 ≡ 台账仍核盘版本", False,
           f"{提交单.name} 解析缺项：包 {sorted(缺) or '齐'} / 授权件声明 {'无' if not 授权声明 else '有'}")
        打印()
        return 1
    记("D02", "提交单声明包集合 ≡ 台账仍核盘版本", True,
       f"台账 {版本} → 提交单声明 {sorted(期望包名)} 齐备；同单另登记对照件/作废件 {len(set(包表) - 期望包名)} 个（不计入发行边界）")

    # ---------- D03 实物 ≡ 提交单声明 ----------
    偏差 = []
    实测 = {}
    for 包名 in sorted(期望包名):
        路径 = 分发 / 包名
        if not 路径.exists():
            偏差.append(f"{包名} 盘上不存在")
            continue
        字节 = 路径.stat().st_size
        sha = 算哈希(路径)
        with zipfile.ZipFile(路径) as z:
            条目 = len([n for n in z.namelist() if not n.endswith("/")])
        实测[包名] = {"字节": 字节, "sha256": sha, "条目": 条目}
        声明 = 包表[包名]
        if 字节 != 声明["字节"]:
            偏差.append(f"{包名} 字节 {字节} ≠ 声明 {声明['字节']}")
        if sha != 声明["sha256"]:
            偏差.append(f"{包名} SHA256 {sha[:16]}… ≠ 声明 {声明['sha256'][:16]}…")
        if 条目 != 声明["条目"]:
            偏差.append(f"{包名} 条目 {条目} ≠ 声明 {声明['条目']}")
    if 偏差:
        记("D03", "当前发布件实物 ≡ 提交单声明", False, "；".join(偏差))
    else:
        记("D03", "当前发布件实物 ≡ 提交单声明", True,
           "；".join(f"{k} {v['字节']}B/{v['条目']}条/{v['sha256'][:8]}…"
                     for k, v in sorted(实测.items()))
           + "；mtime 不参与判定（非指纹字段，实物搬动即静默漂移，见说明.md 第四十一节第七点 / 第四十二节）")

    # ---------- D04 包内授权件 ≡ 目录真源 ----------
    偏差 = []
    哈希集 = {}
    for 包名 in sorted(期望包名):
        路径 = 分发 / 包名
        if not 路径.exists():
            偏差.append(f"{包名} 盘上不存在")
            continue
        sha, 长度 = 包内件(路径, "scripts/安全/授权.json")
        if sha is None:
            偏差.append(f"{包名} 包内缺 scripts/安全/授权.json")
            continue
        哈希集[包名] = sha
        根 = 包名[:-len(f"-{版本}.zip")]
        真源 = 分发 / "skill" / 根 / "scripts" / "安全" / "授权.json"
        if not 真源.exists():
            偏差.append(f"{根} 目录真源缺失 {真源.relative_to(仓库)}")
        elif 算哈希(真源) != sha:
            偏差.append(f"{根} 包内 {sha[:12]}… ≠ 目录真源 {算哈希(真源)[:12]}…")
        if 授权声明 and (长度 != 授权声明[0] or sha != 授权声明[1]):
            偏差.append(f"{包名} 授权件 {长度}B/{sha[:12]}… ≠ 提交单声明 "
                        f"{授权声明[0]}B/{授权声明[1][:12]}…")
    if len(set(哈希集.values())) > 1:
        偏差.append(f"两包授权件不同哈希：{哈希集}")
    if 偏差:
        记("D04", "包内授权件 ≡ 目录真源", False, "；".join(偏差))
    else:
        记("D04", "包内授权件 ≡ 目录真源", True,
           f"两包同哈希 {list(哈希集.values())[0][:16]}…、与目录真源逐字节一致、与提交单声明相符")

    # ---------- D05 归档版本不得重现于盘上 ----------
    重现 = []
    版本集归档 = sorted({剥版本(x) for x in 归档 if 剥版本(x)}, key=版本序)
    for v in 版本集归档:
        for 名 in (f"laomeng-zhc-{v}.zip", f"laomeng-zhc-agent-{v}.zip"):
            if (分发 / 名).exists():
                重现.append(名)
    if 重现:
        记("D05", "归档版本不得重现于盘上", False,
           f"台账登记为归档（不核盘），实物却在 分发/ 下：{重现}")
    else:
        记("D05", "归档版本不得重现于盘上", True,
           f"归档 {len(版本集归档)} 个版本号（{版本集归档[0]}～{版本集归档[-1]}）在 分发/ 下均无 zip，与口径一致")

    # ---------- D06 文档断言不得与口径冲突 ----------
    冲突 = []
    警告 = []
    for 文档, 级别 in ((提交单, "FAIL"), (分发 / "说明.md", "WARN")):
        if not 文档.exists():
            continue
        行集 = 文档.read_text(encoding="utf-8").splitlines()
        for i, 行 in enumerate(行集):
            # 引用块（> 开头）是对他处原文的转述，不是本文件的断言，不计。
            # 39.44.1 / 6.3 这类"把旧断言原样引出来说明它已失效"的写法必须放行，
            # 否则一记录问题就被自己的门禁记一笔，等于惩罚如实留档。
            if 行.lstrip().startswith(">"):
                continue
            if not 矛盾措辞.search(行):
                continue
            命中版本 = 行内命中版本(行, 版本集归档)
            if not 命中版本:
                continue
            窗口 = "\n".join(行集[i:i + 4])
            if any(标记 in 窗口 for 标记 in 追注标记):
                continue
            项 = f"{文档.name}:L{i + 1} 断言涉及归档版本 {命中版本}：「{行.strip()[:60]}…」"
            (冲突 if 级别 == "FAIL" else 警告).append(项)
    if 冲突:
        记("D06", "文档断言不得与台账口径冲突", False,
           f"当前件提交单仍与口径相悖 {len(冲突)} 处：" + "；".join(冲突))
    else:
        说明 = f"当前件提交单已无与「归档不核盘」相悖的未追注断言"
        if 警告:
            说明 += f"；说明.md 历史记录 {len(警告)} 处（追加式留档，不追溯改，仅提示）：" + "；".join(警告)
        记("D06", "文档断言不得与台账口径冲突", True, 说明)
        global 提示数
        提示数 = len(警告)

    # ---------- D07 归档版本 zip 实体不得留存于仓库盘上 ----------
    # D05 只查 分发/，看不到 .gitignore 遮住的目录。判据按盘上实物收，不按 git 索引收：
    # 凡仓库内（排除 .git）出现成对包名且版本号属归档集，即为「口径说清理、实物还在」。
    # 2026-12-09（39.44.11）实测：.zhc_tmp_superseded/1.0.11/ 下 1.0.11 双包仍在盘，
    # 而台账 2026-12-08 口径已写明「历史 zip 实体已清理」——D05 全程 0 报警，盲区由此暴露。
    包名式 = re.compile(r"^laomeng-zhc(-agent)?-(\d+\.\d+\.\d+)\.zip$")
    归档集 = set(版本集归档)
    留存 = []
    扫到 = 0
    for 当前目录, 子目录, 文件名 in os.walk(仓库):
        子目录[:] = sorted(d for d in 子目录 if d != ".git")
        for 名 in 文件名:
            m = 包名式.match(名)
            if not m:
                continue
            扫到 += 1
            if m.group(2) not in 归档集:
                continue
            路径 = Path(当前目录) / 名
            try:
                尺寸 = f"{路径.stat().st_size} B"
            except OSError:
                尺寸 = "尺寸不可读"
            留存.append(f"{路径.relative_to(仓库).as_posix()}（{尺寸}）")
    if 留存:
        记("D07", "归档版本实体不得留存于盘上", False,
           f"台账已登记归档（口径声明历史 zip 实体清理），盘上仍存 {len(留存)} 件："
           + "；".join(sorted(留存))
           + "（归档件恢复只能自渠道面现存副本反取并单独立账，不得用盘上副本顶名）")
    else:
        记("D07", "归档版本实体不得留存于盘上", True,
           f"全仓（不含 .git）递归扫出成对包名 {扫到} 件，归档 {len(归档集)} 个版本号均无实体留存")

    打印()
    return 0 if not any((not r["通过"]) and r["等级"] == "FAIL" for r in 结果) else 1


def 打印():
    作为JSON = "--json" in sys.argv
    if 作为JSON:
        精简 = []
        for r in 结果:
            项 = {"编号": r["编号"], "名称": r["名称"], "通过": r["通过"], "说明": r["说明"]}
            if not r["通过"]:
                项["级别"] = r["等级"]
            精简.append(项)
        print(json.dumps({"结果": 精简,
                          "合计": len(结果),
                          "FAIL": len([r for r in 结果 if not r["通过"] and r["等级"] == "FAIL"]),
                          "WARN": len([r for r in 结果 if not r["通过"] and r["等级"] == "WARN"]),
                          "提示": 提示数},
                         ensure_ascii=False, indent=2))
        return
    print("=" * 96)
    for r in 结果:
        if r["通过"]:
            标记 = "PASS"
        else:
            标记 = "FAIL" if r["等级"] == "FAIL" else "WARN"
        print(f"[{标记}] {r['编号']}  {r['名称']}")
        print(f"        {r['说明']}")
    print("=" * 96)
    fail = len([r for r in 结果 if not r["通过"] and r["等级"] == "FAIL"])
    warn = len([r for r in 结果 if not r["通过"] and r["等级"] == "WARN"])
    行 = f"合计 {len(结果)} 项：PASS {len(结果) - fail - warn} / WARN {warn} / FAIL {fail}"
    if 提示数:
        行 += f"（另附说明.md 历史记录提示 {提示数} 处，见 D06，不计入判定）"
    print(行)
    print(f"总体：{'通过' if fail == 0 else '未通过'}")


if __name__ == "__main__":
    sys.exit(主流程())
