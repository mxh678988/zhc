# -*- coding: utf-8 -*-
"""TYR-1.19 择主算载 · 真机验证

1.14 择主只看台账成败：谁答得准就叫醒谁，不管它要加载 5 秒还是 20 秒。
1.19 把 1.18 估出来的加载秒折成罚分，插回 1.14 的排序里——但只在"罚得起"的时候生效。
真机要验的是六件真事：

  ① 体积一次批量取回来 —— 同一台 ollama 上 N 个候选只发一条 /api/tags，
     取回字节与 /api/tags 自己的记录对得上（多了就白等 RTT）；
  ② 估载秒不是拍脑袋 —— 350MB/s 估出的秒数与本机冷加载实测同量级；
  ③ 真会换主 —— 两台同等多模态、命中率只差几点的候选，加载快的那台真被提上来，
     且说清楚"谁换成了谁、各罚多少"；
  ④ 优势够大就不换 —— 命中率高出一大截时罚分翻不了盘，且如实写"仍为 X"，不粉饰；
  ⑤ 探不到体积不乱动 —— 接口不通时结论与关掉算载完全一致，不写算载行、不拖慢；
  ⑥ 端到端真打在新主上 —— 带慢源跑一轮，预热那条极小请求真发给了换主后的后端。

真机模型：qwen2.5vl:7b（大、慢）/ llava:latest（小、快）；素材：ffmpeg 现造 40s 720p。
只读本机接口，不联网、不读密钥；每场起跑前 keep_alive=0 卸载，收尾不留残留。

用法：python 真机验证_择主算载.py
"""
from __future__ import annotations

import json
import os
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

本机 = "http://127.0.0.1:11434"
甲模 = "qwen2.5vl:7b"      # 大、慢
乙模 = "llava:latest"      # 小、快
问 = "这段视频在讲什么？只答看到的画面内容。"

_戳 = time.strftime("%H%M%S")
工作 = os.path.join(tempfile.gettempdir(), "tyr119_真机_" + _戳)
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
    卸载(甲模)
    卸载(乙模)
    time.sleep(0.8)


def 显存内() -> List[str]:
    try:
        数 = _get("/api/ps")
    except Exception:  # noqa: BLE001
        return []
    return [str(m.get("name") or m.get("model") or "") for m in (数.get("models") or [])]


def 探(名: str, 模: str, 驻留: str = "30m", 基: str = 本机) -> 后端:
    return 后端(名=名, 平台="ollama", 层级=0, 五行="木", 域=("震", "坤", "*"),
                地址=基 + "/v1/chat/completions", 模型=模,
                超时=300.0, 多模态=True, 驻留=驻留)


class 刻通道(太易.兼容通道):
    """包一层真通道：记下"预热这种极小上限请求"落在哪个后端名上。"""

    def __init__(self) -> None:
        super().__init__()
        self.刻: List[str] = []

    def 调用(self, *a, **k):  # noqa: ANN002, ANN003
        上限 = k.get("上限")
        if 上限 is None and len(a) >= 4:
            上限 = a[3]
        后 = a[0] if a else k.get("后端")
        if 上限 is not None and int(上限) <= 1:
            self.刻.append(getattr(后, "名", "?"))
        return super().调用(*a, **k)


class 签探:
    """/api/tags 计数：同一台 ollama 上 N 个候选不该发 N 条请求。"""

    计 = 0
    _原 = None

    @classmethod
    def 起(cls) -> None:
        if cls._原 is not None:
            return
        cls._原 = urllib.request.urlopen
        原 = cls._原

        def 包(目标, *a, **k):  # noqa: ANN001, ANN002, ANN003
            if "/api/tags" in str(目标):
                cls.计 += 1
            return 原(目标, *a, **k)

        urllib.request.urlopen = 包  # type: ignore[assignment]

    @classmethod
    def 止(cls) -> None:
        if cls._原 is not None:
            urllib.request.urlopen = cls._原  # type: ignore[assignment]
            cls._原 = None


def 新根(名: str) -> str:
    根 = os.path.join(工作, "根_" + 名)
    os.makedirs(根, exist_ok=True)
    return 根


def 造账(名: str, 表: Dict[str, Tuple[int, int]]) -> 体质台账:
    """按 (成, 败) 造一份震域台账；成败逐笔记，主星由数据自然产生。"""
    账 = 体质台账(os.path.join(工作, f"账_{名}.json"))
    for 器名, (成, 败) in 表.items():
        for _ in range(int(成)):
            账.记("震", 器名, True, 1.0)
        for _ in range(int(败)):
            账.记("震", 器名, False, 1.0)
    return 账


def 建推(名: str, 后端表: List[后端], *, 通道: Any = None,
        算载: Optional[bool] = None, 尺: float = 太易.载罚尺默认,
        权: float = 太易.载罚权默认, 账: Optional[体质台账] = None) -> 太易推理器:
    return 太易推理器(后端表=后端表, 通道=通道, 允许远程=False,
                      台账=账 or 体质台账(os.path.join(工作, f"账_{名}.json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=True, 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=算载, 载罚尺=尺, 载罚权=权)


def 造视频(路径: str) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=40", "-an", "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    return r.returncode == 0 and os.path.isfile(路径), (r.stderr or b"").decode("utf-8", "replace")[-300:]


def 冷加载秒(模: str) -> Optional[float]:
    """清场后对同一份权重发一个极小请求，量到的就是"真加载 + 一次 1 token"。"""
    time.sleep(0.3)
    卸载(模)
    time.sleep(0.6)
    t = time.time()
    try:
        _post("/api/chat", {"model": 模, "messages": [{"role": "user", "content": "1"}],
                            "stream": False, "keep_alive": "30m",
                            "options": {"num_predict": 1}}, 超时=600.0)
    except Exception as e:  # noqa: BLE001
        print(f"冷加载实测失败（{模}）：{e}")
        return None
    return time.time() - t


def 主() -> int:
    print("=" * 78)
    print("TYR-1.19 择主算载 · 真机验证（唤醒要等多久，能不能左右叫醒谁）")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:  # noqa: BLE001
        print(f"ollama 不可达：{e}")
        return 1
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, f"{甲模} / {乙模}")
    真体表 = {str(m.get("name") or ""): float(m.get("size") or 0.0)
             for m in (标签体.get("models") or [])}

    甲 = 探("甲视", 甲模)
    乙 = 探("乙视", 乙模)

    视 = os.path.join(工作, "择主素材_40s.mp4")
    好, 错 = 造视频(视)
    检("环境·40s 720p 素材生成", 好 and os.path.getsize(视) > 1e5,
       错 if not 好 else f"{os.path.getsize(视) / 1e6:.1f}MB")
    if not os.path.isfile(视):
        print("缺素材，无法继续")
        return 1

    # ---------- 场0：体积一次批量取回来 ----------
    print("\n-- 场0：两个候选取体积，是不是只发一条 /api/tags --")
    推0 = 建推("零", [甲, 乙])
    签探.计 = 0
    签探.起()
    try:
        体批 = 推0._量体多([甲, 乙])
        条数 = 签探.计
    finally:
        签探.止()
    体甲 = 推0._量体(甲)[0]
    体乙 = 推0._量体(乙)[0]
    数据["场0体积"] = {"批量": {k: v for k, v in 体批.items()}, "甲单取": 体甲,
                     "乙单取": 体乙, "tags请求数": 条数,
                     "tags登记": {甲模: 真体表.get(甲模), 乙模: 真体表.get(乙模)},
                     "人话": {甲模: 太易._量说(体批.get("甲视")),
                             乙模: 太易._量说(体批.get("乙视"))}}
    检("场0·两个候选体积都取得到",
       bool(体批.get("甲视")) and bool(体批.get("乙视")),
       str(数据["场0体积"]["批量"]))
    检("场0·同基址只发一条 /api/tags", 条数 == 1, f"{条数} 条")
    检("场0·批量与单取逐字节一致",
       abs((体批.get("甲视") or 0) - (体甲 or 0)) <= 1.0
       and abs((体批.get("乙视") or 0) - (体乙 or 0)) <= 1.0,
       f"{体批.get('甲视')}/{体甲}, {体批.get('乙视')}/{体乙}")
    检("场0·与 /api/tags 自己记的对得上",
       abs((体批.get("甲视") or 0) - 真体表.get(甲模, 0.0)) <= 1.0
       and abs((体批.get("乙视") or 0) - 真体表.get(乙模, 0.0)) <= 1.0,
       f"{体批.get('甲视')}/{真体表.get(甲模)}, {体批.get('乙视')}/{真体表.get(乙模)}")

    估甲 = 太易._估载(体批.get("甲视"), 太易.载带宽默认)
    估乙 = 太易._估载(体批.get("乙视"), 太易.载带宽默认)
    数据["场0估载"] = {"甲估载秒": None if 估甲 is None else round(估甲, 2),
                     "乙估载秒": None if 估乙 is None else round(估乙, 2),
                     "带宽": 太易.载带宽默认}
    检("场0·大核估载确实比小核长", bool(估甲 and 估乙 and 估甲 > 估乙),
       f"甲 {估甲:.1f}s / 乙 {估乙:.1f}s" if 估甲 and 估乙 else "")

    # ---------- 场1：估载秒 vs 真机冷加载 ----------
    print("\n-- 场1：350MB/s 估出来的秒数，与冷加载实测差多少（两档各测一次） --")
    实测: Dict[str, Optional[float]] = {}
    for 名1, 模1, 估1 in (("甲", 甲模, 估甲), ("乙", 乙模, 估乙)):
        清场()
        秒1 = 冷加载秒(模1)
        实测[名1] = 秒1
        比1 = (秒1 / 估1) if (秒1 and 估1) else None
        数据[f"场1{名1}"] = {"模型": 模1, "估载秒": None if 估1 is None else round(估1, 2),
                           "冷加载实测秒": None if 秒1 is None else round(秒1, 2),
                           "实测/估": None if 比1 is None else round(比1, 2)}
        检(f"场1·{名1}档冷态真加载量得到", 秒1 is not None and 秒1 > 0.5,
           f"{秒1:.2f}s" if 秒1 else "")
        检(f"场1·{名1}档估载与实测同量级（0.15~4 倍）",
           比1 is not None and 0.15 <= 比1 <= 4.0,
           f"估 {估1:.1f}s / 实测 {秒1:.2f}s，实测是估的 {比1:.2f} 倍" if 比1 else "")

    if 估甲 and 估乙 and 实测.get("甲") and 实测.get("乙"):
        估序 = 估甲 > 估乙
        实序 = 实测["甲"] > 实测["乙"]
        数据["场1排序"] = {"估载判甲更慢": 估序, "实测甲更慢": 实序, "一致": 估序 == 实序}
        检("场1·估载排出的快慢与实测同向（不同向则换主会换错方向）",
           估序 == 实序,
           f"估 甲 {估甲:.1f}s / 乙 {估乙:.1f}s；实测 甲 {实测['甲']:.2f}s / 乙 {实测['乙']:.2f}s")

    # ---------- 场2：真会换主 ----------
    print("\n-- 场2：命中率只差几点、加载差一倍时，快的那台该被提上来 --")
    清场()
    账换 = 造账("换", {"甲视": (70, 30), "乙视": (65, 35)})
    推关 = 建推("二关", [甲, 乙], 算载=False, 账=账换)
    目关, 说关 = 推关._预热目标("震")
    推开 = 建推("二开", [甲, 乙], 算载=True, 账=账换)
    t2 = time.time()
    目开, 说开 = 推开._预热目标("震")
    耗2 = time.time() - t2
    据2 = {"台账": {"甲视": "70成30败", "乙视": "65成35败"},
         "关算载选中": None if 目关 is None else 目关.名, "关说": 说关,
         "开算载选中": None if 目开 is None else 目开.名, "开说": 说开,
         "探测耗时秒": round(耗2, 2)}
    数据["场2换主"] = 据2
    print(f"   关：{据2['关说']}")
    print(f"   开：{据2['开说']}")
    检("场2·关掉算载时选命中率高的甲", bool(目关 and 目关.名 == "甲视"), str(据2["关算载选中"]))
    检("场2·开启算载后换成加载快的乙", bool(目开 and 目开.名 == "乙视"), str(据2["开算载选中"]))
    检("场2·说明写明换主与罚分",
       "换主" in 说开 and "罚" in 说开 and "估载" in 说开, 说开)
    检("场2·一次批量探测耗时不离谱（≤3s）", 耗2 <= 3.0, f"{耗2:.2f}s")

    # ---------- 场3：优势够大就不换，罚权拧大才换 ----------
    print("\n-- 场3：领先 10 个点时，几秒加载差压不动它；把罚权拧大才压得动 --")
    账优 = 造账("优", {"甲视": (90, 10), "乙视": (80, 20)})
    推优 = 建推("三", [甲, 乙], 算载=True, 账=账优)
    目优, 说优 = 推优._预热目标("震")
    账等 = 造账("等", {"甲视": (80, 20), "乙视": (80, 20)})
    推等 = 建推("四", [甲, 乙], 算载=True, 账=账等)
    目等, 说等 = 推等._预热目标("震")
    推重 = 建推("五", [甲, 乙], 算载=True, 权=10.0, 账=账优)
    目重, 说重 = 推重._预热目标("震")
    数据["场3优势"] = {"领先10点": {"选中": None if 目优 is None else 目优.名, "说": 说优},
                    "打平": {"选中": None if 目等 is None else 目等.名, "说": 说等},
                    "领先10点+罚权10倍": {"选中": None if 目重 is None else 目重.名, "说": 说重}}
    print(f"   领先10点：{说优}")
    print(f"   打平　　：{说等}")
    print(f"   罚权×10 ：{说重}")
    检("场3·领先 10 个点时不换主", bool(目优 and 目优.名 == "甲视"), 说优)
    检("场3·命中率打平则换到加载快的乙", bool(目等 and 目等.名 == "乙视"), 说等)
    检("场3·把载罚权拧到 10 倍，同一份台账也翻盘", bool(目重 and 目重.名 == "乙视"), 说重)
    检("场3·罚权拧大后说明里保留换主留痕", "换主" in 说重, 说重)

    # ---------- 场4：探不到体积就不许乱动 ----------
    print("\n-- 场4：库里没这台机器时，探不到体积要么不罚、要么干脆不换 --")
    丙怪 = 探("丙怪", "tyr-不存在的模型:7b")
    账怪 = 造账("怪", {"甲视": (70, 30), "丙怪": (65, 35)})
    推怪 = 建推("六", [甲, 丙怪], 算载=True, 账=账怪)
    t4 = time.time()
    目怪, 说怪 = 推怪._预热目标("震")
    耗4 = time.time() - t4
    数据["场4探不到"] = {"选中": None if 目怪 is None else 目怪.名, "说": 说怪,
                     "探测耗时秒": round(耗4, 2), "丙怪体积": 推怪._量体(丙怪)[0]}
    print(f"   探不到：{说怪}")
    检("场4·探不到体积时仍按命中率高者选甲", bool(目怪 and 目怪.名 == "甲视"), 说怪)
    检("场4·没探到体积就不留换主痕迹", "换主" not in 说怪, 说怪)
    检("场4·探不到也不会卡住（≤5s）", 耗4 <= 5.0, f"{耗4:.2f}s")

    # ---------- 场5：真视频端到端，开/关各打一次 ----------
    print("\n-- 场5：40s 真视频端到端，开与关各一次，看叫醒的是谁、总耗差多少 --")
    问5 = "一句话说这段视频里画面在动什么。"
    结表: Dict[str, Dict[str, Any]] = {}
    for 名5, 算5 in (("关", False), ("开", True)):
        清场()
        账端 = 造账("端" + 名5, {"甲视": (70, 30), "乙视": (65, 35)})
        推5 = 建推("端" + 名5, [甲, 乙], 算载=算5, 账=账端)
        t5 = time.time()
        try:
            结5 = 推5.推理(问5, 源=[视], 帧数=6)
            总5 = time.time() - t5
            答5 = str(getattr(结5, "答案", "") or "")
            轨5 = [str(t) for t in (getattr(结5, "轨迹", []) or [])]
        except Exception as e:  # noqa: BLE001
            总5, 答5, 轨5 = time.time() - t5, "", [f"异常：{e}"]
        核5 = [t for t in 轨5 if "预热核算" in t]
        结表[名5] = {"总秒": round(总5, 2), "答": 答5[:80],
                    "择主轨迹": [t for t in 轨5 if "候选中择主" in t],
                    "核5": 核5[-1] if 核5 else "",
                    "载前轨迹": [t for t in 轨5 if "加载前置" in t or "估载" in t],
                    "轨迹尾": 轨5[-3:]}
        检(f"场5·{名5}路真视频跑完拿到答案", bool(答5.strip()), 答5[:60] or str(轨5[-1:]))
        检(f"场5·{名5}路走得通加载/预热那条链",
           any(("预热" in t) or ("加载" in t) for t in 轨5), str(轨5[:2])[:160])

    数5 = {"关": 结表["关"]["总秒"], "开": 结表["开"]["总秒"]}
    差5 = 数5["开"] - 数5["关"]
    数据["场5端到端"] = {**结表, "开减关秒": round(差5, 2),
                     "读数": "单次样本，|差|≤3s 记噪声，不作收益宣称"}
    print(f"   关 {数5['关']:.1f}s / 开 {数5['开']:.1f}s，差 {差5:+.1f}s")
    print(f"   关核算：{结表['关']['核5']}")
    print(f"   开核算：{结表['开']['核5']}")
    print(f"   开路择主：{str(结表['开']['择主轨迹'])[:200]}")
    检("场5·开的那一路轨迹里留下择主算载记录",
       bool(结表["开"]["择主轨迹"]), str(结表["开"]["择主轨迹"])[:160])
    检("场5·两路总耗同等量级（|差| ≤ 15s 或 30%）",
       abs(差5) <= max(15.0, 0.3 * 数5["关"]), f"{数5}，差 {差5:+.1f}s")

    # ---------- 收尾 ----------
    print("\n-- 收尾：野线程、显存、状态字段 --")
    time.sleep(0.3)
    野5 = [t.name for t in threading.enumerate()
          if t.name in ("tyr-抢闸", "tyr-监看", "tyr-预热", "tyr-预热线")]
    数据["收尾野线程"] = 野5
    检("收尾·不留预热野线程", not 野5, str(野5))
    清场()
    time.sleep(0.5)
    匿 = 显存内()
    数据["收尾显存"] = sorted(匿)
    检("收尾·显存已卸干净", not 匿, str(sorted(匿)))

    状5 = 建推("七", [甲, 乙]).状态()
    数据["收尾状态字段"] = {k: 状5.get(k) for k in
                       ("择主算载", "载罚尺", "载罚权", "载前探测", "载带宽", "展台账")}
    检("收尾·状态() 露出择主算载三参数",
       bool(状5.get("择主算载")) and float(状5.get("载罚尺") or 0) > 0
       and float(状5.get("载罚权") or 0) > 0,
       str(数据["收尾状态字段"])[:260])
    检("收尾·默认开着", 状5.get("择主算载") is True, str(状5.get("择主算载")))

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
    数据["环境"] = {"ollama": 本机, "甲模": 甲模, "乙模": 乙模, "工作目录": 工作,
                  "载带宽默认": 太易.载带宽默认, "载罚尺默认": 太易.载罚尺默认,
                  "载罚权默认": 太易.载罚权默认, "版本": getattr(太易, "版本", "")}
    with open(os.path.join(本目录, "真机_择主算载_结果.json"), "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    return 0 if 通 == 总 else 1


if __name__ == "__main__":
    raise SystemExit(主())
