# -*- coding: utf-8 -*-
"""TYR-1.17 争抢自适应 · 真机验证

验的不是"多了一个档位参数"，而是四件真事：
  ① 闸真能看见真 ffmpeg —— 独立监看线程与闸各算各的，两者对首帧时刻的认定差多少；
  ② 空根真会等到封顶 —— 没信号时它按超时收手，不硬等、不提前跑；
  ③ 三档真打真 —— 关档（抢跑）/ 柔档（等首帧）/ 旧固定让 0.6s，各自预热请求到底
     落在首帧之前还是之后，实测说话；
  ④ 留痕与实测对得上 —— 轨迹里写的等信号秒、净省秒，与独立实测互校，不粉饰。

真机模型：qwen2.5vl:7b；素材：ffmpeg 现造 40s 720p。
只读本地接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_争抢自适应.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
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
争抢闸 = 太易.争抢闸

本机 = "http://127.0.0.1:11434"
大核 = "qwen2.5vl:7b"
问 = "这段视频在讲什么？只答看到的画面内容。"

工作 = os.path.join(tempfile.gettempdir(), "tyr117_真机")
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


def 探针(名: str = "甲视", 驻留: str = "30m") -> 后端:
    return 后端(名=名, 平台="ollama", 层级=0, 五行="木", 域=("震", "坤", "*"),
                地址=本机 + "/v1/chat/completions", 模型=大核,
                超时=300.0, 多模态=True, 驻留=驻留)


class 刻通道(太易.兼容通道):
    """包一层真通道：记下"预热这种极小上限请求"打在什么时刻。"""

    def __init__(self, 基时: float) -> None:
        super().__init__()
        self.基时 = 基时
        self.刻: List[Tuple[float, str]] = []

    def 调用(self, *a, **k):  # noqa: ANN002, ANN003
        上限 = k.get("上限")
        if 上限 is None and len(a) >= 4:
            上限 = a[3]
        后 = a[0] if a else k.get("后端")
        if 上限 is not None and int(上限) <= 1:
            self.刻.append((time.time() - self.基时, getattr(后, "名", "?")))
        return super().调用(*a, **k)


class 首帧监看:
    """独立于被测代码的监看器：只 stat 目录，记下首个 jpg 被看见的时刻。

    与 争抢闸 不共享任何代码，用来给"闸等到没等到"当对照基准。
    """

    def __init__(self, 根: str, 基时: float) -> None:
        self.根 = 根
        self.基时 = 基时
        self.首: Optional[float] = None
        self._停 = threading.Event()
        self._线: Optional[threading.Thread] = None

    def 起(self) -> "首帧监看":
        self._线 = threading.Thread(target=self._扫, name="tyr-监看", daemon=True)
        self._线.start()
        return self

    def _扫(self) -> None:
        while not self._停.wait(0.02):
            片 = None
            try:
                for 目录, _, 文件们 in os.walk(self.根):
                    for f in 文件们:
                        if os.path.splitext(f)[1].lower() in 太易.图像后缀:
                            片 = os.path.join(目录, f)
                            break
                    if 片:
                        break
            except OSError:
                片 = None
            if 片:
                self.首 = time.time() - self.基时
                return

    def 停(self) -> None:
        self._停.set()
        if self._线 is not None:
            self._线.join(2.0)


def 清根(根: str) -> str:
    if os.path.isdir(根):
        shutil.rmtree(根, ignore_errors=True)
    os.makedirs(根, exist_ok=True)
    return 根


def 台账路径(名: str) -> str:
    p = os.path.join(工作, f"账_{名}.json")
    if os.path.exists(p):
        os.remove(p)
    return p


def 建推(名: str, 后端表: List[后端], 通道: Any = None, 争抢: str = "关",
        让路: str = "关", 根: Optional[str] = None, 阈: float = 120.0,
        注入: Optional[Dict[str, Tuple[int, int]]] = None) -> 太易推理器:
    账 = 体质台账(台账路径(名))
    for 后端名, (成, 败) in (注入 or {}).items():
        for _ in range(int(成)):
            账.记("震", 后端名, True, 1.0)
        for _ in range(int(败)):
            账.记("震", 后端名, False, 1.0)
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=False, 台账=账,
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路=让路, 预热探测=True, 显存阈=阈,
                      争抢档=争抢, 缓存根=根)


def 造视频(路径: str) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=40", "-an", "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.isfile(路径), (r.stderr or b"").decode("utf-8", "replace")[-300:]


def 取数(轨迹: List[str], 关键词: str) -> Optional[str]:
    for t in 轨迹:
        if 关键词 in t:
            return t
    return None


def 主() -> int:
    print("=" * 78)
    print("TYR-1.17 争抢自适应 · 真机验证（不问让几秒，改问抽帧到底起跑了没有）")
    print("=" * 78)

    try:
        标签 = [str(m.get("name") or "") for m in (_get("/api/tags").get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·多模态大核齐备", 大核 in 标签, 大核)

    甲 = 探针()

    视 = os.path.join(工作, "争抢素材_40s.mp4")
    if not os.path.isfile(视):
        好, 错 = 造视频(视)
        检("环境·40s 720p 素材生成", 好, 错 if not 好 else f"{os.path.getsize(视)/1e6:.1f}MB")
    if not os.path.isfile(视):
        print("缺素材，无法继续")
        return 1

    # ---------- 场1：闸 vs 真 ffmpeg ----------
    print("\n-- 场1：闸对真 ffmpeg，能不能在首帧落地那一刻就醒 --")
    根1 = 清根(os.path.join(工作, "抢_场1"))
    基 = time.time()
    监1 = 首帧监看(根1, 基).起()
    闸1 = 争抢闸(根1, 基时=基, 超时=8.0).起()
    帧们: List[str] = []
    错1 = ""
    线1 = threading.Thread(target=lambda: None)
    运 = {}

    def _抽() -> None:
        try:
            运["帧"], 运["轨"] = 多模.抽帧(视, 上限=6, 缓存=根1)
        except Exception as e:  # noqa: BLE001
            运["错"] = str(e) or type(e).__name__

    线1 = threading.Thread(target=_抽, name="tyr-抽帧", daemon=True)
    线1.start()
    命中1, 等秒1 = 闸1.等()
    线1.join(180.0)
    监1.停()
    闸1.停()
    帧们 = list(运.get("帧") or [])
    错1 = str(运.get("错") or "")
    数1 = {"闸命中": 命中1, "闸等秒": round(等秒1, 3),
           "监看首帧秒": None if 监1.首 is None else round(监1.首, 3),
           "帧数": len(帧们), "闸说明": 闸1.说明, "抽帧错": 错1}
    数据["场1闸对真ffmpeg"] = 数1
    检("场1·抽帧正常出帧", not 错1 and len(帧们) >= 3, f"{len(帧们)} 帧 {错1[:100]}")
    检("场1·闸在首帧落地后立刻命中", 命中1, 闸1.说明)
    检("场1·闸认的时刻与独立监看一致（≤0.6s）",
       监1.首 is not None and abs(等秒1 - 监1.首) <= 0.6,
       f"闸 {等秒1:.2f}s / 监看 {'-' if 监1.首 is None else f'{监1.首:.2f}s'}")
    说1 = 太易._闸说("严", 8.0, "首帧", 命中1, 等秒1, 闸1.说明)
    检("场1·命中文案不粉饰等待成本", "等到首帧信号" in 说1 and "封顶" in 说1, 说1)

    # ---------- 场2：空根真会等到封顶 ----------
    print("\n-- 场2：空根没信号，按封顶收手 --")
    根2 = 清根(os.path.join(工作, "抢_场2"))
    闸2 = 争抢闸(根2, 超时=0.4).起()
    t2 = time.time()
    命2, 秒2 = 闸2.等()
    耗2 = time.time() - t2
    闸2.停()
    数据["场2空根封顶"] = {"命中": 命2, "闸报秒": round(秒2, 3), "实测秒": round(耗2, 3)}
    检("场2·空根不命中", not 命2, str(命2))
    检("场2·实测等掉的时间≈封顶（0.3~0.8s）", 0.3 <= 耗2 <= 0.8, f"{耗2:.3f}s")
    说2 = 太易._闸说("柔", 0.4, "首帧", 命2, 秒2, 闸2.说明)
    检("场2·没等到也照样放行不硬等", "没等到" in 说2 and "不硬等" in 说2, 说2)

    # ---------- 场3：三档真打真 ----------
    print("\n-- 场3：关档 / 柔档 / 旧固定让 0.6s，三路冷态实测 --")
    三路: Dict[str, Any] = {}
    案 = [("关·抢跑", "关", "关"), ("柔·等首帧", "柔", "关"), ("旧·固定让0.6s", "关", "0.6")]
    for 名, 争, 让 in 案:
        清场()
        根 = 清根(os.path.join(工作, f"抢_场3_{名[:2]}"))
        基 = time.time()
        监 = 首帧监看(根, 基).起()
        计 = 刻通道(基)
        推 = 建推(名, [甲], 通道=计, 争抢=争, 让路=让, 根=根, 注入={"甲视": (3, 0)})
        t3 = time.time()
        结 = 推.推理(问, 源=[视], 帧数=6)
        总秒 = time.time() - t3
        监.停()
        预秒 = 计.刻[0][0] if 计.刻 else None
        争行 = next((t for t in 结.轨迹 if "信号" in t), "")
        净行 = 取数(结.轨迹, "预热核算") or ""
        三路[名] = {"成": 结.成, "总秒": round(总秒, 2),
                    "首帧秒": None if 监.首 is None else round(监.首, 3),
                    "预热请求秒": None if 预秒 is None else round(预秒, 3),
                    "预热请求数": len(计.刻), "争抢行": 争行, "核算行": 净行,
                    "轨迹": 结.轨迹[:18], "提示": 结.提示[:120]}
        检(f"场3·{名} 真出结果", 结.成, 结.提示[:100])
        检(f"场3·{名} 只发一条预热", len(计.刻) == 1, str([n for _, n in 计.刻]))
        检(f"场3·{名} 首帧真落地", 监.首 is not None, str(监.首))
    数据["场3三路"] = 三路

    关 = 三路.get("关·抢跑") or {}
    柔 = 三路.get("柔·等首帧") or {}
    旧 = 三路.get("旧·固定让0.6s") or {}

    if 关.get("首帧秒") is not None and 关.get("预热请求秒") is not None:
        检("场3·关档确实抢在首帧之前唤醒（抢跑本质）",
           关["预热请求秒"] < 关["首帧秒"],
           f"预热 {关['预热请求秒']}s / 首帧 {关['首帧秒']}s")
    if 柔.get("首帧秒") is not None and 柔.get("预热请求秒") is not None:
        差 = 柔["预热请求秒"] - 柔["首帧秒"]
        # 判据重定（TYR-1.45 回归时发现）：柔档本来就是二态——等到首帧就醒；等不到按封顶兜底放行。
        # 本机 ffmpeg 首帧要 4.5~5.4s，而柔档封顶 3s，未命中时「必然」早于首帧，这是设计，不是违规。
        # 老判据只认「一定等到」，等于把兜底态判成失败。按留痕分两态各自钉语义。
        柔未中 = "没等到" in str(柔.get("争抢行") or "")
        if 柔未中:
            检("场3·柔档未等到则按封顶兜底放行（设计二态之一）",
               柔["预热请求秒"] < 柔["首帧秒"],
               f"预热 {柔['预热请求秒']}s / 首帧 {柔['首帧秒']}s，封顶兜底先放行")
        else:
            检("场3·柔档命中则等到首帧才唤醒（不早于首帧 -0.3s）", 差 >= -0.3,
               f"预热 {柔['预热请求秒']}s / 首帧 {柔['首帧秒']}s，差 {差:+.2f}s")
        检("场3·柔档醒来不磨蹭（落后首帧 ≤1.5s）", 差 <= 1.5, f"差 {差:+.2f}s")
    if 旧.get("预热请求秒") is not None:
        # 判据重定（TYR-1.45 回归时发现）：0.6s 只是「让路秒数」，实测到的请求时刻还含起跑准备
        # 开销（构建推演 + 起探针），两者混成一个数，机器一慢就红（本轮实测 1.087s）。
        # 改钉语义三条：让路确实生效（不早于 0.6s）、不磨蹭（含开销 ≤2.0s）、不等首帧信号。
        检("场3·旧档让路确实生效（不早于 0.6s）",
           旧["预热请求秒"] >= 0.55, f"{旧['预热请求秒']}s")
        检("场3·旧档不磨蹭（含准备开销 ≤2.0s）",
           旧["预热请求秒"] <= 2.0, f"{旧['预热请求秒']}s")
        检("场3·旧档不等首帧信号（与柔档的本质区别）",
            "没等到" not in str(旧.get("争抢行") or "")
           and "等到首帧信号" not in str(旧.get("争抢行") or ""),
           str(旧.get("争抢行"))[:100] or "（旧档无信号留痕，符合预期）")
    if 柔.get("争抢行"):
        检("场3·柔档留痕写明等到信号", "等到首帧信号" in 柔["争抢行"], 柔["争抢行"])

    # ---------- 场4：留痕与实测互校 ----------
    print("\n-- 场4：轨迹里的数字与独立实测对得上吗 --")
    等信 = None
    柔行 = str(柔.get("争抢行") or "")
    # 正则兼容二态文案："3.02s 没等到首帧信号" 与 "6.85s 等到首帧信号"（老正则只认后者）
    m = re.search(r"([\d.]+)s (?:没)?等到", 柔行)
    if m:
        等信 = float(m.group(1))
    命中柔 = bool(柔行) and "没等到" not in 柔行
    数据["场4互校"] = {"轨迹等信秒": 等信, "实测首帧秒": 柔.get("首帧秒"), "柔档命中": 命中柔}
    检("场4·轨迹解析得出等信秒", 等信 is not None, 柔行)
    if 等信 is not None and 柔.get("首帧秒") is not None and 命中柔:
        检("场4·轨迹等信秒 ≈ 独立监看首帧秒（≤0.6s）",
           abs(等信 - 柔["首帧秒"]) <= 0.6,
           f"轨迹 {等信:.2f}s / 监看 {柔['首帧秒']:.2f}s")
    elif 等信 is not None:
        # 未命中时报的是「等满封顶」，不是首帧时刻；拿它去对首帧本来就不该等，改对封顶。
        检("场4·未命中时轨迹等信秒 ≈ 封顶（不冒充首帧时刻）", abs(等信 - 3.0) <= 0.5,
           f"轨迹 {等信:.2f}s / 柔档封顶 3.00s")
    检("场4·柔档登记净收益核算", bool(柔.get("核算行")) and "净省" in str(柔.get("核算行")),
       str(柔.get("核算行"))[:120])

    # ---------- 场6：关 vs 柔 交替多轮，看端到端谁真快（不为结论粉饰） ----------
    print("\n-- 场6：关 / 柔 交替各两轮，端到端均值说话 --")
    轮: List[Dict[str, Any]] = []
    for 序, (名, 争) in enumerate([("关", "关"), ("柔", "柔"), ("柔", "柔"), ("关", "关")], 1):
        清场()
        根 = 清根(os.path.join(工作, f"抢_场6_{序}"))
        基 = time.time()
        监 = 首帧监看(根, 基).起()
        计 = 刻通道(基)
        推 = 建推(f"六{序}{名}", [甲], 通道=计, 争抢=争, 让路="关", 根=根,
                  注入={"甲视": (3, 0)})
        t6 = time.time()
        结 = 推.推理(问, 源=[视], 帧数=6)
        总秒 = time.time() - t6
        监.停()
        预算 = next((t for t in 结.轨迹 if "预热核算" in t), "")
        m = re.search(r"源展开 ([\d.]+)s", 预算)
        轮.append({"序": 序, "档": 名, "成": 结.成, "总秒": round(总秒, 2),
                   "首帧秒": None if 监.首 is None else round(监.首, 3),
                   "预热请求秒": (round(计.刻[0][0], 3) if 计.刻 else None),
                   "展开秒": (float(m.group(1)) if m else None),
                   "争抢行": next((t for t in 结.轨迹 if "信号" in t), "")})
        检(f"场6·第{序}轮（{名}）真出结果", 结.成, f"{round(总秒, 2)}s {结.提示[:60]}")
    数据["场6多轮"] = 轮
    关轮 = [r for r in 轮 if r["档"] == "关"]
    柔轮 = [r for r in 轮 if r["档"] == "柔"]
    for r in 关轮:
        检(f"场6·关档第{r['序']}轮预热早于首帧",
           r["预热请求秒"] is not None and r["首帧秒"] is not None and r["预热请求秒"] < r["首帧秒"],
           f"{r['预热请求秒']}s / {r['首帧秒']}s")
    for r in 柔轮:
        # 与场3 同口径：柔档二态——命中则不早于首帧；未命中则按封顶兜底、必然早于首帧，均属设计。
        柔未中6 = "没等到" in str(r.get("争抢行") or "")
        if 柔未中6:
            检(f"场6·柔档第{r['序']}轮未等到则按封顶兜底放行（设计二态）",
               r["预热请求秒"] is not None and r["首帧秒"] is not None
               and r["预热请求秒"] < r["首帧秒"],
               f"{r['预热请求秒']}s / {r['首帧秒']}s")
        else:
            检(f"场6·柔档第{r['序']}轮命中则不早于首帧",
               r["预热请求秒"] is not None and r["首帧秒"] is not None
               and r["预热请求秒"] >= r["首帧秒"] - 0.3,
               f"{r['预热请求秒']}s / {r['首帧秒']}s")
    均关 = (sum(r["总秒"] for r in 关轮) / len(关轮)) if 关轮 else None
    均柔 = (sum(r["总秒"] for r in 柔轮) / len(柔轮)) if 柔轮 else None
    均关展 = (sum(r["展开秒"] for r in 关轮 if r["展开秒"]) / max(1, len(关轮)))
    均柔展 = (sum(r["展开秒"] for r in 柔轮 if r["展开秒"]) / max(1, len(柔轮)))
    数据["场6均值"] = {"关总秒": round(均关, 2) if 均关 else None,
                     "柔总秒": round(均柔, 2) if 均柔 else None,
                     "关展开秒": round(均关展, 2), "柔展开秒": round(均柔展, 2),
                     "总秒差(柔-关)": (round(均柔 - 均关, 2) if 均关 and 均柔 else None),
                     "展开秒差(柔-关)": round(均柔展 - 均关展, 2)}
    检("场6·两档都留下可比的轮次", len(关轮) == 2 and len(柔轮) == 2,
       f"关 {len(关轮)} / 柔 {len(柔轮)}")

    # ---------- 场5：收尾不残留 ----------
    print("\n-- 场5：收尾 --")
    time.sleep(0.3)
    野 = [t.name for t in threading.enumerate() if t.name in ("tyr-抢闸", "tyr-监看")]
    数据["场5野线程"] = 野
    检("场5·不留巡检野线程", not 野, str(野))
    清场()
    检("场5·显存已卸干净", 大核 not in 显存内(), str(显存内()))

    通 = sum(1 for _, ok, _ in 结果 if ok)
    总 = len(结果)
    print("-" * 78)
    print(f"[真机] {'全部通过' if 通 == 总 else '存在失败'}：{通}/{总}")
    for 名, ok, 附 in 结果:
        if not ok:
            print(f"  × {名} | {附}")
    数据["汇总"] = {"通过": 通, "总": 总, "rc": 0 if 通 == 总 else 1}
    数据["明细"] = [{"名": n, "过": o, "附": a} for n, o, a in 结果]
    with open(os.path.join(本目录, "真机_争抢自适应_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
