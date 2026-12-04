# -*- coding: utf-8 -*-
"""TYR-1.14 预热择主 · 真机验证

验的不是"排序函数能不能返回列表"，而是三件真事：
  ① 择主到底跟什么走 —— 台账里谁真干成过活，就唤醒谁；数据反转，择主必须跟着反转；
  ② 被择主的那一个是否真被唤醒 —— 用 ollama /api/ps 看权重进没进显存、是哪个模型；
  ③ 驻留=0 只让位它自己 —— 1.13 的缺陷是"一个用完即卸的候选把整轮预热否掉"，这里证伪。

真机两个本机多模态探针：qwen2.5vl:7b（大核）与 llava:latest（小核），同挂 ollama。
只读本地接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_预热择主.py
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
小核 = "llava:latest"
问 = "这段视频在讲什么？只答看到的画面内容。"

工作 = os.path.join(tempfile.gettempdir(), "tyr114_真机")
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
    for m in (大核, 小核):
        卸载(m)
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


def 探针(名: str, 模: str, 多模态: bool = True, 驻留: str = "",
        地址: Optional[str] = None) -> 后端:
    return 后端(名=名, 平台="ollama", 层级=0, 五行="木", 域=("震", "坤", "*"),
                地址=(地址 or (本机 + "/v1/chat/completions")), 模型=模,
                超时=300.0, 多模态=多模态, 驻留=驻留)


class 数通道(太易.兼容通道):
    """包一层真通道，记下"预热这种极小上限请求"打到了哪个后端。"""

    def __init__(self) -> None:
        super().__init__()
        self.小请求: List[str] = []

    def 调用(self, *a, **k):  # noqa: ANN002, ANN003
        上限 = k.get("上限")
        if 上限 is None and len(a) >= 4:
            上限 = a[3]
        后 = a[0] if a else k.get("后端")
        if 上限 is not None and int(上限) <= 1:
            self.小请求.append(getattr(后, "名", "?"))
        return super().调用(*a, **k)


def 台账路径(名: str) -> str:
    p = os.path.join(工作, f"账_{名}.json")
    if os.path.exists(p):
        os.remove(p)
    return p


def 建推(名: str, 后端表: List[后端], 通道: Any = None, 注入: Optional[Dict[str, Tuple[int, int]]] = None,
        主星档: str = "30m", 允许远程: bool = False, 域: str = "震") -> 太易推理器:
    账 = 体质台账(台账路径(名))
    for 后端名, (成, 败) in (注入 or {}).items():
        for _ in range(int(成)):
            账.记(域, 后端名, True, 1.0)
        for _ in range(int(败)):
            账.记(域, 后端名, False, 1.0)
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=允许远程, 台账=账,
                      注入契约=False, 主星保活=True, 主星档=主星档, 预热抽帧=True)


def 造视频(路径: str) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=40", "-an", "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.isfile(路径), (r.stderr or b"").decode("utf-8", "replace")[-300:]


def 主() -> int:
    print("=" * 78)
    print("TYR-1.14 预热择主 · 真机验证（ollama 双本机候选）")
    print("=" * 78)

    try:
        标签 = [str(m.get("name") or "") for m in (_get("/api/tags").get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·双多模态探针齐备", 大核 in 标签 and 小核 in 标签, f"{大核} / {小核}")
    数据["显存起点"] = 显存内()

    甲 = 探针("甲视", 大核, 驻留="30m")
    乙 = 探针("乙视", 小核, 驻留="30m")

    # ---------- 场1：无样本时确定性择主（不猜、但要可复现） ----------
    p1 = 建推("无样本", [甲, 乙])
    目1, 说1 = p1._预热目标()
    目1b, 说1b = p1._预热目标()
    检("场1·无样本仍给出择主", 目1 is not None, 说1)
    检("场1·无样本按名字定序（可复现）", 目1 is not None and 目1b is not None
       and 目1.名 == 目1b.名 == "乙视", f"{getattr(目1, '名', '')} / {getattr(目1b, '名', '')}")
    检("场1·说明写明无样本", "无样本" in 说1, 说1)
    检("场1·驻留上抬到主星档", 目1 is not None and 目1.驻留 == "30m", str(getattr(目1, "驻留", "")))

    # ---------- 场2：择主跟台账走，且随数据反转 ----------
    p2 = 建推("偏甲", [甲, 乙], 注入={"甲视": (3, 0), "乙视": (0, 2)})
    目2, 说2 = p2._预热目标()
    检("场2·台账偏甲则择甲", 目2 is not None and 目2.名 == "甲视", 说2)
    检("场2·说明引用成败数据", "3成0败" in 说2, 说2)
    p2r = 建推("偏乙", [甲, 乙], 注入={"甲视": (0, 2), "乙视": (2, 0)})
    目2r, 说2r = p2r._预热目标()
    检("场2·台账反转则择主反转", 目2r is not None and 目2r.名 == "乙视", 说2r)
    检("场2·反转后数据同样入说", "2成0败" in 说2r, 说2r)
    p2s = 建推("倒序表", [乙, 甲], 注入={"甲视": (3, 0), "乙视": (0, 2)})
    目2s, _ = p2s._预热目标()
    检("场2·后端表顺序不影响择主", 目2s is not None and 目2s.名 == "甲视", str(getattr(目2s, "名", "")))
    p2h = 建推("高命中", [甲, 乙], 注入={"甲视": (1, 1), "乙视": (4, 1)})
    目2h, 说2h = p2h._预热目标()
    检("场2·同层比命中率择高", 目2h is not None and 目2h.名 == "乙视", 说2h)

    # ---------- 场2x：读的是本次任务的卦域，不是写死震（1.14 更正） ----------
    检("场2x·视频/PDF 源归震域", 太易._预域(["a.mp4"], None, 问) == "震"
       and 太易._预域(["a.pdf"], None, 问) == "震", "")
    检("场2x·纯音频按问句判卦", 太易._预域(["a.mp3"], None, 问) == 太易.判卦(问), "")
    检("场2x·显式域优先于源类型", 太易._预域(["a.mp4"], "坤", 问) == "坤", "")
    p2d = 建推("域坤", [甲, 乙], 注入={"甲视": (4, 0)}, 域="坤")
    目2d坤, _ = p2d._预热目标("坤")
    目2d震, 说2d震 = p2d._预热目标("震")
    检("场2x·按坤域读到台账择甲", 目2d坤 is not None and 目2d坤.名 == "甲视",
       str(getattr(目2d坤, "名", "")))
    检("场2x·同样数据在震域为空则按名字定序", 目2d震 is not None and 目2d震.名 == "乙视",
       str(说2d震))

    # ---------- 场3：多模态优先（唤醒一份顶两份） ----------
    非多 = 探针("文视", "qwen2.5:3b", 多模态=False, 驻留="30m")
    p3 = 建推("多模态先", [非多, 乙], 注入={"文视": (5, 0)})
    目3, 说3 = p3._预热目标()
    检("场3·纯文本核命中再高也让位于多模态", 目3 is not None and 目3.名 == "乙视", 说3)

    # ---------- 场4：驻留=0 只让位自己（1.13 缺陷回归） ----------
    零 = 探针("零视", 大核, 驻留="0")
    p4 = 建推("驻留零", [零, 乙], 注入={"零视": (5, 0), "乙视": (0, 1)})
    目4, 说4 = p4._预热目标()
    检("场4·驻留 0 的候选不择主", 目4 is not None and 目4.名 == "乙视", 说4)
    检("场4·剔除留痕写进说明", "已剔除驻留=0：零视" in 说4, 说4)
    p4z = 建推("全零", [零, 探针("零二", 小核, 驻留="0")])
    目4z, 说4z = p4z._预热目标()
    检("场4·全零才整轮不预热", 目4z is None and "用完即卸" in 说4z, 说4z)

    # ---------- 场5：云端候选不参与争抢 ----------
    云 = 后端(名="云视", 平台="glm", 层级=2, 五行="火", 域=("*",),
              地址="https://example.invalid/v1/chat/completions", 模型="glm-5.3", 多模态=True)
    p5 = 建推("含云端", [云, 乙], 注入={"云视": (9, 0)}, 允许远程=True)
    目5, 说5 = p5._预热目标()
    检("场5·云端不进本机预热候选", 目5 is not None and 目5.名 == "乙视", 说5)

    # ---------- 场6：被择主的那一个真被唤醒（显存实据） ----------
    清场()
    检("场6·起跑双核均不在显存", not (set(显存内()) & {大核, 小核}), str(显存内()))
    计 = 数通道()
    p6 = 建推("真唤醒", [甲, 乙], 通道=计, 注入={"甲视": (4, 0), "乙视": (0, 3)})
    目6, 说6 = p6._预热目标()
    检("场6·择主为甲视", 目6 is not None and 目6.名 == "甲视", 说6)
    线, 盒 = p6._起预热(目6 or 甲)
    线.join(180.0)
    余甲 = 驻留余秒(大核)
    数据["唤醒"] = {"态": 盒.get("态"), "耗": round(float(盒.get("耗") or 0), 2),
                    "显存": 显存内(), "余秒": round(余甲, 1) if 余甲 else None,
                    "请求去向": 计.小请求}
    检("场6·预热请求成功", 盒.get("态") == "成", str(盒)[:160])
    检("场6·权重确实进显存", 大核 in 显存内(), str(显存内()))
    检("场6·只唤醒被择主者（小核不占显存）", 小核 not in 显存内(), str(显存内()))
    检("场6·请求打给被择主者且恰一条", 计.小请求 == ["甲视"], str(计.小请求))
    检("场6·按主星档驻留 30m", 余甲 is not None and 900 <= 余甲 <= 2100, f"余秒 {余甲}")
    p6b = 建推("真唤醒反", [甲, 乙], 注入={"甲视": (0, 3), "乙视": (4, 0)})
    目6b, 说6b = p6b._预热目标()
    线2, 盒2 = p6b._起预热(目6b or 乙)
    线2.join(180.0)
    余乙 = 驻留余秒(小核)
    数据["唤醒反"] = {"态": 盒2.get("态"), "显存": 显存内(),
                      "余秒": round(余乙, 1) if 余乙 else None}
    检("场6·数据反转后改唤醒小核", 目6b is not None and 目6b.名 == "乙视"
       and 小核 in 显存内(), str(显存内()))

    # ---------- 场7：双候选只发一条预热请求（不重复加载、不抢显存） ----------
    清场()
    计7 = 数通道()
    视 = os.path.join(工作, "抽帧素材_40s.mp4")
    好, 错 = 造视频(视)
    检("场7·40s 720p 素材生成", 好, 错 if not 好 else f"{os.path.getsize(视)/1e6:.1f}MB")
    if 好:
        p7 = 建推("端到端", [甲, 乙], 通道=计7, 注入={"甲视": (4, 0), "乙视": (1, 2)})
        t0 = time.time()
        结 = p7.推理(问, 源=[视], 帧数=6)
        耗 = time.time() - t0
        数据["端到端"] = {"成": 结.成, "总秒": round(耗, 2), "轨迹": 结.轨迹,
                          "小请求": 计7.小请求}
        检("场7·端到端出结果", 结.成, 结.提示[:100])
        检("场7·轨迹写明择主", any("择主" in t for t in 结.轨迹), str(结.轨迹)[:200])
        检("场7·轨迹含成败依据", any("成" in t and "败" in t and "择主" in t for t in 结.轨迹),
           str(结.轨迹)[:200])
        检("场7·双候选只发一条预热请求", 计7.小请求 == ["甲视"], str(计7.小请求))

        # 三轮稳定
        轮: List[Dict[str, Any]] = []
        for i in range(1, 4):
            清场()
            pi = 建推(f"轮{i}", [甲, 乙], 注入={"甲视": (4, 0), "乙视": (1, 2)})
            t0 = time.time()
            r = pi.推理(问, 源=[视], 帧数=6)
            轮.append({"轮": i, "成": r.成, "秒": round(time.time() - t0, 2),
                       "择主": any("择主" in t for t in r.轨迹)})
        数据["轮次"] = 轮
        检("场7·三轮全成", all(x["成"] for x in 轮), " / ".join(f"{x['秒']}s" for x in 轮))
        检("场7·三轮均择主一致", all(x["择主"] for x in 轮), str(轮))

    # ---------- 场8：择主失败只吞，不阻塞作答 ----------
    坏 = 探针("坏视", 大核, 驻留="30m", 地址="http://127.0.0.1:11439/v1/chat/completions")
    p8 = 建推("坏主", [坏], 注入={"坏视": (3, 0)})
    目8, 说8 = p8._预热目标()
    线8, 盒8 = p8._起预热(目8 or 坏)
    线8.join(120.0)
    数据["坏主"] = 盒8
    检("场8·坏候选仍被择主（数据说话）", 目8 is not None and 目8.名 == "坏视", 说8)
    检("场8·预热失败被吞且留痕", 盒8.get("态") == "败"
       and float(盒8.get("耗") or 0) > 0, str(盒8)[:160])

    清场()
    检("收尾·不留残留显存占用", not (set(显存内()) & {大核, 小核}), str(显存内()))

    通 = sum(1 for _, ok, _ in 结果 if ok)
    总 = len(结果)
    print("-" * 78)
    print(f"[真机] {'全部通过' if 通 == 总 else '存在失败'}：{通}/{总}")
    for 名, ok, 附 in 结果:
        if not ok:
            print(f"  ✗ {名} | {附}")
    数据["汇总"] = {"通过": 通, "总": 总, "rc": 0 if 通 == 总 else 1}
    数据["明细"] = [{"名": n, "过": o, "附": a} for n, o, a in 结果]
    with open(os.path.join(本目录, "真机_预热择主_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
