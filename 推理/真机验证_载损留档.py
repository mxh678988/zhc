# -*- coding: utf-8 -*-
"""TYR-1.33 体质台账「载损留档」· 真机验证

1.32 之前，台账损坏是静默忽略：_载入 一失败就把 _账 清空，随后任意一次 记() 都会 _落盘，
把原账原地覆盖成「只有这一笔」的新账——用户攒了几个月的成败样本一次不可逆丢光。1.33 在
损坏瞬间先把原文件整份复制成 `<主账>.坏-<时间戳>.json`，再允许正常落盘；连留档都失败
（无权限/只读/盘满）才冻结落盘（_禁落盘），宁可这轮不记盘也不覆盖原账。

真机要验的这些真事（只在临时目录里造文件，不加载模型、不碰正式台账）：

  ① 旋钮 —— 版本 TYR-1.33；新实例 载损备份=None、冻结=False、状态露两键。
  ② 真损坏真留档 —— 磁盘上写真非法 JSON：坏档落地、字节逐位一致、主账原地未动。
  ③ 命名与说明 —— 坏档与主账同目录、带 .坏- 时间戳、以 .json 收尾；说明写明另存文件名。
  ④ 坏数据零采信 —— 载入样本 0、_账 空（不拿坏行当样本）。
  ⑤ 留档后照常落盘 —— 记一笔：主账变合法 JSON、样本只记新的这一笔、坏档仍原样。
  ⑥ 原子写收尾 —— 落盘后目录里不留 *.tmp（临时文件已被 os.replace 吃掉）。
  ⑦ 反复损坏 —— 同一主账连坏两次：两份坏档并存、互不覆盖。
  ⑧ 首跑不算坏 —— 文件不存在：不留档、不冻结、说明是「首次运行」。
  ⑨ 好账不误报 —— 拿正式台账 体质台账.json 的副本载入：无备份、不冻结、样本如实、
     运行段（含落盘次数）照实接上。
  ⑩ 路径被占成目录 —— 按首次运行处理，记一笔不炸（落盘自然失败但不抛）。
  ⑪ 正式台账未被触碰 —— 验证前后 体质台账.json 的字节哈希一致。
  ⑫ 自测全绿 —— 子进程跑 --自测，项数不少于 540 且全过。

用法：python 真机验证_载损留档.py
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict, List, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

体质台账 = 太易.体质台账

_戳 = time.strftime("%m%d%H%M%S")
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(本目录)))
工作 = os.path.join(_会话根, "temp", "载损留档_真机", _戳)
os.makedirs(工作, exist_ok=True)

正式台账 = os.path.join(本目录, "体质台账.json")
坏文 = '{"版本":1,"域":{"乾":{"甲":{"成":"x","败":{,,}}}}}'.encode("utf-8")

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def 字节(路: str) -> bytes:
    try:
        with open(路, "rb") as 文:
            return 文.read()
    except OSError:
        return b""


def 写(路: str, 内: bytes) -> None:
    with open(路, "wb") as 文:
        文.write(内)


def 坏档们(目录: str, 主账名: str) -> List[str]:
    return [x for x in os.listdir(目录) if x.startswith(主账名 + ".坏-")]


def 主() -> int:
    print("=" * 78)
    print(f"TYR-1.33 台账载损留档 · 真机验证　版本串={太易.版本}")
    print(f"数据目录：{工作}")
    print("=" * 78)

    正前 = 字节(正式台账)
    数据["正式台账_前"] = {"字节": len(正前), "sha256": hashlib.sha256(正前).hexdigest()[:16]}

    # ---------- ① 旋钮与初态 ----------
    检("版本串已升到 TYR-1.33", 太易.版本 >= "TYR-1.33", 太易.版本)
    路白 = os.path.join(工作, "白账.json")
    初 = 体质台账(路白)
    检("新实例初态：无备份、不冻结、说明是首次运行",
       初.载损备份 is None and 初._禁落盘 is False
       and "首次运行" in 初.上次载入说明 and 初.落盘次数 == 0,
       初.上次载入说明)
    检("状态说明露「载损备份」「冻结落盘」两键（旧键一个不少）",
       {"台账文件", "载入", "累计样本", "落盘次数"} <= set(初.状态说明())
       and 初.状态说明().get("载损备份") is None
       and 初.状态说明().get("冻结落盘") is False,
       str(sorted(初.状态说明().keys())))

    # ---------- ② 真损坏真留档 ----------
    损根 = os.path.join(工作, "损")
    os.makedirs(损根, exist_ok=True)
    主账 = os.path.join(损根, "体质台账.json")
    写(主账, 坏文)
    台 = 体质台账(主账)
    坏档 = 台.载损备份
    数据["留档"] = {"主账": 主账, "坏档": 坏档, "说明": 台.上次载入说明}
    检("真坏账即刻留档：坏档文件真的在盘上",
       bool(坏档) and os.path.isfile(坏档), str(坏档))
    检("坏档字节与坏账逐位一致（原样复制，不重新序列化）",
       bool(坏档) and 字节(坏档) == 坏文,
       f"{len(字节(坏档)) if 坏档 else 0}B / {len(坏文)}B")
    检("主账原地未动：路径没被改名、内容仍是那份坏数据",
       os.path.isfile(主账) and 字节(主账) == 坏文, "")

    # ---------- ③ 命名与说明 ----------
    检("坏档与主账同目录、名带 .坏- 与时间戳、以 .json 收尾",
       os.path.dirname(坏档) == 损根
       and os.path.basename(坏档).startswith("体质台账.json.坏-")
       and os.path.basename(坏档).endswith(".json"),
       os.path.basename(坏档) if 坏档 else "")
    检("说明写明损坏类型与另存文件名（不静默吞掉）",
       "损坏已忽略" in 台.上次载入说明 and "原账已另存" in 台.上次载入说明
       and os.path.basename(坏档) in 台.上次载入说明, 台.上次载入说明)

    # ---------- ④ 坏数据零采信 ----------
    检("坏数据零采信：载入样本 0、账目为空",
       台.载入样本 == 0 and 台.样本总数() == 0
       and not 台.状态说明().get("载入").startswith("已载入"), "")

    # ---------- ⑤ 留档后照常落盘 ----------
    台.记("乾", "甲", True, 0.25)
    记后 = json.loads(字节(主账).decode("utf-8"))
    数据["落盘后"] = {"账": 记后, "落盘次数": 台.落盘次数}
    检("留档后照常落盘：主账变合法 JSON，只记新的这一笔",
       台.落盘次数 == 1 and 台.样本总数() == 1
       and 记后.get("域", {}).get("乾", {}).get("甲") == {"成": 1, "败": 0, "累计耗时": 0.25},
       json.dumps(记后.get("域", {}), ensure_ascii=False)[:90])
    检("落盘只写主账，坏档原样留存（取证不被后续写动）",
       字节(坏档) == 坏文, "")

    # ---------- ⑥ 原子写收尾 ----------
    残留 = [x for x in os.listdir(损根) if x.endswith(".tmp")]
    数据["残留tmp"] = 残留
    检("原子写收尾：目录里不留 *.tmp", not 残留, "／".join(残留))

    # ---------- ⑦ 反复损坏 ----------
    双根 = os.path.join(工作, "双")
    os.makedirs(双根, exist_ok=True)
    双账 = os.path.join(双根, "双坏.json")
    写(双账, 坏文)
    一 = 体质台账(双账)
    二 = 体质台账(双账)
    双档 = 坏档们(双根, "双坏.json")
    数据["双坏"] = {"一": 一.载损备份, "二": 二.载损备份, "档数": len(双档)}
    检("同一主账连坏两次：两份坏档并存、互不覆盖、内容都是原账",
       一.载损备份 != 二.载损备份 and len(双档) == 2
       and os.path.isfile(一.载损备份) and os.path.isfile(二.载损备份)
       and 字节(一.载损备份) == 坏文 and 字节(二.载损备份) == 坏文,
       f"{len(双档)} 份：{os.path.basename(一.载损备份)} / {os.path.basename(二.载损备份)}")

    # ---------- ⑧ 首跑不算坏 ----------
    新根 = os.path.join(工作, "新")
    os.makedirs(新根, exist_ok=True)
    新账 = os.path.join(新根, "新账.json")
    新台 = 体质台账(新账)
    检("首跑不算坏：不留档、不冻结、说明诚实、也没多出任何文件",
       新台.载损备份 is None and 新台._禁落盘 is False
       and "首次运行" in 新台.上次载入说明
       and not 坏档们(新根, "新账.json") and not os.path.exists(新账),
       f"目录：{os.listdir(新根)}")

    # ---------- ⑨ 好账不误报 ----------
    if 正前:
        好账 = os.path.join(工作, "好账.json")
        写(好账, 正前)
        好台 = 体质台账(好账)
        应有 = sum(int(v.get("成", 0)) + int(v.get("败", 0))
                 for 账 in (json.loads(正前.decode("utf-8")).get("域") or {}).values()
                 if isinstance(账, dict)
                 for v in 账.values() if isinstance(v, dict))
        # TYR-1.42：口径改了。1.41 及以前 _解出 从顶层取键，真账里的运行段是 "运行" 子表，
        # 于是「好账副本载入后落盘次数=0」这条断言其实是拿「接不上」当正确行为。1.42 认对子表，
        # 落盘次数照实接回副本里的值——断言改成「与副本一致」，接不上才算败。
        _解正 = json.loads(正前.decode("utf-8"))
        _运正 = _解正.get("运行") if isinstance(_解正.get("运行"), dict) else {}
        应有盘 = int(_运正.get("落盘次数", _解正.get("落盘次数", 0)) or 0)
        数据["好账"] = {"样本": 好台.样本总数(), "应有": 应有,
                        "盘次": 好台.落盘次数, "应有盘": 应有盘,
                        "说明": 好台.上次载入说明}
        检("好账不误报：无备份、不冻结、样本与 JSON 逐笔对上、运行段照实接上、坏档零产生",
           好台.载损备份 is None and 好台._禁落盘 is False
           and 好台.样本总数() == 应有 and 好台.落盘次数 == 应有盘
           and not 坏档们(工作, "好账.json"),
           f"样本 {好台.样本总数()}/{应有}｜盘次 {好台.落盘次数}/{应有盘}")
    else:
        检("好账不误报（正式台账不存在，本条跳过不计失败）", True,
           "无 体质台账.json，好账路径由离线自测用例覆盖")

    # ---------- ⑩ 路径被占成目录 ----------
    目根 = os.path.join(工作, "目")
    os.makedirs(目根, exist_ok=True)
    目账 = os.path.join(目根, "账被占成目录.json")
    os.makedirs(目账, exist_ok=True)
    目台 = 体质台账(目账)
    目台.记("乾", "甲", True, 0.1)   # 落不下去也不能炸
    检("路径被占成目录：按首次运行处理，记一笔不炸、落盘如实失败",
       目台.载损备份 is None and 目台._禁落盘 is False
       and "首次运行" in 目台.上次载入说明 and 目台.落盘次数 == 0
       and 目台.样本总数() == 1, 目台.上次载入说明)

    # ---------- ⑪ 正式台账未被触碰 ----------
    正后 = 字节(正式台账)
    数据["正式台账_后"] = {"字节": len(正后), "sha256": hashlib.sha256(正后).hexdigest()[:16]}
    检("正式台账 体质台账.json 全程未被本验证改动（哈希一致）",
       正前 == 正后,
       f"{len(正前)}B → {len(正后)}B")

    # ---------- ⑫ 自测全绿 ----------
    自 = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py"), "--自测"],
                      capture_output=True, text=True, encoding="utf-8", timeout=900)
    尾 = (自.stdout or "").strip().splitlines()
    末行 = 尾[-1] if 尾 else ""
    数据["自测"] = {"码": 自.returncode, "末行": 末行}
    检("离线自测全绿且项数涨到 540（1.32 是 527，新增 13）",
       自.returncode == 0 and "全部通过" in 末行 and "项" in 末行 and int(末行.split("（")[1].split(" 项")[0]) >= 540, 末行)

    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    print("-" * 78)
    print(f"TYR-1.33 真机验证：{过}/{总} 通过")
    if 过 != 总:
        for 名, 好, 附 in 结果:
            if not 好:
                print(f"  败：{名} | {附}")
    print("-" * 78)

    数据["结果"] = [{"名": 名, "过": 好, "附": 附} for 名, 好, 附 in 结果]
    数据["汇总"] = {"过": 过, "总": 总}
    with open(os.path.join(工作, "真机_载损留档_结果.json"), "w", encoding="utf-8") as 文:
        json.dump(数据, 文, ensure_ascii=False, indent=2)
    return 0 if 过 == 总 else 1


if __name__ == "__main__":
    sys.exit(主())
