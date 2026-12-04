# -*- coding: utf-8 -*-
"""TYR-1.12 主星保活联动 · 真机验证

验的不是"代码跑没跑"，而是「换上去的 keep_alive 到底有没有落到 ollama 的显存驻留上」。
唯一可信的证据是 ollama 自己的 /api/ps：expires_at 距离现在的秒数，就是这次请求
真正申请到的驻留时长。所以每一场都按「清场 → 推理 → 读 ps → 比秒数」走一遍。

探针模型用 qwen2.5:3b（约 1.9GB，冷启 3~5 秒），不占大核显存，也不影响用户
正在跑的大模型。测完统一 keep_alive=0 卸载，不留残留占用。

只读 ollama 本地接口，不联网、不读密钥。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

后端 = 太易.后端
体质台账 = 太易.体质台账
太易推理器 = 太易.太易推理器

本机 = "http://127.0.0.1:11434"
探针 = "qwen2.5:3b"
问 = "为什么天空是蓝的"

结果: List[Tuple[str, bool, str]] = []


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def _get(路: str, 超时: float = 10.0) -> Dict[str, Any]:
    with urllib.request.urlopen(本机 + 路, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(路: str, 体: Dict[str, Any], 超时: float = 120.0) -> Dict[str, Any]:
    请求 = urllib.request.Request(
        本机 + 路, data=json.dumps(体).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(请求, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def 卸载(模: str = 探针) -> None:
    """把探针模型踢出显存，保证每场从干净状态起跑。keep_alive=0 是 ollama 的即卸语义。"""
    try:
        _post("/api/chat", {"model": 模, "messages": [], "keep_alive": 0}, 超时=30.0)
    except Exception:  # noqa: BLE001 清场失败不算判据失败，ps 会如实反映
        pass


def 驻留余秒(模: str = 探针) -> Optional[float]:
    """读 ollama 自己的账：该模型还剩多少秒被驻留。不在 ps 里返回 None。"""
    try:
        数 = _get("/api/ps")
    except Exception:  # noqa: BLE001
        return None
    for m in 数.get("models") or []:
        if str(m.get("name") or m.get("model") or "") == 模:
            文 = m.get("expires_at") or ""
            try:
                时 = datetime.fromisoformat(文.replace("Z", "+00:00"))
            except ValueError:
                return None
            return (时 - datetime.now(timezone.utc)).total_seconds()
    return None


def 探针后端() -> 后端:
    return 后端(名="本机千问", 平台="ollama", 层级=0, 五行="土", 域=("*",),
                地址=本机 + "/v1/chat/completions", 模型=探针, 超时=120.0)


def 跑一场(名: str, 台账记: List[bool], 期望: Optional[float],
          容差: float, 驻留: str = "", 主星保活: bool = True,
          主星档: str = "30m", 台账路径: Optional[str] = None,
          期望轨迹: str = "") -> None:
    """一场 = 清场 → 推理 → 读 ps → 比秒数（附带轨迹断言）。"""
    卸载()
    time.sleep(0.6)
    前 = 驻留余秒()
    检(f"{名}·起跑时模型不在显存", 前 is None or 前 <= 5, f"{前}")

    账 = 体质台账(台账路径) if 台账路径 else 体质台账(os.path.join(临时, f"{名}.json"))
    for 成 in 台账记:
        账.记(太易.判卦(问), "本机千问", 成, 1.0)
    推 = 太易推理器(后端表=[探针后端()], 通道=None, 允许远程=False, 台账=账,
                    注入契约=False, 驻留=驻留, 主星保活=主星保活, 主星档=主星档)
    结 = 推.推理(问, 源=[])
    迹 = "\n".join(结.轨迹)

    后 = 驻留余秒()
    if 期望 is None:
        检(f"{名}·用完即卸（ps 无此模型）", 后 is None or 后 <= 10, f"余 {后}")
    else:
        检(f"{名}·驻留 {后 if 后 is None else round(后)}s ≈ 期望 {int(期望)}s",
           后 is not None and abs(后 - 期望) <= 容差,
           f"余 {后 if 后 is None else round(后)}s")
    if 期望轨迹:
        检(f"{名}·轨迹留痕「{期望轨迹}」", 期望轨迹 in 迹,
           [l for l in 结.轨迹 if "保活" in l][:2] or "无保活行")


临时根 = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(本目录))), "temp")
临时根 = 临时根 if os.path.isdir(临时根) else (os.environ.get("TEMP") or ".")
临时 = tempfile.mkdtemp(prefix="tyr_keep_real_", dir=临时根)
try:
    try:
        _get("/api/tags", 5.0)
    except Exception as 错:  # noqa: BLE001
        print(f"[环境] ollama 未就绪：{错}")
        sys.exit(2)
    print(f"[环境] ollama 就绪，探针模型 {探针}")

    # 场景一：无任何样本 —— 不许瞎续命，按服务端默认 5 分钟走
    跑一场("无主星", [], 300, 90, 期望轨迹="尚无主星")

    # 场景二：2 成 0 败 —— 命中 100%，应当抬到主星档 30m
    跑一场("命中满", [True, True], 1800, 120, 期望轨迹="命中 100%")

    # 场景三：1 成 3 败 —— 命中 25%，老失败的后端不给它占显存
    跑一场("低命中", [True, False, False, False], 300, 90, 期望轨迹="偏低")

    # 场景四：开关关 —— 一律不干预
    跑一场("开关关", [True, True], 300, 90, 主星保活=False, 期望轨迹="已按要求关闭")

    # 场景五：--驻留 0 —— 用户显式要求用完即卸，续命让位
    跑一场("驻留零", [True, True], None, 0, 驻留="0", 期望轨迹="显式")

    # 场景六：基线 1h 已高于主星档 30m —— 只上抬不下压
    跑一场("高基线", [True, True], 3600, 150, 驻留="1h", 期望轨迹="不低于主星档")

    # 场景七：主星档改成 1h —— 档值真的生效
    跑一场("主星档一h", [True, True], 3600, 150, 主星档="1h", 期望轨迹="→ 1h")

    # 场景八：默认后端表里真实存在的「本机千问」也要吃到联动
    卸载()
    time.sleep(0.6)
    账 = 体质台账(os.path.join(临时, "默认表.json"))
    for _ in range(2):
        账.记(太易.判卦(问), "本机千问", True, 1.0)
    推 = 太易推理器(允许远程=False, 台账=账, 注入契约=False, 驻留="", 主星保活=True)
    结 = 推.推理(问, 源=[])
    后 = 驻留余秒()
    检("默认后端表·主星千问驻留 30m", 后 is not None and abs(后 - 1800) <= 120,
       f"余 {后 if 后 is None else round(后)}s")
finally:
    卸载()
    time.sleep(0.4)
    余 = 驻留余秒()
    检("收尾·探针模型已卸载不留显存", 余 is None or 余 <= 10, f"余 {余}")
    shutil.rmtree(临时, ignore_errors=True)

败 = [名 for 名, 过, _ in 结果 if not 过]
print()
if 败:
    print(f"[真机] 失败 {len(败)}/{len(结果)}：{'；'.join(败)}")
    sys.exit(1)
print(f"[真机] 全部通过（{len(结果)} 项）")
sys.exit(0)
