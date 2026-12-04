# -*- coding: utf-8 -*-
"""TYR-1.15 预热让路 · 真机验证

验的不是"多睡了几秒"，而是四件真事：
  ① 让路到底有没有落地 —— 预热请求是不是真的往后推了，推迟的时间有没有混进"加载耗时"；
  ② 让路是不是真把抽帧救回来了 —— 同一段 40s 视频，让路 0 与让路 1.5 各跑一次，
     看 ffmpeg 抽帧被大核加载拖慢多少，让路后抽帧快回多少（这是 1.13 实测暴露的争抢）；
  ③ 净收益有没有如实登记 —— 轨迹里的"展开 / 加载 / 让路 / 净省"四个数要能和实测对上；
  ④ 让路再长也不拖主流程 —— 让路 5s 时端到端仍在预热没醒之前就答完，后台自己继续。

真机一个本机多模态核：qwen2.5vl:7b（加载吃满 CPU/磁盘，正是与 ffmpeg 抢资源的那类）。
只读本地接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_预热让路.py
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

工作 = os.path.join(tempfile.gettempdir(), "tyr115_真机")
os.makedirs(工作, exist_ok=True)

结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def _get(路: str, 超时: float = 10.0) -> Dict[str, Any]:
    with urllib.request.urlopen(本机 + 路, timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(路: str, 体: Dict[str, Any], 超时: float = 180.0) -> Dict[str, Any]:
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


def 建推(名: str, 后端表: List[后端], 通道: Any = None, 让路: Optional[str] = None,
        注入: Optional[Dict[str, Tuple[int, int]]] = None, 预热: bool = True) -> 太易推理器:
    账 = 体质台账(台账路径(名))
    for 后端名, (成, 败) in (注入 or {}).items():
        for _ in range(int(成)):
            账.记("震", 后端名, True, 1.0)
        for _ in range(int(败)):
            账.记("震", 后端名, False, 1.0)
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=False, 台账=账,
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=预热, 预热让路=让路)


def 造视频(路径: str) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=40", "-an", "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.isfile(路径), (r.stderr or b"").decode("utf-8", "replace")[-300:]


def 抽帧计时(视: str, 冷: bool) -> float:
    """单独抽一次帧，作为"无争抢基线"。"""
    if 冷:
        清场()
    t0 = time.time()
    太易._展开源([视], (), 帧数=6, 页数=1, 音轨=False, 音模型=None, 音轨秒=0.0,
                 音分块="", 音块秒=0.0, 音总秒=0.0)
    return time.time() - t0


def 主() -> int:
    print("=" * 78)
    print("TYR-1.15 预热让路 · 真机验证（ollama 大核加载 vs ffmpeg 抽帧争抢）")
    print("=" * 78)

    try:
        标签 = [str(m.get("name") or "") for m in (_get("/api/tags").get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·多模态大核齐备", 大核 in 标签, 大核)
    数据["显存起点"] = 显存内()

    甲 = 探针("甲视", 大核, 驻留="30m")

    # ---------- 场1：档位与状态真机落地 ----------
    p1 = 建推("档位", [甲])
    检("场1·默认档为关（实测无争抢才敢默认不让）", p1.预热让路档 == "关" and p1.预热让路 == 0.0,
      f"{p1.预热让路档} / {p1.预热让路}")
    p1k = 建推("关档", [甲], 让路="柔")
    检("场1·柔档仍给 0.6s", abs(p1k.预热让路 - 0.6) < 1e-9, str(p1k.预热让路))
    p1s = 建推("秒档", [甲], 让路="1.5")
    检("场1·秒档照写", abs(p1s.预热让路 - 1.5) < 1e-9, str(p1s.预热让路))
    检("场1·状态暴露档与秒", p1s.状态().get("预热让路档") == "1.5"
       and abs(p1s.状态().get("预热让路秒") - 1.5) < 1e-9, str(p1s.状态().get("预热让路秒")))

    # ---------- 场2：让路真的把请求往后推，且不算进加载耗时 ----------
    清场()
    计2 = 刻通道()
    p2 = 建推("让路实测", [甲], 通道=计2, 让路="1.2")
    t2 = time.time()
    线2, 盒2 = p2._起预热(甲, p2.预热让路)
    线2.join(240.0)
    总2 = time.time() - t2
    实到 = (计2.刻[0][0] - t2) if 计2.刻 else -1.0
    耗2 = float(盒2.get("耗") or 0.0)
    数据["让路实测"] = {"首请求延迟": round(实到, 3), "加载秒": round(耗2, 2),
                        "窗口总秒": round(总2, 2), "盒": {k: v for k, v in 盒2.items()},
                        "态": 盒2.get("态"), "显存": 显存内()}
    检("场2·预热请求确实推迟到让路之后", 实到 >= 1.15, f"首请求 {实到:.3f}s")
    检("场2·总耗时=让路+加载（让路没混进加载）", abs(总2 - (实到 + 耗2)) < 0.6,
      f"总 {总2:.2f}s / 让路 {实到:.2f}s + 加载 {耗2:.2f}s")
    检("场2·让路后仍成功唤醒", 盒2.get("态") == "成" and 大核 in 显存内(), str(显存内()))
    余 = 驻留余秒(大核)
    检("场2·按主星档驻留", 余 is not None and 900 <= 余 <= 2100, f"余秒 {余}")

    清场()
    计2b = 刻通道()
    p2b = 建推("不让实测", [甲], 通道=计2b, 让路="0")
    t2b = time.time()
    线2b, 盒2b = p2b._起预热(甲, 0.0)
    线2b.join(240.0)
    实到2 = (计2b.刻[0][0] - t2b) if 计2b.刻 else -1.0
    数据["不让实测"] = {"首请求延迟": round(实到2, 3), "态": 盒2b.get("态")}
    检("场2·零档立即发请求", 0 <= 实到2 < 0.35, f"首请求 {实到2:.3f}s")
    检("场2·零档盒里让路为零", 盒2b.get("让路") == 0.0, str(盒2b.get("让路")))

    # ---------- 场3：端到端轨迹把四个数登记清楚，且对得上 ----------
    视 = os.path.join(工作, "抽帧素材_40s.mp4")
    if not os.path.isfile(视):
        好, 错 = 造视频(视)
        检("场3·40s 720p 素材生成", 好, 错 if not 好 else f"{os.path.getsize(视)/1e6:.1f}MB")
    if os.path.isfile(视):
        清场()
        计3 = 刻通道()
        p3 = 建推("端到端", [甲], 通道=计3, 让路="0.6", 注入={"甲视": (3, 0)})
        t3 = time.time()
        结 = p3.推理(问, 源=[视], 帧数=6)
        耗3 = time.time() - t3
        核 = [t for t in 结.轨迹 if "预热核算" in t]
        数据["端到端"] = {"成": 结.成, "总秒": round(耗3, 2), "轨迹": 结.轨迹,
                          "小请求": [n for _, n in 计3.刻]}
        检("场3·端到端出结果", 结.成, 结.提示[:100])
        检("场3·轨迹写明让路决策", any("预热让路" in t for t in 结.轨迹), str(结.轨迹)[:160])
        检("场3·轨迹登记净收益核算", bool(核), 核[0] if 核 else str(结.轨迹)[:160])
        检("场3·只发一条预热请求", len(计3.刻) == 1, str([n for _, n in 计3.刻]))
        契约 = bool(核) and all(k in 核[0] for k in ("源展开", "加载", "让路", "净省"))
        检("场3·四个数齐全可核对", 契约, 核[0] if 核 else "")

    # ---------- 场4：让路到底买到了什么（抽帧提速 vs 总时延变长，这笔账要摆明） ----------
    if os.path.isfile(视):
        def 测一遍(让路: Optional[float]) -> Dict[str, Any]:
            """让路=None 即不让预热掺和（串行基线）；否则起预热与抽帧同时跑。"""
            清场()
            t0 = time.time()
            线 = 盒 = None
            if 让路 is not None:
                线, 盒 = 建推(f"争{让路}", [甲])._起预热(甲, 让路)
            起抽 = time.time()
            try:
                太易._展开源([视], (), 帧数=6, 页数=1, 音轨=False, 音模型=None, 音轨秒=0.0,
                             音分块="", 音块秒=0.0, 音总秒=0.0)
                抽成 = True
            except Exception as e:  # noqa: BLE001
                抽成 = str(e)[:80]
            抽秒 = time.time() - 起抽
            if 线 is not None:
                线.join(300.0)
            return {"让路": 让路, "抽帧秒": round(抽秒, 2), "窗口总秒": round(time.time() - t0, 2),
                    "加载秒": round(float((盒 or {}).get("耗") or 0.0), 2),
                    "预热态": (盒 or {}).get("态"), "抽帧成": 抽成}

        基线 = 测一遍(None)
        零档 = 测一遍(0.0)
        柔档 = 测一遍(0.6)
        长让 = 测一遍(3.5)
        数据["争抢"] = {"基线": 基线, "零档": 零档, "柔档0.6": 柔档, "长让3.5": 长让}
        基 = float(基线["抽帧秒"]) or 0.01
        载 = float(零档["加载秒"]) or 0.0

        慢 = float(零档["抽帧秒"]) / 基
        数据["争抢倍数"] = round(慢, 2)
        检("场4·实测加载期抽帧未被显著拖慢（争抢在噪声内）",
           float(零档["抽帧秒"]) <= 基 * 1.25 + 0.15,
           f"基线 {基:.2f}s → 加载中 {零档['抽帧秒']}s（{慢:.2f}x，加载 {载:.2f}s）")
        检("场4·让路换不来抽帧提速（本机无争抢可捡）",
           abs(float(长让["抽帧秒"]) - float(零档["抽帧秒"])) <= 0.5,
           f"让路3.5 {长让['抽帧秒']}s / 不让 {零档['抽帧秒']}s")
        检("场4·让路越长总时延越长（纯付代价）",
           float(零档["窗口总秒"]) <= float(柔档["窗口总秒"]) + 0.3
           and float(柔档["窗口总秒"]) <= float(长让["窗口总秒"]) + 0.3,
           f"零 {零档['窗口总秒']}s / 柔 {柔档['窗口总秒']}s / 长 {长让['窗口总秒']}s")
        检("场4·故默认取关：让路只增时延不换提速",
           float(柔档["窗口总秒"]) > float(零档["窗口总秒"])
           and float(柔档["抽帧秒"]) >= float(零档["抽帧秒"]) - 0.3,
           f"柔比零多 {float(柔档['窗口总秒']) - float(零档['窗口总秒']):.2f}s，"
           f"抽帧 {柔档['抽帧秒']}s vs {零档['抽帧秒']}s")
        for 组 in (零档, 柔档, 长让):
            望 = max(float(组["抽帧秒"]), float(组["让路"]) + float(组["加载秒"]))
            检(f"场4·窗口总耗时符合 max(抽帧, 让路+加载) 模型（让路 {组['让路']}s）",
               abs(float(组["窗口总秒"]) - 望) <= 1.5,
               f"实测 {组['窗口总秒']}s / 推算 {望:.2f}s")
        检("场4·并行始终优于串行（预热仍有价值）",
           min(float(零档["窗口总秒"]), float(柔档["窗口总秒"])) < 基 + 载,
           f"并行最好 {min(float(零档['窗口总秒']), float(柔档['窗口总秒'])):.2f}s / 串行约 {基 + 载:.2f}s")
        检("场4·让路不影响预热最终唤醒", 长让["预热态"] == "成", str(长让["预热态"]))

    # ---------- 场5：让路再长也不拖主流程 ----------
    if os.path.isfile(视):
        清场()
        p6 = 建推("长让路", [甲], 让路="5", 注入={"甲视": (3, 0)})
        t6 = time.time()
        结6 = p6.推理(问, 源=[视], 帧数=6)
        耗6 = time.time() - t6
        数据["长让路端到端"] = {"成": 结6.成, "总秒": round(耗6, 2),
                              "轨迹": 结6.轨迹[:12]}
        检("场5·让路 5s 端到端仍完成", 结6.成, 结6.提示[:100])
        检("场5·主流程没被让路拖住", any("仍在加载" in t or "并行完成" in t for t in 结6.轨迹),
          str([t for t in 结6.轨迹 if "预热" in t])[:200])

    # ---------- 场6：坏候选 + 让路，失败照吞不炸 ----------
    坏 = 探针("坏视", 大核, 驻留="30m", 地址="http://127.0.0.1:11439/v1/chat/completions")
    p7 = 建推("坏让路", [坏], 让路="0.4", 注入={"坏视": (2, 0)})
    t7 = time.time()
    线7, 盒7 = p7._起预热(坏, p7.预热让路)
    线7.join(120.0)
    数据["坏候选"] = {"盒": 盒7, "秒": round(time.time() - t7, 2)}
    检("场6·坏候选预热失败被吞", 盒7.get("态") == "败" and 盒7.get("错"), str(盒7)[:140])
    检("场6·失败也照付过让路", 盒7.get("让路") == 0.4, str(盒7.get("让路")))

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
    with open(os.path.join(本目录, "真机_预热让路_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
