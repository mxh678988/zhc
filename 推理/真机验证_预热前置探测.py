# -*- coding: utf-8 -*-
"""TYR-1.16 预热前置探测 · 真机验证

验的不是"多写了几行判断"，而是四件真事：
  ① 显存真问得准 —— 拿 ollama /api/ps 的真实 expires_at 喂给 _余秒/_模型余秒，
     与脚本内独立解析的结果逐秒对上，不靠代码自说自话；
  ② 冷态一次不漏 —— 显存空时必须照常预热，且预热后权重确实进了显存；
  ③ 热态一条不白发 —— 权重还在显存（余量 > 阈）时，预热请求数必须为 0，
     而端到端照样出结果（这是 1.13~1.15 盲发真正白干的那部分）；
  ④ 濒期当续命 —— 余量落在阈值内时仍要发，且这一次请求把余量真抬回主星档。

真机模型：qwen2.5vl:7b（与默认「本机视觉」同一份权重）。
只读本地接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_预热前置探测.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402
import 多模态源 as 多模  # noqa: E402

后端 = 太易.后端
体质台账 = 太易.体质台账
太易推理器 = 太易.太易推理器

本机 = "http://127.0.0.1:11434"
大核 = "qwen2.5vl:7b"
问 = "这段视频在讲什么？只答看到的画面内容。"

工作 = os.path.join(tempfile.gettempdir(), "tyr116_真机")
os.makedirs(工作, exist_ok=True)

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def _get(路: str, 超时: float = 10.0) -> Dict[str, Any]:
    with urllib.request.urlopen(本机 + 路, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(路: str, 体: Dict[str, Any], 超时: float = 240.0) -> Dict[str, Any]:
    请求 = urllib.request.Request(
        本机 + 路, data=json.dumps(体).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(请求, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def 卸载(模: str) -> None:
    try:
        _post("/api/chat", {"model": 模, "messages": [], "keep_alive": 0}, 超时=60.0)
    except Exception:  # noqa: BLE001
        pass


def 清场() -> None:
    卸载(大核)
    time.sleep(0.8)


def 显存内() -> List[str]:
    try:
        数 = _get("/api/ps")
    except Exception:  # noqa: BLE001
        return []
    return [str(m.get("name") or m.get("model") or "") for m in (数.get("models") or [])]


def 驻留余秒(模: str) -> Optional[float]:
    """脚本自己的独立解析（不复用被测代码），作为对照基准。"""
    try:
        数 = _get("/api/ps")
    except Exception:  # noqa: BLE001
        return None
    for m in 数.get("models") or []:
        名 = str(m.get("name") or m.get("model") or "")
        if 名 == 模:
            try:
                时 = datetime.fromisoformat(str(m.get("expires_at") or "").replace("Z", "+00:00"))
            except ValueError:
                return None
            return (时 - datetime.now(timezone.utc)).total_seconds()
    return None


def 热身(模: str, 驻留: str = "30m") -> float:
    """把权重拉进显存，返回这一趟耗时（热态时只有零点几秒）。"""
    t0 = time.time()
    _post("/api/chat", {"model": 模, "messages": [{"role": "user", "content": "1"}],
                        "stream": False, "keep_alive": 驻留,
                        "options": {"num_predict": 1}}, 超时=300.0)
    return time.time() - t0


def 探针(名: str, 模: str, 驻留: str = "", 地址: Optional[str] = None) -> 后端:
    return 后端(名=名, 平台="ollama", 层级=0, 五行="木", 域=("震", "坤", "*"),
                地址=(地址 or (本机 + "/v1/chat/completions")), 模型=模,
                超时=300.0, 多模态=True, 驻留=驻留)


class 刻通道(太易.兼容通道):
    """包一层真通道：记下"预热这种极小上限请求"打在什么时刻、打给谁。"""

    def __init__(self) -> None:
        super().__init__()
        self.刻: List[Tuple[float, str]] = []

    def 调用(self, *a, **k):  # noqa: ANN002, ANN003
        上限 = k.get("上限")
        if 上限 is None and len(a) >= 4:
            上限 = a[3]
        后 = a[0] if a else k.get("后端")
        if 上限 is not None and int(上限) <= 1:
            self.刻.append((time.time(), getattr(后, "名", "?")))
        return super().调用(*a, **k)


def 台账路径(名: str) -> str:
    p = os.path.join(工作, f"账_{名}.json")
    if os.path.exists(p):
        os.remove(p)
    return p


def 建推(名: str, 后端表: List[后端], 通道: Any = None,
        阈: Optional[float] = None, 探测: bool = True,
        注入: Optional[Dict[str, Tuple[int, int]]] = None) -> 太易推理器:
    账 = 体质台账(台账路径(名))
    for 后端名, (成, 败) in (注入 or {}).items():
        for _ in range(int(成)):
            账.记("震", 后端名, True, 1.0)
        for _ in range(int(败)):
            账.记("震", 后端名, False, 1.0)
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=False, 台账=账,
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=探测, 显存阈=阈)


def 造视频(路径: str) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=40", "-an", "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.isfile(路径), (r.stderr or b"").decode("utf-8", "replace")[-300:]


def 主() -> int:
    print("=" * 78)
    print("TYR-1.16 预热前置探测 · 真机验证（先问显存，再决定发不发）")
    print("=" * 78)

    try:
        标签 = [str(m.get("name") or "") for m in (_get("/api/tags").get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·多模态大核齐备", 大核 in 标签, 大核)

    甲 = 探针("甲视", 大核, 驻留="30m")

    # ---------- 场1：解析与真机数据对得上 ----------
    print("\n-- 场1：拿真实 /api/ps 校准解析 --")
    清场()
    载秒 = 热身(大核, "30m")
    数 = _get("/api/ps")
    数据["热身加载秒"] = round(载秒, 2)
    数据["ps原文"] = 数
    条 = (数.get("models") or [{}])[0]
    真余 = 驻留余秒(大核)
    我余 = 太易._模型余秒(数.get("models") or [], 大核)
    检("场1·预热后权重真在显存", 大核 in 显存内(), str(显存内()))
    检("场1·模型余秒与独立解析一致（±2s）",
       真余 is not None and 我余 is not None and abs(我余 - 真余) <= 2.0,
       f"被测 {我余:.1f}s / 对照 {真余:.1f}s")
    检("场1·带 tag 与不带 tag 都能认出",
       (太易._模型余秒(数.get("models") or [], "qwen2.5vl") or -1) > 0, "qwen2.5vl")
    检("场1·剥出的基址能直连 /api/ps",
       太易._显存基(甲.地址) == 本机, 太易._显存基(甲.地址))
    数据["场1余秒"] = round(我余 or -1, 2)

    # ---------- 场2：热态一条不白发 ----------
    print("\n-- 场2：热态直用（余量 > 阈） --")
    推热 = 建推("热态", [甲], 阈=120.0)
    态, 余, 说 = 太易._探显存(甲, 阈=推热.显存阈)
    数据["热态探测"] = {"态": 态, "余": 余, "说": 说}
    检("场2·判为热态", 态 == "热" and (余 or 0) > 120.0, f"{态} 余 {余}")
    检("场2·文案说清不发空请求", "不发空请求" in 说, 说)
    目热, 轨热 = 推热._显存决(甲)
    数据["热态决策"] = {"目标": None if 目热 is None else 目热.名, "轨": 轨热}
    检("场2·决策层取消预热", 目热 is None, str(轨热))

    计2 = 刻通道()
    推热.通道 = 计2
    t2 = time.time()
    结2 = 推热.推理(问, 源=[])
    耗2 = time.time() - t2
    数据["热态端到端"] = {"成": 结2.成, "秒": round(耗2, 2),
                        "小请求": [n for _, n in 计2.刻], "轨迹": 结2.轨迹[:14]}
    检("场2·纯文端到端不涉及预热（无慢源）", 结2.成 and not 计2.刻, str([n for _, n in 计2.刻]))

    # ---------- 场3：端到端热态 vs 冷态，预热请求数与耗时对照 ----------
    print("\n-- 场3：同一视频，热态与冷态各跑一次 --")
    视 = os.path.join(工作, "抽帧素材_40s.mp4")
    if not os.path.isfile(视):
        好, 错 = 造视频(视)
        检("场3·40s 720p 素材生成", 好, 错 if not 好 else f"{os.path.getsize(视)/1e6:.1f}MB")

    if os.path.isfile(视):
        计3 = 刻通道()
        推热3 = 建推("热端", [甲], 通道=计3, 阈=120.0, 注入={"甲视": (3, 0)})
        t3 = time.time()
        结3 = 推热3.推理(问, 源=[视], 帧数=6)
        耗3 = time.time() - t3
        数据["热态视频端到端"] = {"成": 结3.成, "秒": round(耗3, 2),
                             "小请求": [n for _, n in 计3.刻], "轨迹": 结3.轨迹[:16]}
        检("场3·热态端到端出结果", 结3.成, 结3.提示[:120])
        检("场3·热态一条预热请求都不发", len(计3.刻) == 0, str([n for _, n in 计3.刻]))
        检("场3·轨迹写明已在显存直用",
           any("已在显存" in t for t in 结3.轨迹), str([t for t in 结3.轨迹 if "前置探测" in t])[:200])
        检("场3·没预热就不编预热核算",
           not any("预热核算" in t for t in 结3.轨迹), str([t for t in 结3.轨迹 if "核算" in t])[:120])

        清场()
        计3b = 刻通道()
        推冷 = 建推("冷端", [甲], 通道=计3b, 阈=120.0, 注入={"甲视": (3, 0)})
        t3b = time.time()
        结3b = 推冷.推理(问, 源=[视], 帧数=6)
        耗3b = time.time() - t3b
        数据["冷态视频端到端"] = {"成": 结3b.成, "秒": round(耗3b, 2),
                             "小请求": [n for _, n in 计3b.刻], "轨迹": 结3b.轨迹[:16]}
        检("场3·冷态端到端出结果", 结3b.成, 结3b.提示[:120])
        检("场3·冷态照常发且只发一条预热", len(计3b.刻) == 1, str([n for _, n in 计3b.刻]))
        检("场3·冷态留痕为不在显存",
           any("不在显存" in t for t in 结3b.轨迹), str([t for t in 结3b.轨迹 if "前置探测" in t])[:200])
        检("场3·冷态登记净收益核算",
           any("预热核算" in t for t in 结3b.轨迹), str([t for t in 结3b.轨迹 if "核算" in t])[:160])
        数据["热冷对照"] = {"热态秒": round(耗3, 2), "冷态秒": round(耗3b, 2),
                          "省下": round(耗3b - 耗3, 2)}

    # ---------- 场4：濒期 = 续命 ----------
    print("\n-- 场4：濒期续命（0 < 余量 ≤ 阈） --")
    热身(大核, "8s")
    time.sleep(0.5)
    余8 = 驻留余秒(大核)
    推濒 = 建推("濒期", [甲], 阈=120.0)
    态4, 余4, 说4 = 太易._探显存(甲, 阈=推濒.显存阈)
    数据["濒期探测"] = {"态": 态4, "余": 余4, "说": 说4, "真机余": 余8}
    检("场4·判为濒期", 态4 == "濒" and 0 < (余4 or 0) <= 120.0, f"{态4} 余 {余4}（真机 {余8}）")
    目4, 轨4 = 推濒._显存决(甲)
    数据["濒期决策"] = {"目标": None if 目4 is None else 目4.名, "轨": 轨4}
    检("场4·濒期不取消预热（要续命）", 目4 is not None and 目4.名 == "甲视", str(轨4))
    检("场4·轨迹写明续命", any("续命" in t for t in 轨4), str(轨4))

    计4 = 刻通道()
    推濒.通道 = 计4
    t4 = time.time()
    结4 = 推濒.推理("看看这个视频讲了什么", 源=[视] if os.path.isfile(视) else ["不存在_zz.mp4"], 帧数=6)
    耗4 = time.time() - t4
    余后 = 驻留余秒(大核)
    数据["濒期端到端"] = {"成": 结4.成, "秒": round(耗4, 2), "余后": 余后,
                        "小请求": [n for _, n in 计4.刻], "轨迹": 结4.轨迹[:16]}
    检("场4·濒期端到端完成", 结4.成, 结4.提示[:120])
    检("场4·濒期照发预热请求", len(计4.刻) == 1, str([n for _, n in 计4.刻]))
    检("场4·续命把余量抬回主星档（>900s）", (余后 or 0) > 900, f"余量 {余后}")

    # ---------- 场5：稳定性（关键判据连跑 3 轮） ----------
    print("\n-- 场5：热态判定连跑 3 轮 --")
    热身(大核, "30m")
    稳 = []
    for i in range(3):
        态i, 余i, _ = 太易._探显存(甲, 阈=推热.显存阈)
        目i, _ = 推热._显存决(甲)
        稳.append((态i, None if 目i is None else 目i.名))
        time.sleep(0.2)
    数据["稳态三跑"] = 稳
    检("场5·三轮同为热态且都取消预热", all(s == ("热", None) for s in 稳), str(稳))
    检("场5·三轮无抖动", len(set(稳)) == 1, str(稳))

    # ---------- 场6：阈值为 0 也不误删 ----------
    print("\n-- 场6：阈值边界 --")
    推零阈 = 建推("零阈", [甲], 阈=0.0)
    态6, 余6, _ = 太易._探显存(甲, 阈=推零阈.显存阈)
    检("场6·阈0 时只要有余量就直用", 态6 == "热", f"{态6} 余 {余6}")

    # ---------- 场7：坏后端不炸、探测不通仍预热 ----------
    print("\n-- 场7：探测不通与坏候选 --")
    坏 = 探针("坏视", 大核, 驻留="30m", 地址="http://127.0.0.1:11439/v1/chat/completions")
    态7, 余7, 说7 = 太易._探显存(坏)
    数据["坏探测"] = {"态": 态7, "说": 说7}
    检("场7·端口不通判未知", 态7 == "未知" and 余7 is None, 说7)
    推坏 = 建推("坏端", [坏], 注入={"坏视": (2, 0)})
    目7, 轨7 = 推坏._显存决(坏)
    检("场7·未知不取消预热", 目7 is not None and 目7.名 == "坏视", str(轨7))
    线7, 盒7 = 推坏._起预热(坏, 0.0)
    线7.join(120.0)
    数据["坏预热"] = {"盒": 盒7}
    检("场7·预热失败被吞不炸", 盒7.get("态") == "败" and 盒7.get("错"), str(盒7)[:140])

    # ---------- 场8：开关可关 ----------
    推关 = 建推("关探", [甲], 探测=False)
    检("场8·关闭后不问显存", 推关._显存决(甲) == (甲, []), "")

    清场()
    检("收尾·不留残留显存占用", 大核 not in 显存内(), str(显存内()))

    通 = sum(1 for _, ok, _ in 结果 if ok)
    总 = len(结果)
    print("-" * 78)
    print(f"[真机] {'全部通过' if 通 == 总 else '存在失败'}：{通}/{总}")
    for 名, ok, 附 in 结果:
        if not ok:
            print(f"  ✗ {名} | {附}")
    数据["汇总"] = {"通过": 通, "总": 总, "rc": 0 if 通 == 总 else 1}
    数据["明细"] = [{"名": n, "过": o, "附": a} for n, o, a in 结果]
    with open(os.path.join(本目录, "真机_预热前置探测_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
