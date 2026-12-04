# -*- coding: utf-8 -*-
"""TYR-1.31 递余探不通的冷却与重探 · 真机验证

1.29 把 0.08s 的人工常数换成了探针实测，但留了个尾巴：探一次失败就把兜底挂死到进程
结束。本机 ollama 若是「先跑程序、后起服务」，整个进程都吃 0.08s，实测再也回不来。
1.31 把失败拆成拒连（短冷 15s）与超时（长冷 60s），冷却到期重探一次，探成才永久缓存。

真机要验的这些真事（不加载模型、只读本机接口）：

  ① 旋钮 —— 版本 TYR-1.31；冷拒 15s < 冷超 60s；新实例 _递余定=False、无冷却、无坏类别。
  ② 真探通 —— 本机 ollama 在跑时真打 /api/version，得到 [0.02,0.30] 内的实测值，
     说明含「实测 RTT」，之后 _递余定=True、坏类别空。
  ③ 真拒连 —— 后端指向无人监听的 127.0.0.1:1：类别「拒连」、冷 ≈15s、秒回不抛。
  ④ 冷却零成本 —— 冷却期内再取：不发请求、不白等，直接返回同一份兜底（耗时 <50ms）。
  ⑤ 到期重探 —— 把冷却拨到过去、后端换回真在跑的 ollama：「先跑程序后起服务」场景下
     15 秒后自动回到实测，而不是一辈子吃兜底。
  ⑥ 真超时 —— 本地起一个只 listen 不 accept 的 socket：连接能成、读响应超时，类别
     「超时」、长冷 ≈60s（与拒连不是同一个冷时长）。
  ⑦ 状态可查 —— 状态() 露 净测递余坏 / 净测递余冷，探成后归零。
  ⑧ 不外溢 —— 正式构造的推理器不带任何桩（_递余探 is None），真实例走真探针。
  ⑨ 收尾 —— 全程没顶模型进显存，显存仍空。

用法：python 真机验证_递余冷却.py
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.request
from typing import Any, Dict, List, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

后端 = 太易.后端
太易推理器 = 太易.太易推理器

本机 = "http://127.0.0.1:11434"
甲模 = "qwen2.5vl:7b"

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "递余冷却_真机", _戳)
os.makedirs(工作, exist_ok=True)

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def 造后端(地址: str, 名: str = "本机甲") -> Any:
    return 后端(名, "ollama", 0, "土", ("*",),
                f"{地址}/v1/chat/completions", 甲模, "", 0.0, 30.0, True)


def 联本机(路: str = "/api/version", 秒: float = 2.0) -> Tuple[bool, str]:
    """真连本机 ollama：返回 (通不通, 说明)。"""
    try:
        with urllib.request.urlopen(本机 + 路, timeout=秒) as 应:
            return True, 应.read().decode("utf-8", "replace")[:120]
    except Exception as 错:  # noqa: BLE001
        return False, f"{type(错).__name__}: {错}"


def 显存内() -> List[str]:
    try:
        with urllib.request.urlopen(本机 + "/api/ps", timeout=2) as 应:
            体 = json.loads(应.read().decode("utf-8", "replace") or "{}")
        return [str(x.get("name")) for x in (体.get("models") or [])]
    except Exception:  # noqa: BLE001
        return []


def 主() -> int:
    print("=" * 78)
    print(f"TYR-1.31 递余冷却与重探 · 真机验证　版本串={太易.版本}")
    print(f"数据目录：{工作}")
    print("=" * 78)

    # ---------- ① 旋钮与初态 ----------
    检("版本串 ≥ TYR-1.31（本脚本验的机制自 1.31 起生效，后续版本不必改脚本）",
       太易.版本 >= "TYR-1.31", 太易.版本)
    检("冷时长分档：拒连 15s < 超时 60s",
       abs(太易.递余冷拒 - 15.0) < 1e-9 and abs(太易.递余冷超 - 60.0) < 1e-9
       and 太易.递余冷拒 < 太易.递余冷超,
       f"{太易.递余冷拒}/{太易.递余冷超}")
    推初 = 太易推理器(后端表=[造后端(本机)], 允许远程=False,
                      载账路径=os.path.join(工作, "账初.json"),
                      缓存根=os.path.join(工作, "缓存初"))
    检("正式实例初态：未定、无冷却、无坏类别、探针未被桩替换",
       推初._递余定 is False and 推初._递余冷 == 0.0 and 推初._递余坏 == ""
       and 推初._递余探 is None and 推初._递余 is None,
       f"定{推初._递余定} 冷{推初._递余冷} 探{推初._递余探}")

    通, 应文 = 联本机()
    数据["本机ollama在跑"] = 通
    数据["本机version应答"] = 应文[:60]
    print(f"-- 本机 ollama 在跑：{通}（{应文[:60]}）")

    # ---------- ② 真探通（本机在跑时） ----------
    if 通:
        推真 = 太易推理器(后端表=[造后端(本机)], 允许远程=False,
                          载账路径=os.path.join(工作, "账真.json"),
                          缓存根=os.path.join(工作, "缓存真"))
        _陈 = time.perf_counter()
        余真, 说真 = 推真._递余取()
        耗时真 = time.perf_counter() - _陈
        数据["真探"] = {"余": 余真, "说": 说真, "耗时": round(耗时真, 3),
                       "样": 推真._递余样}
        检("真探通：得到区间内实测值、说明写「实测 RTT」",
          太易.递余下限 - 1e-9 <= 余真 <= 太易.递余上限 + 1e-9
           and "实测 RTT" in 说真, f"{余真} / {说真}")
        检("真探通后：已定、坏类别清空、无冷却、样数=3",
           推真._递余定 is True and 推真._递余坏 == "" and 推真._递余冷 == 0.0
           and 推真._递余样 == 3, f"样{推真._递余样} 定{推真._递余定}")
        _陈 = time.perf_counter()
        _再 = 推真._递余取()
        耗时再 = time.perf_counter() - _陈
        检("探成即永久缓存：第二次不再发包（耗时 < 探一次的十分之一）",
           _再 is 推真._递余 and 耗时再 < max(0.005, 耗时真 / 10),
           f"{耗时真:.3f}s → {耗时再:.4f}s")
        _态真 = 推真.状态()
        检("状态：探成后 净测递余冷=0、净测递余坏 空",
           float(_态真.get("净测递余冷") or 0.0) == 0.0
           and _态真.get("净测递余坏") == ""
           and _态真.get("净测递余量现") == 余真,
           f"冷{_态真.get('净测递余冷')} 坏{_态真.get('净测递余坏')!r}")
    else:
        检("真探通（本机 ollama 未启动，本条跳过不计失败）", True,
           "ollama 未在跑，真探通改由 ③ 的拒连分支代表")

    # ---------- ③ 真·不通：端口没人听 → 归「不通」、短冷 15s ----------
    # 本机（开代理与过滤规则）连 127.0.0.1 空端口不回 RST，而是挂到建连超时，故这一条的
    # 证据是「分类仍落不通 + 短冷 15s」，而不是「毫秒级 RST」。
    推拒 = 太易推理器(后端表=[造后端("http://127.0.0.1:1", "本机死")], 允许远程=False,
                      载账路径=os.path.join(工作, "账拒.json"),
                      缓存根=os.path.join(工作, "缓存拒"))
    _陈 = time.perf_counter()
    余拒, 说拒 = 推拒._递余取()
    耗时拒 = time.perf_counter() - _陈
    冷剩拒 = 推拒._递余冷 - time.monotonic()
    数据["真不通"] = {"余": 余拒, "说": 说拒, "耗时": round(耗时拒, 3),
                     "冷剩": round(冷剩拒, 2), "坏": 推拒._递余坏}
    检("真·端口不通：归类「不通」（不是「超时」）、冷 15s、回兜底且不抛",
       推拒._递余坏 == "不通" and 13.0 < 冷剩拒 <= 15.0
       and abs(余拒 - 太易.递余量) < 1e-9 and "15s 后再试" in 说拒,
       f"{说拒} / 剩 {冷剩拒:.1f}s")
    检("建连与读响应分段生效：耗时是一趟建连超时的量级，不是三趟白等",
       0.8 < 耗时拒 < 1.6, f"{耗时拒 * 1000:.0f}ms")
    检("真·不通首趟即止，样数如实记 0", 推拒._递余样 == 0, str(推拒._递余样))

    # ---------- ④ 冷却期内零成本 ----------
    _陈 = time.perf_counter()
    再拒 = 推拒._递余取()
    耗时再拒 = time.perf_counter() - _陈
    检("冷却期内再取：零发包零等待，直接拿冷却中的兜底",
       再拒 is 推拒._递余 and 耗时再拒 < 0.05 and 推拒._递余样 == 0,
       f"{耗时再拒 * 1000:.2f}ms 样{推拒._递余样}")
    _态拒 = 推拒.状态()
    检("状态露出冷却剩余与失败类别（≈15s / 不通）",
       12.0 < float(_态拒.get("净测递余冷") or 0.0) <= 15.05
       and _态拒.get("净测递余坏") == "不通",
       f"冷{_态拒.get('净测递余冷')} 坏{_态拒.get('净测递余坏')!r}")

    # ---------- ⑤ 到期重探：先跑程序后起服务 ----------
    换通 = 通   # 本机 ollama 在跑才谈得上「服务起来了」
    if 换通:
        推拒.后端表 = [造后端(本机)]
        推拒._递余冷 = time.monotonic() - 0.1   # 模拟 15 秒已过
        _陈 = time.perf_counter()
        余回, 说回 = 推拒._递余取()
        耗时回 = time.perf_counter() - _陈
        数据["到期重探"] = {"余": 余回, "说": 说回, "耗时": round(耗时回, 3),
                          "坏": 推拒._递余坏}
        检("到期重探：15 秒后自动回到实测，坏类别清空、已定",
           "实测 RTT" in 说回 and 推拒._递余定 is True and 推拒._递余坏 == ""
           and abs(余回 - 太易.递余量) > 1e-9,
           f"{余回} / {说回}")
        检("到期重探的代价只付一次：耗时接近一次真探而非每趟都付",
           耗时回 < 1.2, f"{耗时回 * 1000:.0f}ms")
    else:
        # ollama 未起：到期后仍是拒连，但冷却必须被刷新（不能一直停在过期时刻）
        推拒._递余冷 = time.monotonic() - 0.1
        _陈 = time.perf_counter()
        余回, 说回 = 推拒._递余取()
        检("到期重探（ollama 未起）：重探一次但仍是拒连，冷却被刷新到未来",
           推拒._递余坏 == "拒连" and 推拒._递余冷 - time.monotonic() > 13.0,
           f"{说回} / 剩 {推拒._递余冷 - time.monotonic():.1f}s")

    # ---------- ⑥ 真超时：长冷 60s ----------
    听 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    听.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    听.bind(("127.0.0.1", 0))
    听.listen(16)   # 只排队、不 accept：连接能成，读响应必超时
    端口 = 听.getsockname()[1]
    try:
        推超 = 太易推理器(后端表=[造后端(f"http://127.0.0.1:{端口}", "本机哑")],
                          允许远程=False,
                          载账路径=os.path.join(工作, "账超.json"),
                          缓存根=os.path.join(工作, "缓存超"))
        _陈 = time.perf_counter()
        余超, 说超 = 推超._递余取()
        耗时超 = time.perf_counter() - _陈
        冷剩超 = 推超._递余冷 - time.monotonic()
        数据["真超时"] = {"余": 余超, "说": 说超, "耗时": round(耗时超, 3),
                        "冷剩": round(冷剩超, 2), "坏": 推超._递余坏, "端口": 端口}
        检("真超时：归类「超时」、长冷 60s（不是拒连的 15s）",
           推超._递余坏 == "超时" and 57.0 < 冷剩超 <= 60.0
           and "60s 后再试" in 说超, f"{说超} / 剩 {冷剩超:.1f}s")
        检("真超时耗时约一趟探针超时（1s 量级），首趟失败即止",
           0.5 < 耗时超 < 2.5 and 推超._递余样 == 0,
           f"{耗时超:.2f}s 样{推超._递余样}")
    finally:
        听.close()

    # ---------- ⑦ 状态与轨迹口径 ----------
    检("状态两个新字段恒存在（未探过也露 0.0 / 空串）",
       "净测递余冷" in 推初.状态() and "净测递余坏" in 推初.状态()
       and float(推初.状态().get("净测递余冷") or 0.0) == 0.0
       and 推初.状态().get("净测递余坏") == "",
       f"{推初.状态().get('净测递余冷')} / {推初.状态().get('净测递余坏')!r}")

    # ---------- ⑧ 不外溢 ----------
    检("正式实例不带桩：_递余探 仍 None、_递余探一 是真方法",
       推初._递余探 is None
       and getattr(type(推初), "_递余探一", None) is not None,
       str(推初._递余探))

    # ---------- ⑨ 收尾：没顶模型进显存 ----------
    时 = 显存内()
    数据["显存内"] = 时
    检("收尾：全程没顶模型进显存", not 时, "／".join(时) if 时 else "空")

    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    print("-" * 78)
    print(f"TYR-1.31 真机验证：{过}/{总} 通过")
    if 过 != 总:
        for 名, 好, 附 in 结果:
            if not 好:
                print(f"  败：{名} | {附}")
    print("-" * 78)

    数据["结果"] = [{"名": 名, "过": 好, "附": 附} for 名, 好, 附 in 结果]
    数据["汇总"] = {"过": 过, "总": 总}
    with open(os.path.join(工作, "真机_递余冷却_结果.json"), "w", encoding="utf-8") as 文:
        json.dump(数据, 文, ensure_ascii=False, indent=2)
    return 0 if 过 == 总 else 1


if __name__ == "__main__":
    sys.exit(主())
