# -*- coding: utf-8 -*-
"""TYR-1.32 递余探针冷却的指数退避 · 真机验证

1.31 修好了「探不通就一探定终身」，但冷时长还是死值：不通恒 15s、超时恒 60s。ollama 整晚
不起，进程就整晚每 15s 白付一趟探针；真卡死时又每 60s 去惊一次。1.32 按连续失败次数翻倍
退避（封顶 300s），探成一笔即归零。

真机要验的这些真事（不加载模型、只读本机接口）：

  ① 旋钮 —— 版本 TYR-1.32；退倍 2、封顶 300；新实例 _递余败=0。
  ② 真拒连连败 —— 后端指 127.0.0.1:1（无人监听）：连败 3 趟冷 15→30→60，话术写「连第 N 次」。
  ③ 冷却零成本 —— 冷却期内再取：不发请求、不白等，连败次数不涨（被叫醒不算失败）。
  ④ 退到顶 —— 再连败 3 趟：120→240→300 封顶，之后不再加。
  ⑤ 真超时退避 —— 只 listen 不 accept 的 socket：首趟 60s、第二趟 120s（与拒连档不同）。
  ⑥ 探成归零 —— 本机 ollama 在跑时真探通：连败清零、冷却归零，之后再失败从 15s 重起。
  ⑦ 关退避 —— 预热退避=1：真拒连连败三趟恒 15s，话术不提退避（等价 1.31）。
  ⑧ 状态可查 —— 净测递余败 / 退倍 / 退封 / 退下。
  ⑨ 不外溢、不顶模型进显存。

用法：python 真机验证_递余退避.py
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
工作 = os.path.join(_会话根, "temp", "递余退避_真机", _戳)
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


def 拨冷(推: Any) -> None:
    """把冷却拨到过去，模拟「等够了，该重探了」。"""
    推._递余冷 = time.monotonic() - 0.1


def 主() -> int:
    print("=" * 78)
    print(f"TYR-1.32 递余冷却退避 · 真机验证　版本串={太易.版本}")
    print(f"数据目录：{工作}")
    print("=" * 78)

    # ---------- ① 旋钮与初态 ----------
    检("版本串 ≥ TYR-1.32（本脚本验的机制自 1.32 起生效，后续版本不必改脚本）",
       太易.版本 >= "TYR-1.32", 太易.版本)
    检("退避旋钮：倍 2、封顶 300s，且封顶高于两档基冷",
       abs(太易.递余退倍 - 2.0) < 1e-9 and abs(太易.递余退封 - 300.0) < 1e-9
       and 太易.递余退封 > 太易.递余冷超 > 太易.递余冷拒,
       f"{太易.递余退倍}/{太易.递余退封}")
    推初 = 太易推理器(后端表=[造后端(本机)], 允许远程=False,
                      载账路径=os.path.join(工作, "账初.json"),
                      缓存根=os.path.join(工作, "缓存初"))
    检("正式实例初态：连败 0、未定、无坏类别、探针未被桩替换",
       推初._递余败 == 0 and 推初._递余定 is False and 推初._递余坏 == ""
       and 推初._递余探 is None and 推初._递余 is None,
       f"败{推初._递余败} 定{推初._递余定} 探{推初._递余探}")

    通, 应文 = 联本机()
    数据["本机ollama在跑"] = 通
    数据["本机version应答"] = 应文[:60]
    print(f"-- 本机 ollama 在跑：{通}（{应文[:60]}）")

    # ---------- ② 真拒连连败：15 → 30 → 60 ----------
    推拒 = 太易推理器(后端表=[造后端("http://127.0.0.1:1", "本机死")], 允许远程=False,
                      载账路径=os.path.join(工作, "账拒.json"),
                      缓存根=os.path.join(工作, "缓存拒"))
    冷序: List[float] = []
    说序: List[str] = []
    耗序: List[float] = []
    for _k in range(3):
        _陈 = time.perf_counter()
        余, 说 = 推拒._递余取()
        耗序.append(round(time.perf_counter() - _陈, 3))
        冷序.append(round(推拒._递余冷 - time.monotonic(), 1))
        说序.append(str(说))
        if _k < 2:   # 前两趟事后拨过冷却，逼下一趟重探；末趟留着冷却验「期内零成本」
            拨冷(推拒)
    数据["真拒连退避"] = {"冷序": 冷序, "话术": 说序, "耗时": 耗序,
                        "败": 推拒._递余败, "坏": 推拒._递余坏, "余": 余}
    检("真·不通连败三趟：冷 15→30→60（1.31 会一直是 15）",
       推拒._递余坏 == "不通" and abs(冷序[0] - 15.0) <= 1.2
       and abs(冷序[1] - 30.0) <= 1.2 and abs(冷序[2] - 60.0) <= 1.2, str(冷序))
    检("话术写清连第几次与退避算式（第 3 趟 60s、封顶 300s）",
       "连第 1 次" in 说序[0] and "连第 3 次" in 说序[2]
       and "退避" in 说序[2] and "封顶 300s" in 说序[2], 说序[2])
    检("每趟只付一次建连超时，不是三趟白等（首趟即止、样记 0）",
       all(0.6 < _v < 1.8 for _v in 耗序) and 推拒._递余样 == 0,
       f"{耗序} 样{推拒._递余样}")
    检("真·不通仍回兜底，不抛不装实测", abs(余 - 太易.递余量) < 1e-9, str(余))

    # ---------- ③ 冷却期内零成本、连败不涨 ----------
    _陈 = time.perf_counter()
    再 = 推拒._递余取()
    耗时再 = time.perf_counter() - _陈
    检("冷却期内再取：零发包零等待，连败次数不因被叫醒而涨",
       再 is 推拒._递余 and 耗时再 < 0.05 and 推拒._递余败 == 3,
       f"{耗时再 * 1000:.2f}ms 败{推拒._递余败}")
    _态 = 推拒.状态()
    检("状态露连败次数、倍数、封顶与下次冷秒（3 败 → 下次 120s）",
       _态.get("净测递余败") == 3
       and abs(float(_态.get("净测递余退倍") or 0) - 太易.递余退倍) < 1e-9
       and abs(float(_态.get("净测递余退封") or 0) - 太易.递余退封) < 1e-9
       and abs(float(_态.get("净测递余退下") or 0) - 120.0) < 1e-9,
       f"败{_态.get('净测递余败')} 下次{_态.get('净测递余退下')}s")

    # ---------- ④ 再连败三趟：120 → 240 → 300 封顶 ----------
    冷顶: List[float] = []
    for _k in range(4):   # 多跑一趟，验封顶后不再往上加
        拨冷(推拒)
        推拒._递余取()
        冷顶.append(round(推拒._递余冷 - time.monotonic(), 1))
    数据["真拒连封顶"] = {"冷序": 冷顶, "败": 推拒._递余败, "话术": str(推拒._递余[1])}
    检("连败续退：120→240→300，到顶后恒 300 不再涨",
       abs(冷顶[0] - 120.0) <= 1.5 and abs(冷顶[1] - 240.0) <= 1.5
       and abs(冷顶[2] - 300.0) <= 1.5 and abs(冷顶[3] - 300.0) <= 1.5, str(冷顶))
    检("封顶后话术仍写「封顶 300s」，连败 7 次如实报", "封顶 300s" in str(推拒._递余[1])
       and "连第 7 次" in str(推拒._递余[1]), str(推拒._递余[1]))

    # ---------- ⑤ 真超时退避：60 → 120 ----------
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
        冷超序: List[float] = []
        for _k in range(2):
            推超._递余取()
            冷超序.append(round(推超._递余冷 - time.monotonic(), 1))
            拨冷(推超)
        数据["真超时退避"] = {"冷序": 冷超序, "败": 推超._递余败,
                          "坏": 推超._递余坏, "端口": 端口,
                          "话术": str(推超._递余[1])}
        检("真超时退避：60→120（基冷与不通不同，退避各算各的）",
           推超._递余坏 == "超时" and abs(冷超序[0] - 60.0) <= 1.5
           and abs(冷超序[1] - 120.0) <= 1.5, str(冷超序))
    finally:
        听.close()

    # ---------- ⑥ 探成归零（ollama 在跑时才谈得上） ----------
    if 通:
        推回 = 太易推理器(后端表=[造后端("http://127.0.0.1:1", "先死")], 允许远程=False,
                         载账路径=os.path.join(工作, "账回.json"),
                          缓存根=os.path.join(工作, "缓存回"))
        推回._递余取()            # 第 1 次：真不通，冷 15s
        拨冷(推回)
        推回._递余取()            # 第 2 次：真不通，冷 30s
        检("归零前：连败 2、冷 ≈30s",
           推回._递余败 == 2 and 28.0 < 推回._递余冷 - time.monotonic() <= 30.5,
           f"败{推回._递余败} 剩{推回._递余冷 - time.monotonic():.1f}s")
        推回.后端表 = [造后端(本机)]   # 「后起服务」：现在真通了
        拨冷(推回)
        余成, 说成 = 推回._递余取()
        数据["探成归零"] = {"余": 余成, "说": 说成, "败": 推回._递余败}
        检("真探通：连败清零、冷却归零、退回实测",
           "实测 RTT" in 说成 and 推回._递余败 == 0 and 推回._递余冷 == 0.0
           and 推回._递余定 is True, f"{说成} 败{推回._递余败}")
        推回._递余 = None
        推回._递余定 = False
        推回.后端表 = [造后端("http://127.0.0.1:1", "又死")]
        推回._递余取()
        检("归零后再失败从 15s 重起（不接着上次的 30s 往上翻）",
           abs((推回._递余冷 - time.monotonic()) - 15.0) <= 1.2
           and 推回._递余败 == 1,
           f"剩 {推回._递余冷 - time.monotonic():.1f}s 败{推回._递余败}")
    else:
        检("探成归零（本机 ollama 未启动，本条跳过不计失败）", True,
           "ollama 未在跑，归零路径由离线自测的探成用例覆盖")

    # ---------- ⑦ 关退避（倍=1）等价 1.31 ----------
    推关 = 太易推理器(后端表=[造后端("http://127.0.0.1:1", "本机死")], 允许远程=False,
                      预热退避=1.0,
                      载账路径=os.path.join(工作, "账关.json"),
                      缓存根=os.path.join(工作, "缓存关"))
    冷关: List[float] = []
    for _k in range(3):
        推关._递余取()
        冷关.append(round(推关._递余冷 - time.monotonic(), 1))
        拨冷(推关)
    数据["关退避"] = {"冷序": 冷关, "倍": 推关.递余退倍, "话术": str(推关._递余[1])}
    检("关退避（倍=1）：连败三趟恒 15s，连败数照记但不再退",
       abs(推关.递余退倍 - 1.0) < 1e-9
       and all(abs(_v - 15.0) <= 1.2 for _v in 冷关) and 推关._递余败 == 3, str(冷关))
    检("关退避后话术不提退避（不宣称没发生的退避）",
       "退避" not in str(推关._递余[1]), str(推关._递余[1]))

    # ---------- ⑧ 不外溢 ----------
    检("正式实例不带桩：_递余探 仍 None（真机走真探针）",
       推初._递余探 is None, str(推初._递余探))
    检("状态四个新字段恒存在（未探过也露 0 / 2 / 300 / 15）",
       "净测递余败" in 推初.状态() and "净测递余退倍" in 推初.状态()
       and "净测递余退封" in 推初.状态() and "净测递余退下" in 推初.状态()
       and 推初.状态().get("净测递余败") == 0
       and abs(float(推初.状态().get("净测递余退下") or 0) - 15.0) < 1e-9,
       f"败{推初.状态().get('净测递余败')} 下次{推初.状态().get('净测递余退下')}s")

    # ---------- ⑨ 收尾：没顶模型进显存 ----------
    时 = 显存内()
    数据["显存内"] = 时
    检("收尾：全程没顶模型进显存", not 时, "／".join(时) if 时 else "空")

    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    print("-" * 78)
    print(f"TYR-1.32 真机验证：{过}/{总} 通过")
    if 过 != 总:
        for 名, 好, 附 in 结果:
            if not 好:
                print(f"  败：{名} | {附}")
    print("-" * 78)

    数据["结果"] = [{"名": 名, "过": 好, "附": 附} for 名, 好, 附 in 结果]
    数据["汇总"] = {"过": 过, "总": 总}
    with open(os.path.join(工作, "真机_递余退避_结果.json"), "w", encoding="utf-8") as 文:
        json.dump(数据, 文, ensure_ascii=False, indent=2)
    return 0 if 过 == 总 else 1


if __name__ == "__main__":
    sys.exit(主())
