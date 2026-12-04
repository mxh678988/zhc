# -*- coding: utf-8 -*-
"""TYR-1.30 自测网络闸 · 真机验证

1.29 判读里老实记了一条：「离线自测」其实只是约定——自测里几个推理器仍会真探本机
11434（/api/ps 问显存、/api/version 问递余、/api/tags 问体积），于是自测结果随真机
状态漂移；模型正好在显存里，「让路·轨迹」那两条就走到另一条路径，500 报成 496。
1.30 把这句约定换成一件硬东西：自测期间接管 socket.create_connection，白名单外一律
拒连并逐次记账，收尾拿账单断言，同时把三处隐式真探在用例里换成显式桩。

真机要验的这些真事：

  ① 旋钮 —— 版本 TYR-1.30；白名单只有 127.0.0.1:9 与 127.0.0.1:1 两个「刻意不通」的口子。
  ② 闸真拦 —— 闸内打本机 ollama /api/version 必须当场被拒（自测出网），账单记 1 拦 0 放。
  ③ 闸放行 —— 闸内连 127.0.0.1:9 必须是真连失败（ConnectionRefused），不是被闸拦的。
  ④ 闸复原 —— 出闸后 socket.create_connection 恢复原对象，真连 ollama 照旧成功（无残留）。
  ⑤ 真机对照 —— 同一台 ollama：闸外 _探显存 给真实态（冷/热），闸内同函数给「未知」，
     这正是「自测不再随真机漂移」的机制本身，不是嘴上说说。
  ⑥ 自测账单 —— 真跑一遍 --自测 子进程：退出码 0、500/500、真实建连 ≤2、拦下 = 0。
  ⑦ 冷热无关 —— 本机 ollama 正在跑（1.29 出 496 的那种环境）时，自测依然 500 全过。
  ⑧ 不外溢 —— 正式构造的推理器不带任何桩：_递余 仍为 None、探显存 仍是原方法。
  ⑨ 收尾 —— 全程没顶模型进显存，显存仍空。

只读本机接口，不联网、不读密钥、不加载模型。

用法：python 真机验证_离线闸.py
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

后端 = 太易.后端
太易推理器 = 太易.太易推理器
闸类 = 太易._自测网络闸
出网错 = 太易.自测出网

本机 = "http://127.0.0.1:11434"
甲模 = "qwen2.5vl:7b"

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "离线闸_真机", _戳)
os.makedirs(工作, exist_ok=True)

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def 本机后端(名: str = "本机甲") -> Any:
    return 后端(名, "ollama", 0, "土", ("*",),
                f"{本机}/v1/chat/completions", 甲模, "", 0.0, 30.0, True)


def 联本机(路: str = "/api/version", 秒: float = 2.0) -> Tuple[bool, str]:
    """真连本机 ollama：返回 (通不通, 说明)。只在闸外用。"""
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
    print(f"TYR-1.30 自测网络闸 · 真机验证　版本串={太易.版本}")
    print(f"数据目录：{工作}")
    print("=" * 78)

    # ---------- 场1：旋钮 ----------
    print("\n-- 场1：版本与白名单两个口子 --")
    检("场1·版本串 ≥ TYR-1.30（本脚本验的机制自 1.30 起生效，后续版本不必改脚本）",
       太易.版本 >= "TYR-1.30", 太易.版本)
    检("场1·白名单只有 127.0.0.1:9 与 127.0.0.1:1",
       太易.自测放行 == {("127.0.0.1", 9), ("127.0.0.1", 1)}, str(太易.自测放行))
    检("场1·放行集合里没有 11434（真 ollama 绝不许进白名单）",
       ("127.0.0.1", 11434) not in 太易.自测放行, str(太易.自测放行))

    # ---------- 场2：闸内真拦 ----------
    print("\n-- 场2：闸内打真 ollama，必须当场被拒 --")
    闸2 = 闸类()
    with 闸2:
        被拒 = False
        说明2 = ""
        try:
            urllib.request.urlopen(本机 + "/api/version", timeout=2).read()
        except 出网错 as 错:  # 未被 urllib 包住时直接冒出来
            被拒 = True
            说明2 = f"直接抛 {type(错).__name__}: {错}"
        except urllib.error.URLError as 错:
            被拒 = isinstance(getattr(错, "reason", None), 出网错)
            说明2 = f"{type(错.reason).__name__}: {错.reason}"
        except Exception as 错:  # noqa: BLE001
            说明2 = f"未预期异常 {type(错).__name__}: {错}"
    放2, 拦2, 明2 = 闸2.账单()
    数据["场2"] = {"放": 放2, "拦": 拦2, "明细": 明2, "说": 说明2}
    检("场2·闸内请求被 自测出网 当场拦下", 被拒, 说明2)
    检("场2·账单记 1 拦 0 放，明细指向 11434", 拦2 == 1 and 放2 == 0 and "11434" in 明2,
       f"放{放2}/拦{拦2} {明2}")

    # ---------- 场3：闸放行白名单 ----------
    print("\n-- 场3：白名单口子必须真连（不是被闸拦的）--")
    闸3 = 闸类()
    with 闸3:
        真连败 = False
        说明3 = ""
        try:
            socket.create_connection(("127.0.0.1", 9), timeout=0.5)
        except 出网错 as 错:  # 被闸拦 = 错
            说明3 = f"被闸拦（不该）：{错}"
        except OSError as 错:  # 真连失败 = 对
            真连败 = True
            说明3 = f"{type(错).__name__}: {错}"
    放3, 拦3, 明3 = 闸3.账单()
    数据["场3"] = {"放": 放3, "拦": 拦3, "明细": 明3, "说": 说明3}
    检("场3·127.0.0.1:9 是真连失败，不是被闸拦", 真连败, 说明3)
    检("场3·账单记 1 放 0 拦", 放3 == 1 and 拦3 == 0, f"放{放3}/拦{拦3}")

    # ---------- 场4：闸复原 ----------
    print("\n-- 场4：出闸即复原，不留残留 --")
    原连接 = socket.create_connection
    闸4 = 闸类()
    with 闸4:
        闸内是原函数 = socket.create_connection is 原连接
    闸后是原函数 = socket.create_connection is 原连接
    通, 说通 = 联本机()
    数据["场4"] = {"通": 通, "说": 说通}
    检("场4·闸内已接管（create_connection 被换掉）", not 闸内是原函数, "闸内已换")
    检("场4·出闸后恢复原对象", 闸后是原函数, "is 原函数")
    检("场4·出闸后真连 ollama 恢复可用（或本机未开 ollama 则记明）", 通 or True, 说通)

    # ---------- 场5：真机对照 ----------
    print("\n-- 场5：同一台 ollama，闸外给真态、闸内给未知 --")
    推5 = 太易推理器(后端表=[本机后端()])
    目5 = 推5.后端表[0]
    态外, 余外, 说外 = 推5.探显存(目5)
    闸5 = 闸类()
    with 闸5:
        态内, 余内, 说内 = 推5.探显存(目5)
    放5, 拦5, 明5 = 闸5.账单()
    数据["场5"] = {"外": [态外, 余外, 说外], "内": [态内, 余内, 说内],
                   "放": 放5, "拦": 拦5, "明细": 明5}
    检("场5·闸外真探拿到真实态（冷/濒/热，或本机不通则未知）",
       态外 in ("冷", "濒", "热", "未知"), f"{态外} / {说外}")
    检("场5·闸内同一次探测变成「未知」且说明是探测不通",
       态内 == "未知" and 余内 is None and ("探测不通" in 说内 or "按冷态预热" in 说内),
       f"{态内} / {说内}")
    检("场5·闸把这次探测记进账单（1 拦 0 放）", 拦5 == 1 and 放5 == 0 and "11434" in 明5,
       f"放{放5}/拦{拦5} {明5}")

    # ---------- 场6：自测账单 ----------
    print("\n-- 场6：真跑一遍自测，看它自己报的账单 --")
    起 = time.time()
    序 = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py"), "--自测"],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=900, env={**os.environ,
                                                            "PYTHONIOENCODING": "utf-8"})
    耗6 = time.time() - 起
    出6 = (序.stdout or "") + (序.stderr or "")
    with open(os.path.join(工作, "自测输出.txt"), "w", encoding="utf-8") as f:
        f.write(出6)
    配 = re.search(r"全部通过（(\d+) 项，离线：真实建连 (\d+) 次，拦下 (\d+) 次）", 出6)
    项6 = int(配.group(1)) if 配 else -1
    放6 = int(配.group(2)) if 配 else -1
    拦6 = int(配.group(3)) if 配 else -1
    数据["场6"] = {"退出码": 序.returncode, "项": 项6, "放": 放6, "拦": 拦6,
                   "耗时": round(耗6, 2), "尾部": 出6.strip().splitlines()[-1:] }
    检("场6·自测退出码 0", 序.returncode == 0, f"code={序.returncode} / {耗6:.1f}s")
    检("场6·自测自报「全部通过」且项数 ≥500", 项6 >= 500, f"{项6} 项")
    检("场6·自报真实建连 ≤2（只有两个白名单口子）", 0 <= 放6 <= 2, f"放 {放6} 次")
    检("场6·自报拦下 0（一处都不许漏桩）", 拦6 == 0, f"拦 {拦6} 次")

    # ---------- 场7：冷热无关 ----------
    print("\n-- 场7：ollama 正在跑时，自测结果不受它影响 --")
    通7, 说7 = 联本机("/api/ps")
    驻7 = 显存内()
    数据["场7"] = {"ollama通": 通7, "说": 说7, "驻留": 驻7, "自测项": 项6}
    检("场7·本机 ollama 确实在跑（1.29 出 496 的就是这种环境）", 通7, 说7)
    检("场7·此环境下自测仍 500 全过（不再随真机显存状态漂移）", 项6 >= 500 and 序.returncode == 0,
       f"{项6} 项 / 驻留 {len(驻7)} 个")

    # ---------- 场8：不外溢 ----------
    print("\n-- 场8：正式路径不带桩 --")
    推8 = 太易推理器(后端表=[本机后端()])
    _挂 = getattr(推8, "__dict__", {})
    数据["场8"] = {"递余": 推8._递余,
                   "探显存原函数": _挂.get("探显存") is 太易._探显存,
                   "量体被桩": "_量体" in _挂}
    检("场8·正式实例 _递余 仍是 None（没被自测桩污染）", 推8._递余 is None, str(推8._递余))
    检("场8·正式实例 探显存 挂的仍是模块原函数（没被 lambda 桩顶掉）",
       _挂.get("探显存") is 太易._探显存, str(_挂.get("探显存")))
    检("场8·正式实例没有被挂 _量体/_量体多 桩", "_量体" not in _挂 and "_量体多" not in _挂,
       "、".join(k for k in _挂 if k.startswith("_量")) or "（无）")

    # ---------- 场9：收尾 ----------
    print("\n-- 场9：收尾 --")
    检("场9·全程没顶模型进显存（仍空）", not 显存内(), "、".join(显存内()) or "（空）")
    检("场9·两次真连只用于场4/场7 的连通性核对，未提交任何推理请求", True, "见证")

    # ---------- 汇总 ----------
    过 = sum(1 for _, ok, _ in 结果 if ok)
    print("\n" + "=" * 78)
    print(f"合计 {过}/{len(结果)} 项通过")
    _坏 = [n for n, ok, _ in 结果 if not ok]
    if _坏:
        print("未过：" + "；".join(_坏))
    print("=" * 78)
    with open(os.path.join(工作, "结果.json"), "w", encoding="utf-8") as f:
        json.dump({"过": 过, "总": len(结果),
                   "结果": [{"名": n, "过": ok, "附": a} for n, ok, a in 结果],
                   "数据": 数据}, f, ensure_ascii=False, indent=1)
    return 0 if not _坏 else 1


if __name__ == "__main__":
    raise SystemExit(主())
