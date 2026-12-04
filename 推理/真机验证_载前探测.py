# -*- coding: utf-8 -*-
"""TYR-1.18 加载前置探测 · 真机验证

验的不是"多了一个开关"，而是五件真事：
  ① 体积真取得回来 —— /api/tags 里这个模型的字节数，与磁盘上的权重是一个量级；
  ② 估载秒不是拍脑袋 —— 用 350MB/s 估出的加载秒与真机冷加载实测差多少（如实记账）；
  ③ 展台账是活的 —— 本轮真跑出来的「源展开」秒能落盘，下一轮估展开直接用它；
  ④ 三门真会拦 —— 默认带宽照发；带宽压低（超容门）、显存调小（装不下门）时预热请求
     真的一条都不发，且轨迹写明为什么；
  ⑤ 默认不误杀 —— 默认配置下的净省与 1.17 同一量级，不因多判一道门把收益判没了。

真机模型：qwen2.5vl:7b；素材：ffmpeg 现造 40s 720p。
只读本地接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_载前探测.py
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
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402
import 多模态源 as 多模  # noqa: E402

后端 = 太易.后端
体质台账 = 太易.体质台账
太易推理器 = 太易.太易推理器
展台账 = 太易.展台账

本机 = "http://127.0.0.1:11434"
大核 = "qwen2.5vl:7b"
问 = "这段视频在讲什么？只答看到的画面内容。"

_戳 = time.strftime("%H%M%S")
工作 = os.path.join(tempfile.gettempdir(), "tyr118_真机_" + _戳)
os.makedirs(工作, exist_ok=True)

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def _get(路: str, 超时: float = 10.0) -> Dict[str, Any]:
    with urllib.request.urlopen(本机 + 路, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(路: str, 体: Dict[str, Any], 超时: float = 300.0) -> Dict[str, Any]:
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


def 新根(名: str) -> str:
    """每场用独立新根，不删任何旧目录。"""
    根 = os.path.join(工作, "根_" + 名)
    if os.path.isdir(根):
        for 子 in sorted(os.listdir(根)):
            途 = os.path.join(根, 子)
            if os.path.isfile(途):
                try:
                    os.remove(途)
                except OSError:
                    pass
    os.makedirs(根, exist_ok=True)
    return 根


def 台账路径(名: str) -> str:
    p = os.path.join(工作, f"账_{名}.json")
    if os.path.exists(p):
        os.remove(p)
    return p


def 展账路径(名: str) -> str:
    p = os.path.join(工作, f"展账_{名}.json")
    if os.path.exists(p):
        os.remove(p)
    return p


def 建推(名: str, 后端表: List[后端], 通道: Any = None, 根: Optional[str] = None,
        载前: bool = True, 带宽: float = 太易.载带宽默认, 容: float = 太易.载容默认,
        显存总: float = 太易.显存总默认, 账路: Optional[str] = None) -> 太易推理器:
    账 = 体质台账(台账路径(名))
    for _ in range(3):
        账.记("震", 后端表[0].名, True, 1.0)
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=False, 台账=账,
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=True, 显存阈=120.0,
                      争抢档="关", 缓存根=根, 载前探测=载前, 载带宽=带宽,
                      载容=容, 显存总=显存总, 展账路径=账路)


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


def 秒数(文: Optional[str]) -> Optional[float]:
    if not 文:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*s", 文)
    return float(m.group(1)) if m else None


def 冷加载秒() -> Optional[float]:
    """清场后对同一份权重发一个极小请求，量到的就是"真加载 + 一次 1 token"。"""
    清场()
    t = time.time()
    try:
        _post("/api/chat", {"model": 大核, "messages": [{"role": "user", "content": "1"}],
                            "stream": False, "keep_alive": "30m",
                            "options": {"num_predict": 1}}, 超时=600.0)
    except Exception as e:  # noqa: BLE001
        print(f"冷加载实测失败：{e}")
        return None
    return time.time() - t


def 主() -> int:
    print("=" * 78)
    print("TYR-1.18 加载前置探测 · 真机验证（先算这次加载藏不藏得住，再决定要不要唤醒）")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·多模态大核齐备", 大核 in 标签, 大核)

    甲 = 探针()

    视 = os.path.join(工作, "载前素材_40s.mp4")
    好, 错 = 造视频(视)
    检("环境·40s 720p 素材生成", 好 and os.path.getsize(视) > 1e5,
       错 if not 好 else f"{os.path.getsize(视) / 1e6:.1f}MB")
    if not os.path.isfile(视):
        print("缺素材，无法继续")
        return 1

    # ---------- 场0：体积真取得回来 ----------
    print("\n-- 场0：/api/tags 里这个模型的体积，到底取不取得到 --")
    零根 = 新根("场0")
    零账 = 展账路径("场0")
    推0 = 建推("零", [甲], 根=零根, 账路=零账)
    体0, 说0 = 推0._量体(甲)
    真体 = 0.0
    for m in (标签体.get("models") or []):
        if str(m.get("name") or "") == 大核:
            真体 = float(m.get("size") or 0.0)
    估0 = 太易._估载(体0, 太易.载带宽默认)
    数据["场0体积"] = {"取回字节": 体0, "tags字节": 真体, "说": 说0,
                      "人话": 太易._量说(体0), "估载秒": None if 估0 is None else round(估0, 2)}
    检("场0·体积取得回来", 体0 is not None and 体0 > 1e9, f"{体0}")
    检("场0·与 /api/tags 记录对得上", 体0 is not None and abs(体0 - 真体) <= 1.0,
       f"{体0} / {真体}")
    检("场0·体积说人话", bool(太易._量说(体0)) and 太易._量说(体0) != "未知",
       f"{太易._量说(体0)}，按 {太易.载带宽默认:.0f}MB/s 估加载 {估0:.1f}s" if 估0 else "")
    检("场0·非本机不碰云端", 推0._量体(后端(名="云", 平台="ollama", 层级=0, 五行="木",
                                      域=("震", "坤", "*"), 地址="https://api.example.com/v1/chat/completions",
                                      模型=大核, 超时=5.0, 多模态=True))[0] is None, "")

    # ---------- 场1：估载秒 vs 真机冷加载 ----------
    print("\n-- 场1：350MB/s 估出来的加载秒，与冷加载实测差多少 --")
    实载 = 冷加载秒()
    比 = (实载 / 估0) if (实载 and 估0) else None
    数据["场1估载对实测"] = {"估载秒": None if 估0 is None else round(估0, 2),
                          "冷加载实测秒": None if 实载 is None else round(实载, 2),
                          "实测/估": None if 比 is None else round(比, 2)}
    检("场1·冷态真加载量得到", 实载 is not None and 实载 > 1.0,
       f"{实载:.2f}s" if 实载 else "")
    检("场1·估载与实测同一量级（0.15~4 倍）",
       比 is not None and 0.15 <= 比 <= 4.0,
       f"估 {估0:.1f}s / 实测 {实载:.2f}s，实测是估的 {比:.2f} 倍" if 比 else "")

    # ---------- 场2：展台账是活的 ----------
    print("\n-- 场2：真跑一轮，源展开秒有没有记进展台账 --")
    清场()
    根2 = 新根("场2")
    账2 = 展账路径("场2")
    推2 = 建推("二", [甲], 根=根2, 账路=账2)
    t2 = time.time()
    结2 = 推2.推理(问, 源=[视], 帧数=6)
    总2 = time.time() - t2
    载轨2 = [t for t in 结2.轨迹 if "加载前置探测" in t]
    核2 = 取数(结2.轨迹, "预热核算") or ""
    实展2 = 秒数(核2)
    账活 = 展台账(账2)
    数据["场2展台账"] = {"成": 结2.成, "总秒": round(总2, 2), "轨迹展开行": 核2,
                      "实测展开秒": 实展2, "台账": dict(账活.账),
                      "台账说": 账活.说明(), "载前行": 载轨2, "提示": 结2.提示[:120]}
    检("场2·真跑出结果", 结2.成, 结2.提示[:100])
    检("场2·轨迹有加载前置探测留痕", bool(载轨2), str(载轨2)[:200])
    检("场2·展台账落了视类样本",
       bool(账活.账.get("视")) and min(账活.账["视"]) > 0.0, str(账活.账))
    if 实展2 and 账活.账.get("视"):
        差2 = abs(账活.账["视"][0] - 实展2)
        检("场2·台账记的就是本轮实测（≤0.5s）", 差2 <= 0.5,
           f"台账 {账活.账['视'][0]:.2f}s / 轨迹 {实展2:.2f}s")

    # 第二轮：同一份台账，估展开立刻有本机样本
    估展 = 账活.估("视")
    清场()
    推2b = 建推("二乙", [甲], 根=新根("场2b"), 账路=账2)
    目2b, 轨2b = 推2b._载前决(甲, [视])
    数据["场2第二轮估展"] = {"估展秒": None if 估展 is None else round(估展, 2),
                          "轨迹": 轨2b}
    检("场2·第二轮估得出展开秒", 估展 is not None and 估展 > 0.0,
       f"{估展:.2f}s" if 估展 else "")
    检("场2·轨迹引用本机样本",
       any("同类展开实测" in t for t in 轨2b), str(轨2b)[:220])

    # ---------- 场3：三门真会拦 ----------
    print("\n-- 场3：默认照发 / 带宽压低（超容门）/ 显存调小（装不下门）/ 关掉不问 --")
    四路: Dict[str, Any] = {}
    案3 = [
        ("默认·照发", dict(载前=True)),
        ("超容·带宽5", dict(载前=True, 带宽=5.0)),
        ("装不下·显存1G", dict(载前=True, 显存总=1.0)),
        ("关·不问", dict(载前=False)),
    ]
    for 名3, 参3 in 案3:
        清场()
        根3 = 新根("场3_" + 名3.split("·")[0])
        计3 = 刻通道(time.time())
        推3 = 建推("三" + 名3.split("·")[0], [甲], 通道=计3, 根=根3, 账路=账2, **参3)
        t3 = time.time()
        结3 = 推3.推理(问, 源=[视], 帧数=6)
        总3 = time.time() - t3
        载行3 = [t for t in 结3.轨迹 if "加载前置探测" in t]
        核行3 = 取数(结3.轨迹, "预热核算") or ""
        四路[名3] = {"成": 结3.成, "总秒": round(总3, 2),
                    "预热请求数": len(计3.刻), "载前行": 载行3,
                    "展开秒": 秒数(核行3), "提示": 结3.提示[:120]}
        检(f"场3·{名3} 真出结果", 结3.成, f"{round(总3, 2)}s {结3.提示[:80]}")
    数据["场3四路"] = 四路

    默3 = 四路.get("默认·照发") or {}
    超3 = 四路.get("超容·带宽5") or {}
    装3 = 四路.get("装不下·显存1G") or {}
    关3 = 四路.get("关·不问") or {}

    检("场3·默认带宽下预热照发（不误杀）", 默3.get("预热请求数") == 1,
       str(默3.get("预热请求数")))
    检("场3·默认轨迹写明可藏",
       any("可藏" in t for t in (默3.get("载前行") or [])),
       str(默3.get("载前行"))[:220])
    检("场3·带宽压低后预热一条都不发", 超3.get("预热请求数") == 0,
       str(超3.get("预热请求数")))
    检("场3·超容门留痕：藏不住 + 不发",
       any("藏不住" in t for t in (超3.get("载前行") or []))
       and any("本轮不发预热" in t for t in (超3.get("载前行") or [])),
       str(超3.get("载前行"))[:260])
    检("场3·显存调小后预热一条都不发", 装3.get("预热请求数") == 0,
       str(装3.get("预热请求数")))
    检("场3·装不下门留痕写明 offload",
       any("offload" in t for t in (装3.get("载前行") or [])),
       str(装3.get("载前行"))[:260])
    检("场3·关掉后预热照发且不写探测行",
       关3.get("预热请求数") == 1 and not (关3.get("载前行") or []),
       f"预热 {关3.get('预热请求数')} / 载前行 {关3.get('载前行')}")
    检("场3·被拦后主调用照样成事",
       bool(超3.get("成")) and bool(装3.get("成")), "超容/装不下两路均有结果")

    # ---------- 场4：默认配置下不误杀（开 vs 关 交替各两轮） ----------
    print("\n-- 场4：载前探测 开 / 关 交替各三轮，端到端均值说话 --")
    轮4: List[Dict[str, Any]] = []
    for 序4, 开否 in [(1, True), (2, False), (3, False), (4, True), (5, False), (6, True)]:
        清场()
        根4 = 新根(f"场4_{序4}")
        计4 = 刻通道(time.time())
        推4 = 建推(f"四{序4}", [甲], 通道=计4, 根=根4, 载前=开否, 账路=账2)
        t4 = time.time()
        结4 = 推4.推理(问, 源=[视], 帧数=6)
        总4 = time.time() - t4
        核4 = 取数(结4.轨迹, "预热核算") or ""
        m4 = re.search(r"源展开 ([\d.]+)s", 核4)
        轮4.append({"序": 序4, "载前": "开" if 开否 else "关", "成": 结4.成,
                   "总秒": round(总4, 2), "预热请求数": len(计4.刻),
                   "展开秒": float(m4.group(1)) if m4 else None,
                   "净省行": 核4, "提示": 结4.提示[:80]})
        检(f"场4·第{序4}轮（{'开' if 开否 else '关'}）真出结果", 结4.成,
           f"{round(总4, 2)}s")
    数据["场4多轮"] = 轮4
    开轮4 = [r for r in 轮4 if r["载前"] == "开"]
    关轮4 = [r for r in 轮4 if r["载前"] == "关"]
    均开4 = sum(r["总秒"] for r in 开轮4) / max(1, len(开轮4))
    均关4 = sum(r["总秒"] for r in 关轮4) / max(1, len(关轮4))
    数据["场4均值"] = {"开总秒": round(均开4, 2), "关总秒": round(均关4, 2),
                     "差(开-关)": round(均开4 - 均关4, 2)}
    极开4 = (max(r["总秒"] for r in 开轮4) - min(r["总秒"] for r in 开轮4)) if 开轮4 else 0.0
    极关4 = (max(r["总秒"] for r in 关轮4) - min(r["总秒"] for r in 关轮4)) if 关轮4 else 0.0
    噪4 = (极开4 + 极关4) / 2.0
    数据["场4均值"].update({"开极差": round(极开4, 2), "关极差": round(极关4, 2),
                         "噪声带": round(噪4, 2)})
    检("场4·开的三轮预热都照发（默认不误杀）",
       len(开轮4) == 3 and all(r["预热请求数"] == 1 for r in 开轮4),
       str([r["预热请求数"] for r in 开轮4]))
    检("场4·关的三轮同样只发一条",
       len(关轮4) == 3 and all(r["预热请求数"] == 1 for r in 关轮4),
       str([r["预热请求数"] for r in 关轮4]))
    检("场4·两档端到端同一量级（|差| ≤ 两档极差均出的噪声带）",
       abs(均开4 - 均关4) <= max(噪4, 0.5),
       f"开 {均开4:.2f}s / 关 {均关4:.2f}s，差 {均开4 - 均关4:+.2f}s，"
       f"噪声带 {噪4:.2f}s（开极差 {极开4:.2f} / 关极差 {极关4:.2f}）")

    # ---------- 场5：收尾不留残留 ----------
    print("\n-- 场5：收尾 --")
    time.sleep(0.3)
    野5 = [t.name for t in threading.enumerate()
          if t.name in ("tyr-抢闸", "tyr-监看", "tyr-预热", "tyr-预热线")]
    数据["场5野线程"] = 野5
    检("场5·不留预热野线程", not 野5, str(野5))
    清场()
    检("场5·显存已卸干净", 大核 not in 显存内(), str(显存内()))

    状5 = 建推("五", [甲], 根=新根("场5"), 账路=账2).状态()
    数据["场5状态字段"] = {k: 状5.get(k) for k in
                       ("载前探测", "载带宽", "载容秒", "载倍", "显存总GB", "展台账")}
    检("场5·状态里看得见参数与台账",
       bool(状5.get("载前探测")) and float(状5.get("载带宽") or 0) > 0
       and isinstance(状5.get("展台账"), dict) and bool(状5.get("展台账")),
       str(数据["场5状态字段"])[:260])

    # ---------- 汇总 ----------
    通 = sum(1 for _, ok, _ in 结果 if ok)
    总 = len(结果)
    print("-" * 78)
    print(f"[真机] {'全部通过' if 通 == 总 else '存在失败'}：{通}/{总}")
    for 名, ok, 附 in 结果:
        if not ok:
            print(f"  × {名} | {附}")
    数据["汇总"] = {"通过": 通, "总": 总, "rc": 0 if 通 == 总 else 1}
    数据["明细"] = [{"名": n, "过": o, "附": a} for n, o, a in 结果]
    数据["环境"] = {"ollama": 本机, "模型": 大核, "工作目录": 工作,
                  "载带宽默认": 太易.载带宽默认, "载容默认": 太易.载容默认,
                  "版本": getattr(太易, "版本", "")}
    with open(os.path.join(本目录, "真机_载前探测_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
