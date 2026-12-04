# -*- coding: utf-8 -*-
"""TYR-1.40 台账「半开 M/N 试探 / 硬同步代价量化」· 真机验证

1.39 把闸做成了三态（闭 / 开 / 半开），但半开那一档只放「一次」试探：写成功一次就宣布修好。
真话是——磁盘故障会反复，一次成功可能只是恰好没撞上，闸一闭又开，就是来回打摆子。
1.40 改两件事：

  · 半开 M/N —— 试探不再一次定生死，要连成 N 次（默认 2，可配 1..8）才真闭合；
              这 N 次进度随运行段入盘、跨进程接续（夹在 N-1 以内，账里存了 5 也不许当攒满）；
              中途再败立刻重开闸、进度清零、退避倍照旧加倍 —— 不许拿「已经成过 1 次」抵账。

  · 硬同步代价 —— fsync 到底多贵、值不值，此前全是嘴上说。现在把刷盘次数与耗时都记上，
              均毫秒与判语进状态（「N 次 fsync，均 X ms，合计 Y ms」），跨进程接得回；
              同步关着就不许编样本，明说「同步已关，无样本」。

真机要验的真事（全部临时目录，不加载模型、不碰正式台账）：
  ① 旋钮 —— 版本 TYR-1.40；新账 半开需成=2、进度 "0/2"、闸「闭」。
  ② 收口 —— --台账半开需成 给 3/99/0/废，分别落到 3/8/1/2，不许把闸焊死也不许崩。
  ③ 硬同步代价 —— 真跑 5 个进程各刷一次盘，计次与均毫秒都得是真数，跨进程读回不归零。
  ④ 同步关着 —— 计次 0、判语明说没有样本（不虚报代价）。
  ⑤ 跨进程 M/N —— 砸→开→等冷却→成 1 次：进度 1/2、退避倍仍保留、闸还挂「半开」；
                    再成 1 次才闭合：倍归零、闭 1 次、进度复位、试 2 次。
  ⑥ 半开再败 —— 攒了 1 次又败：进度清零、闸立刻重开、退避倍 2，不许拿旧进度抵账。
  ⑦ 正式台账 体质台账.json 全程哈希一致。
  ⑧ 自测全绿，项数不少于 697。

用法：python 真机验证_半开代价.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

_戳 = time.strftime("%m%d%H%M%S")
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(本目录)))
工作 = os.path.join(_会话根, "temp", "半开代价_真机", _戳)
os.makedirs(工作, exist_ok=True)

正式台账 = os.path.join(本目录, "体质台账.json")
探针 = os.path.join(本目录, "_探针40.py")
结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}

_洁 = {"TYR_落盘连败阈值": "", "TYR_台账备路": "", "TYR_台账锁超时": "",
       "TYR_台账锁过期": "", "TYR_台账不清备路": "", "TYR_台账硬同步": "",
       "TYR_台账验签": "", "TYR_台账流水长": "", "TYR_台账断路冷却": "",
       "TYR_台账锁让比": "", "TYR_台账锁实现": "", "TYR_台账半开需成": ""}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def 字节(路: str) -> bytes:
    try:
        with open(路, "rb") as 文:
            return 文.read()
    except OSError:
        return b""


def _环(环境: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    环 = dict(os.environ)
    环["PYTHONIOENCODING"] = "utf-8"
    for 键 in _洁:
        环.pop(键, None)
    if 环境:
        环.update(环境)
    return 环


def 跑(参数: List[str], 环境: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    子 = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py")] + 参数,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900, env=_环(环境))
    return 子.returncode, 子.stdout or "", 子.stderr or ""


def 探(路径: str, 动作: str, 需成: Optional[int] = None, 冷却: float = 0.5,
      硬同步: bool = False) -> Dict[str, Any]:
    """真起一个子进程执行一个动作，只信它打印的那行 JSON。"""
    参 = [sys.executable, 探针, 路径, 动作,
          str(需成 if 需成 is not None else 2), str(冷却), "1" if 硬同步 else "0"]
    子 = subprocess.run(参, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300, env=_环())
    出 = (子.stdout or "").strip().splitlines()
    for 行 in reversed(出):
        行 = 行.strip()
        if 行.startswith("{"):
            try:
                return json.loads(行)
            except Exception:  # noqa: BLE001
                continue
    print(f"    [诊断] 探针无输出：rc={子.returncode} err={ (子.stderr or '')[:200]!r}")
    return {}


def 态(路径: str, 额外: Optional[List[str]] = None,
      环境: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    _, 出, _ = 跑(["--状态", "--台账路径", 路径] + list(额外 or []), 环境)
    try:
        解 = json.loads(出)
        子 = 解.get("台账状态") if isinstance(解, dict) else None
        return 子 if isinstance(子, dict) else {}
    except Exception as 错:  # noqa: BLE001
        print(f"    [诊断] --状态 JSON 解析失败：{错}；stdout 前 160 字符={出[:160]!r}")
        return {}


def 堵成目录(名: str) -> str:
    路 = os.path.join(工作, 名)
    os.makedirs(路, exist_ok=True)
    return 路


def _项数(出: str) -> int:
    _m = re.search(r"（\s*(\d+)\s*项", 出 or "")
    return int(_m.group(1)) if _m else 0


def 主() -> int:
    print("=" * 78)
    print(f"TYR-1.40 半开 M/N 试探 / 硬同步代价 · 真机验证　版本串={太易.版本}")
    print(f"数据目录：{工作}")
    print("=" * 78)

    正前 = 字节(正式台账)
    数据["正式台账_前"] = {"字节": len(正前), "sha256": hashlib.sha256(正前).hexdigest()[:16]}

    # ---------- ① 旋钮 ----------
    检("版本串已升到 TYR-1.40（或更高）", 太易.版本 >= "TYR-1.40", 太易.版本)
    账1 = os.path.join(工作, "新账.json")
    态1 = 态(账1)
    检("新账初态：半开需成默认 2、进度 0/2、闸「闭」（新装不背历史包袱）",
       态1.get("半开需成") == 2 and 态1.get("半开已成") == 0
       and 态1.get("断路半开进度") == "0/2" and "闭" in str(态1.get("台账断路")),
       f"需成{态1.get('半开需成')} 进度{态1.get('断路半开进度')} "
       f"闸{态1.get('台账断路')}")

    # ---------- ② 旋钮收口 ----------
    态2 = 态(账1, ["--台账半开需成", "3"])
    检("--台账半开需成 3：要求连成 3 次才算修好，进度条跟着变 0/3",
       态2.get("半开需成") == 3 and 态2.get("断路半开进度") == "0/3",
       f"需成{态2.get('半开需成')} 进度{态2.get('断路半开进度')}")
    态2b = 态(账1, ["--台账半开需成", "99"])
    检("给 99 收口到 8：配错了最多多试几次，不把闸焊死到永远不开",
       态2b.get("半开需成") == 8, f"{态2b.get('半开需成')}")
    态2c = 态(账1, ["--台账半开需成", "0"])
    检("给 0 收口到 1：等于退回 1.39 的老口径（一次即成），老办法随时可用",
       态2c.get("半开需成") == 1 and 态2c.get("断路半开进度") == "0/1",
       f"需成{态2c.get('半开需成')}")
    _码2d, _出2d, _错2d = 跑(["--状态", "--台账路径", 账1, "--台账半开需成", "废"])
    态2d = {}
    try:
        态2d = (json.loads(_出2d).get("台账状态") or {})
    except Exception:  # noqa: BLE001
        pass
    检("给个「废」字不崩：回默认 2，命令行说错话不该让台账起不来",
       _码2d == 0 and "Traceback" not in _错2d and 态2d.get("半开需成") == 2,
       f"rc={_码2d} 需成{态2d.get('半开需成')}")

    # ---------- ③ 硬同步代价：真样本 ----------
    账3 = os.path.join(工作, "代价.json")
    _次3 = 5
    for _i3 in range(_次3):
        _码3, _出3, _错3 = 跑(["--离线", "桩问题", "--台账路径", 账3])
        if _码3 not in (0, 1) or "Traceback" in _错3:
            print(f"    [诊断] 第 {_i3} 次离线跑异常 rc={_码3} err={_错3[:120]!r}")
    态3 = 态(账3)
    _计3 = int(态3.get("硬同步计次") or 0)
    检("真跑 5 个进程各刷一次盘：硬同步计次涨到 5（不是内存里的假数，是盘上接回来的）",
       _计3 >= _次3, f"计次{_计3}")
    检("均毫秒是真数（> 0）：本机 fsync 到底多贵，现在有据可查",
       float(态3.get("硬同步均毫秒") or 0) > 0, f"均{态3.get('硬同步均毫秒')}ms")
    检("判语说人话：几次、均值、合计都在里面，人不用去猜单位",
       "次 fsync" in str(态3.get("硬同步代价"))
       and "均" in str(态3.get("硬同步代价")),
       str(态3.get("硬同步代价")))
    数据["硬同步代价"] = {"计次": _计3, "均毫秒": 态3.get("硬同步均毫秒"),
                        "判语": 态3.get("硬同步代价")}

    # ---------- ④ 同步关着不许编样本 ----------
    账4 = os.path.join(工作, "关同步.json")
    for _i4 in range(2):
        跑(["--离线", "桩问题", "--台账路径", 账4, "--台账不硬同步"])
    态4 = 态(账4, ["--台账不硬同步"])
    检("同步关着就明说「无样本」、计次 0（不拿 0 次冒充「很便宜」）",
       态4.get("台账硬同步") is False and int(态4.get("硬同步计次") or 0) == 0
       and 态4.get("硬同步代价") == "（同步已关，无样本）",
       f"同步{态4.get('台账硬同步')} 代价{态4.get('硬同步代价')}")

    # ---------- ⑤ 跨进程 M/N 主线 ----------
    账5 = os.path.join(工作, "半开主线.json")
    砸5 = 堵成目录("主线占位.json")
    _砸5 = 探(砸5, "砸", 2, 0.5)
    检("坏路径连失 3 手：闸真进「开」，进度还是 0/2（没成过就不许有进度）",
       _砸5.get("落盘") == [False, False, False] and "开" in str(_砸5.get("台账断路"))
       and _砸5.get("断路半开进度") == "0/2" and _砸5.get("断路闭") == 0,
       f"闸{_砸5.get('台账断路')} 进度{_砸5.get('断路半开进度')}")

    time.sleep(0.8)                                   # 冷却 0.5s，等它真到点
    os.rmdir(砸5)                                     # 路径腾出来：真写一遍
    _成5a = 探(砸5, "成", 2, 0.5)
    检("冷却到点放一次试探且真写成功：进度 1/2，退避倍仍留着、闸还没算修好",
       _成5a.get("落盘") is True and _成5a.get("半开已成") == 1
       and _成5a.get("断路倍") == 1 and _成5a.get("断路闭") == 0
       and _成5a.get("断路试") == 1,
       f"成{_成5a.get('半开已成')} 倍{_成5a.get('断路倍')} 闭{_成5a.get('断路闭')}")
    _看5a = 探(砸5, "看", 2, 0.5)
    检("换个进程再看：进度 1/2 接得回来（进度只活在内存里就等于没记）",
       _看5a.get("半开已成") == 1 and _看5a.get("断路半开进度") == "1/2",
       f"{_看5a.get('断路半开进度')}")
    检("这时闸仍挂「半开」——一次成功不许冒充修好（1.39 的口径在这里被推翻）",
       "半开" in str(_看5a.get("台账断路")), str(_看5a.get("台账断路")))

    _成5b = 探(砸5, "成", 2, 0.5)
    检("连成第 2 次才真闭合：退避倍归零、闭合记 1 次、进度复位、试 2 次",
       _成5b.get("落盘") is True and _成5b.get("断路闭") == 1
       and _成5b.get("断路倍") == 0 and _成5b.get("半开已成") == 0
       and _成5b.get("断路试") == 2,
       f"闭{_成5b.get('断路闭')} 倍{_成5b.get('断路倍')} 试{_成5b.get('断路试')}")
    _看5b = 探(砸5, "看", 2, 0.5)
    检("闭合后状态回「闭」，判语不诬「病」（修好了就该自己认）",
       "闭" in str(_看5b.get("台账断路"))
       and _看5b.get("落盘健康") in ("健", "疑"),
       f"闸{_看5b.get('台账断路')} 判{_看5b.get('落盘健康')}")

    # ---------- ⑥ 半开攒了一次又败：进度清零重开 ----------
    账6 = 堵成目录("半开再败.json")
    _砸6 = 探(账6, "砸", 2, 0.5)
    time.sleep(0.8)
    os.rmdir(账6)
    _成6 = 探(账6, "成", 2, 0.5)
    _前6 = _成6.get("半开已成")
    # 让下一手真切地「写不进去」，同时账本身还读得动：把账文件设成只读，os.replace 必被拒。
    # 早前是拿目录占住路径，那连账都读不出来，进程当首次运行、进度归零——测出来的不是
    # 「半开再败」而是「账根本读不到」，两件事混在一起就谁也说不清。
    os.chmod(账6, stat.S_IREAD)
    try:
        _败6 = 探(账6, "败", 2, 0.5)
    finally:
        os.chmod(账6, stat.S_IWRITE)
    _刻6 = time.time()
    检("攒了 1 次又败：进度清零、闸立刻重开、退避倍翻到 2（旧进度不许抵账）",
       _前6 == 1 and _败6.get("落盘") is False and _败6.get("半开已成") == 0
       and _败6.get("断路倍") == 2 and float(_败6.get("断路至") or 0) > _刻6,
       f"前{_前6} 后{_败6.get('半开已成')} 倍{_败6.get('断路倍')} "
       f"剩{float(_败6.get('断路至') or 0) - _刻6:.1f}s")

    # ---------- ⑦ 正式台账不许被动过 ----------
    正后 = 字节(正式台账)
    检("正式台账 体质台账.json 全程哈希一致（验证只在临时目录里折腾）",
       正前 == 正后, f"{len(正前)}B → {len(正后)}B")

    # ---------- ⑧ 自测 ----------
    码8, 出8, 错8 = 跑(["--自测"])
    _项8 = _项数(出8)
    检("离线自测全绿，项数不少于 708（本轮新增项都要算进去）",
       "全部通过" in 出8 and _项8 >= 708 and "Traceback" not in 错8,
       f"项数 {_项8}")

    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    print("-" * 78)
    print(f"合计 {过}/{总} 项通过")
    if 过 != 总:
        print("未过项：")
        for 名, 好, 附 in 结果:
            if not 好:
                print(f"  · {名} | {附}")
    数据["结果"] = [{"项": 名, "过": 好, "附": 附} for 名, 好, 附 in 结果]
    数据["合计"] = {"过": 过, "总": 总, "版本": 太易.版本, "时间": _戳}

    _出 = os.path.join(本目录, "真机验证_半开代价_结果.json")
    with open(_出, "w", encoding="utf-8") as 文:
        json.dump(数据, 文, ensure_ascii=False, indent=2)
    print(f"结果已写入：{_出}")
    return 0 if 过 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
