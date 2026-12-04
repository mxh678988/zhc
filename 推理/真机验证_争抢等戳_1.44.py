# -*- coding: utf-8 -*-
"""TYR-1.44 首帧信号「认新旧」· 真机验证

1.43 在台账里修掉了「拿浮点时刻戳当身份」的错案（落盘序认领、备路等戳即清）。
同一条病根还有一处没动：争抢闸判「缓存根里这图是不是本轮新写出来的」，靠的是
`mtime >= 基时`。时钟与文件系统时间粒度一粗（Windows time.time() 约 15.6ms，
部分文件系统 mtime 只到秒），上一轮留下的旧图完全可能落在基线之后——预热线程
被它骗醒，白烧一次模型加载。

1.44 的改法是「不看绝对时间，看册子差集」：开闸时给缓存根拍一张照（相对路径 → mtime），
之后只认「册子里没有的图」或「mtime 被改过的图」。

真机要验的真事（全部临时目录，不加载模型、不碰正式台账、不碰正式缓存：
正式目录只做只读比对）：
  ① 版本 TYR-1.44。
  ② 快照只记信号目录（帧_/页_）下的图，杂物与别的目录不进册。
  ③ 旧图戳比基线还晚：12 轮连跑，新版 0 误醒；同一批样本老判据全数误判。
  ④ 开闸后真有新帧落盘：真醒，且在封顶秒内醒，不空等。
  ⑤ 边写边扫的并发：20 轮随机延迟写入全部唤醒，不漏醒不误醒。
  ⑥ 同路径被重写（mtime 变了）也算新帧。
  ⑦ 争抢档为关（超时 0）时立刻放行，不进扫描循环。
  ⑧ 正式台账与正式缓存目录全程内容一致（真机不得污染运行态）。
  ⑨ 离线自测全绿，项数不少于 767。

用法：python 真机验证_争抢等戳_1.44.py
"""
from __future__ import annotations

import hashlib
import os
import random
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

_戳 = time.strftime("%m%d%H%M%S")
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(本目录)))
工作 = os.path.join(_会话根, "temp", "争抢等戳_真机_1.44", _戳)
os.makedirs(工作, exist_ok=True)

正式台账 = os.path.join(本目录, "体质台账.json")
正式缓存 = 太易._抢根(None)


def _文件印(p: str) -> str:
    b = 字节(p)
    return hashlib.sha256(b).hexdigest() if b else ""


def _目录印(目: str) -> str:
    行: List[str] = []
    if os.path.isdir(目):
        for 层, _, 文们 in os.walk(目):
            for 文 in sorted(文们):
                全 = os.path.join(层, 文)
                行.append(f"{os.path.relpath(全, 目)}|{os.path.getsize(全)}|"
                          f"{_文件印(全)[:16]}")
    return hashlib.sha256("\n".join(行).encode("utf-8")).hexdigest()


基准台账印 = ""
基准缓存印 = ""

结果: List[Tuple[str, bool, str]] = []
_序 = [0]


def 检(名: str, 条件: bool, 附: str = "") -> None:
    _序[0] += 1
    结果.append((f"{_序[0]:02d}. {名}", bool(条件), 附))


def 字节(p: str) -> bytes:
    try:
        with open(p, "rb") as f:
            return f.read()
    except OSError:
        return b""


_PNG = b"\x89PNG\r\n\x1a\n"


def 造图(p: str, 尾: bytes = b"0") -> None:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(_PNG + 尾 * 32)


def 开闸(根: str, 基时: float, 超时: float = 0.35, 扫秒: float = 0.02) -> Any:
    return 太易.争抢闸(根, 基时=基时, 超时=超时, 扫秒=扫秒)


基准台账印 = _文件印(正式台账)      # 开跑前先拍：全程不得变动
基准缓存印 = _目录印(正式缓存)


# ── ① 版本 ──
检("① 版本升到 TYR-1.44", str(getattr(太易, "版本", "")) == "TYR-1.44",
   f"版本={getattr(太易, '版本', None)}")

# ── ② 快照只记信号图 ──
根2 = os.path.join(工作, "根2")
造图(os.path.join(根2, "帧_a", "0.jpg"))
造图(os.path.join(根2, "页_b", "1.png"))
造图(os.path.join(根2, "帧_a", "2.JPG"))
造图(os.path.join(根2, "帧_a", "note.webp"))
with open(os.path.join(根2, "帧_a", "杂.txt"), "w", encoding="utf-8") as f:
    f.write("不是图")
造图(os.path.join(根2, "别的目录", "z.jpg"))
time.sleep(0.12)
册2 = 太易._首帧快照(根2)
键2 = sorted(册2)
检("② 快照只收 帧_/页_ 下的图共 3 张", len(册2) == 3, f"键={键2}")
检("② 非图/非信号后缀不进册",
   all(not k.lower().endswith((".txt", ".webp")) for k in 键2), f"键={键2}")
检("② 前缀不符的目录不进册", all("别的目录" not in k for k in 键2), f"键={键2}")
检("② 册子记相对路径（换盘换机不影响比对）", all(not os.path.isabs(k) for k in 键2),
   f"键={键2}")
检("② 册子值是 mtime（正浮点）", all(isinstance(v, float) and v > 0 for v in 册2.values()),
   f"值={list(册2.values())}")
检("② 后缀大小写不敏感（2.JPG 进册）", any(k.endswith("2.JPG") for k in 键2), f"键={键2}")


def 摆旧图(根: str, 相对: str = os.path.join("帧_旧", "0.jpg"),
           晚于: float = 0.20) -> Tuple[float, float]:
    """摆一张「上一轮留下、mtime 却比基线还晚」的旧图，返回 (mtime, 该用的基时)。

    关键在时序：mtime 要落在「基时之后、快照拍时之前」——
      · 基时 = mtime - 0.15 → 老判据 `mtime >= 基时` 必然认它是本轮新图（病根必现）；
      · 再等 晚于+0.15s 才开闸 → 快照的拍时(now-0.05)已晚于 mtime，旧图如实进册（新版能拦住）。
    若不等这一步，旧图会落在快照 0.05s 余量内、故意不进册，那验的就不是快照差集了。
    """
    全 = os.path.join(根, 相对)
    造图(全)
    时 = time.time() + 晚于
    os.utime(全, (时, 时))
    time.sleep(晚于 + 0.15)
    return os.path.getmtime(全), 时 - 0.15


# ── ③ 旧图戳比基线还晚：新版 0 误醒，老判据全误判 ──
误醒新 = 0
误判老 = 0
细3: List[str] = []
for i in range(12):
    根3 = os.path.join(工作, "根3", f"轮{i:02d}")
    时3, 基3 = 摆旧图(根3, 晚于=0.15 + i * 0.005)   # 基线在旧图时间之前
    老中, 老说 = 太易._首帧探(根3, 基3)          # 老口径：不给册子
    册3 = 太易._首帧快照(根3)
    if 老中:
        误判老 += 1
    闸3 = 开闸(根3, 基3, 超时=0.25, 扫秒=0.02).起()
    中3, 耗3 = 闸3.等()
    闸3.停()
    if 中3:
        误醒新 += 1
    细3.append(f"轮{i:02d} 旧图mtime-基时={时3 - 基3:+.2f}s 在册={len(册3)} "
               f"老={'醒' if 老中 else '睡'} 新={'醒' if 中3 else '睡'}")
检("③ 旧图戳晚于基线时，老判据必然误判（病根坐实）", 误判老 == 12, f"{误判老}/12")
检("③ 同一批样本新版 12 轮 0 误醒", 误醒新 == 0, f"{误醒新}/12 醒")
检("③ 每轮旧图都确实进了册（不是靠余量漏掉）", all("在册=1" in x for x in 细3),
   " | ".join(细3[:3]))

# ── ④ 开闸后真有新帧落盘：真醒，不空等 ──
根4 = os.path.join(工作, "根4")
时4, 基4 = 摆旧图(根4, 晚于=0.20)
闸4 = 开闸(根4, 基4, 超时=0.60, 扫秒=0.02).起()
time.sleep(0.10)
造图(os.path.join(根4, "帧_新", "1.jpg"), b"1")
中4, 耗4 = 闸4.等()
闸4.停()
检("④ 有新帧落盘时真醒", bool(中4), f"耗={耗4:.3f}s 说明={闸4.说明}")
检("④ 在封顶秒内醒（不吃满超时）", 0 < 耗4 < 0.60, f"耗={耗4:.3f}s / 封顶 0.60s")
检("④ 醒得够快（落盘后 0.3s 内兑现）", 耗4 <= 0.30, f"耗={耗4:.3f}s")
检("④ 命中说明带得回是哪个文件", "帧_新" in str(闸4.说明 or ""), f"说明={闸4.说明}")
检("④ 醒的是新帧、不是旁边那张旧图", "帧_旧" not in str(闸4.说明 or ""), f"说明={闸4.说明}")

# ── ⑤ 边写边扫并发：20 轮随机延迟全唤醒，不漏不误 ──
漏5 = 0
误5 = 0
随5 = random.Random(1440)
细5: List[float] = []
for i in range(20):
    根5 = os.path.join(工作, "根5", f"轮{i:02d}")
    时5, 基5 = 摆旧图(根5, 晚于=0.12)
    闸5 = 开闸(根5, 基5, 超时=0.80, 扫秒=0.01).起()
    延 = 随5.uniform(0.01, 0.25)
    time.sleep(延)
    造图(os.path.join(根5, "帧_扫", f"{i}.png"), bytes([i % 250]))
    中5, 耗5 = 闸5.等()
    闸5.停()
    if not 中5:
        漏5 += 1
    elif 耗5 < 延 - 0.02 or 耗5 > 延 + 0.45:
        误5 += 1
    细5.append(round(耗5, 3))
检("⑤ 20 轮随机延迟写入全部唤醒（不漏醒）", 漏5 == 0, f"漏={漏5}/20 耗={细5}")
检("⑤ 唤醒时点跟着落盘走（早不醒、不空转）", 误5 == 0, f"越界={误5}/20")
检("⑤ 每轮都真的等到了新帧而非靠封顶", all(0 < x < 0.80 for x in 细5), f"耗={细5}")

# ── ⑥ 同路径被重写也算新帧 ──
根6 = os.path.join(工作, "根6")
同6 = os.path.join(根6, "帧_同", "1.jpg")
造图(同6, b"A")
time.sleep(0.10)
基6 = time.time() - 0.05
闸6 = 开闸(根6, 基6, 超时=0.50, 扫秒=0.01).起()
time.sleep(0.06)
中6a, 耗6a = 闸6.等()
闸6.停()
检("⑥ 只在册不动时不算新帧（不误醒）", not 中6a, f"耗={耗6a:.3f}s")

闸6b = 开闸(根6, 基6, 超时=0.60, 扫秒=0.01).起()
time.sleep(0.06)
造图(同6, b"B")            # 同一路径改写：内容是新的，路径在册子里
中6b, 耗6b = 闸6b.等()
闸6b.停()
检("⑥ 同路径被改写也算新帧", bool(中6b), f"耗={耗6b:.3f}s 说明={闸6b.说明}")

# 真正的独有能力：路径在册、mtime 却被改到更早——按时刻戳必然判「旧」，快照差集能认出它被动过
闸6c = 开闸(根6, 基6, 超时=0.50, 扫秒=0.01).起()
time.sleep(0.06)
时6c = os.path.getmtime(同6) - 30.0
os.utime(同6, (时6c, 时6c))
中6c, 耗6c = 闸6c.等()
闸6c.停()
老中6c, _ = 太易._首帧探(根6, 基6)
检("⑥ 同路径被改过、mtime 反而更早也算新帧（快照差集独有）", bool(中6c) and not 老中6c,
   f"新={'醒' if 中6c else '睡'} 老={'醒' if 老中6c else '睡'} 耗={耗6c:.3f}s")

# ── ⑦ 争抢档为关：立刻放行，不进扫描循环 ──
根7 = os.path.join(工作, "根7")
造图(os.path.join(根7, "帧_x", "0.jpg"))
闸7 = 太易.争抢闸(根7, 基时=time.time() - 0.05, 超时=0.0).起()
中7, 耗7 = 闸7.等()
闸7.停()
检("⑦ 争抢档为关时立刻放行（不空等）", (not 中7) and 耗7 < 0.10, f"耗={耗7:.3f}s")
检("⑦ 关档说明如实写明不等信号", "不等信号" in str(闸7.说明 or ""), f"说明={闸7.说明}")
检("⑦ 关档时不留下巡检线程", 闸7._线 is None, f"线={闸7._线}")

# ── ⑧ 正式运行态全程未被污染 ──
检("⑧ 正式台账内容与开跑前一致", _文件印(正式台账) == 基准台账印,
   f"印={_文件印(正式台账)[:12]}/{基准台账印[:12]}")
检("⑧ 正式缓存目录内容与开跑前一致", _目录印(正式缓存) == 基准缓存印,
   f"根={正式缓存}")

# ── ⑨ 离线自测全绿、项数不少于 767 ──
_主 = os.path.join(本目录, "太易推理.py")
_t0 = time.time()
_p = subprocess.run([sys.executable, _主, "--自测"], cwd=本目录,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    timeout=1800)
_出 = (_p.stdout or b"").decode("utf-8", "replace")
_耗9 = time.time() - _t0
import re as _re9
_m = _re9.search(r"全部通过（(\d+)\s*项", _出)
_项数 = int(_m.group(1)) if _m else 0
检("⑨ 离线自测退出码为 0", _p.returncode == 0,
   f"码={_p.returncode} 尾={( _出.strip().splitlines() or [''])[-1][:120]}")
检("⑨ 离线自测项数不少于 768（1.44 新增台账隔离一条）", _项数 >= 768,
   f"项数={_项数} 耗时={_耗9:.1f}s")
检("⑨ 自测未见「失败」字样", "失败" not in _出, f"含失败={('失败' in _出)}")
检("⑨ 自测跑完后正式台账仍一致", _文件印(正式台账) == 基准台账印, "自测不得碰正式台账")
检("⑨ 自测跑完后正式缓存仍一致", _目录印(正式缓存) == 基准缓存印, "自测不得碰正式缓存")

# ── 汇总 ──
过 = [x for x in 结果 if x[1]]
败 = [x for x in 结果 if not x[1]]
行们 = ["TYR-1.44 真机验证 · 争抢闸改动「认新旧」不靠时刻戳", "=" * 72]
for 名, 好, 附 in 结果:
    行们.append(f"{'[过]' if 好 else '[败]'} {名}" + (f"   → {附}" if 附 else ""))
行们.append("=" * 72)
行们.append(f"合计 {len(结果)} 项：过 {len(过)}，败 {len(败)}")
报告 = os.path.join(工作, "真机验证_1.44_结果.txt")
with open(报告, "w", encoding="utf-8") as f:
    f.write("\n".join(行们) + "\n")
print("\n".join(行们))
print(f"\n明细已存：{报告}")
raise SystemExit(0 if not 败 else 1)
