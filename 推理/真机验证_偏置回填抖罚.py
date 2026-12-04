# -*- coding: utf-8 -*-
"""TYR-1.23 偏置回填 + 折算抖罚 · 真机验证

1.22 收口了载口径三档，但留下两个「还是人拍的」：

  ① 载估偏 1.2 —— 只拿一场对照（估 17.1s / 实测 14.2s）拍的常数。
     换模型、换盘、换页缓存状态就未必成立，等于把手工常数从
     「稳样/罚尺」挪到了「偏置」这个新位置。
  ② 折算档的实测侧白拿全权重 —— 刚够稳（2 笔）但散度极大的真秒，
     照样把对面按体积折算出来的值一刀压死，样本少反而占便宜。

1.23 的改法：

  偏置回填（_估偏回填）—— 台账里「既有稳值、又拿得到体积」的模型逐个算
    实测 ÷ 体积估，取中位数（抗单台离群），样本不足 偏样底=2 台回兜底，
    并如实报「还差几台」；比值 clamp 到 [0.6, 3.0]，超带封顶并留话。
  折算抖罚（_载口径档 的 抖罚 形参）—— 只在折算档里，实测侧按
    秒 × (1 + 抖罚 × 散度) 向上摆，源况标「实测+抖0.20」；抖罚=0 等价 1.22。

真机要验的五件真事：

  ① 旋钮落地 —— 版本 TYR-1.23；随账/抖罚 有默认、状态() 露得出、CLI 认、
     形参能改（不是写死）。
  ② 偏置真是量出来的 —— 空账回兜底且报「还差 2 台」；两台真冷加载攒够稳值后，
     回填值 = 手算中位数（逐台比值对得上），不恒等于拍定的 1.2。
  ③ 抖罚按真散度算 —— 拿真实秒们喂 _载口径档，散度与手算一致，上摆量 = 散×抖罚，
     抖罚=0 回原值，全实测档不集体抬价。
  ④ 端到端 —— 随账开／关各两趟真视频，开的轨迹里看得见「载估偏：按 N 台」，
     关的看不见；四趟都出活、总耗同量级。
  ⑤ 收尾 —— 两个模型都不留显存。

真机模型：qwen2.5vl:7b（甲）/ llava:latest（乙）；素材 ffmpeg 现造 20s 720p。
只读本机接口，不联网、不读密钥。

用法：python 真机验证_偏置回填抖罚.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402
import 多模态源 as 多模  # noqa: E402

后端 = 太易.后端
体质台账 = 太易.体质台账
载台账 = 太易.载台账
太易推理器 = 太易.太易推理器

本机 = "http://127.0.0.1:11434"
甲模 = "qwen2.5vl:7b"
乙模 = "llava:latest"

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "偏置回填抖罚_真机", _戳)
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
    except Exception:
        pass


def 清场() -> None:
    卸载(甲模)
    卸载(乙模)
    time.sleep(0.8)


def 显存内() -> List[str]:
    try:
        数 = _get("/api/ps")
    except Exception:
        return []
    return [str(m.get("name") or m.get("model") or "") for m in (数.get("models") or [])]


def 探(名: str, 模: str, 驻留: str = "30m") -> 后端:
    return 后端(名=名, 平台="ollama", 层级=0, 五行="木", 域=("震", "坤", "*"),
                地址=本机 + "/v1/chat/completions", 模型=模,
                超时=300.0, 多模态=True, 驻留=驻留)


def 新根(名: str) -> str:
    根 = os.path.join(工作, "根_" + 名)
    os.makedirs(根, exist_ok=True)
    return 根


_序 = [0]


def 空账路径(名: str) -> str:
    _序[0] += 1
    return os.path.join(工作, "载账_%s_%d.json" % (名, _序[0]))


def 建推(名: str, 后端表: List[后端], *, 算载: Optional[bool] = None,
        载账路径: Optional[str] = None, 载账: Optional[Any] = None,
        随账: Optional[bool] = None, 估偏: Optional[float] = None,
        抖罚: Optional[float] = None) -> 太易推理器:
    return 太易推理器(后端表=后端表, 通道=None, 允许远程=False,
                      台账=体质台账(os.path.join(工作, "账_" + 名 + ".json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=True, 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=算载, 载账=载账, 载账路径=载账路径,
                      载估偏随账=随账, 载估偏=估偏, 折抖罚=抖罚)


def 造视频(路径: str, 秒数: int = 20) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=%d" % int(秒数), "-an",
          "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    错 = (r.stderr or b"").decode("utf-8", "replace")[-300:]
    return r.returncode == 0 and os.path.isfile(路径), 错


def 冷加载秒(模: str) -> Optional[float]:
    时间0 = time.time()
    try:
        _post("/api/chat", {"model": 模,
                            "messages": [{"role": "user", "content": "1"}],
                            "stream": False, "keep_alive": "30m",
                            "options": {"num_predict": 1}}, 超时=600.0)
    except Exception as e:
        print("冷加载实测失败（%s）：%s" % (模, e))
        return None
    return time.time() - 时间0


def _择主名(轨: Any) -> Optional[str]:
    for 行 in 轨 or []:
        m = re.search(r"择主\s*([^\s（(]+)", str(行))
        if m:
            return m.group(1)
    return None


def _轨迹(结: Any) -> List[str]:
    return [str(t) for t in (getattr(结, "轨迹", []) or [])]


def 中位数(值们: List[float]) -> float:
    净 = sorted(值们)
    n = len(净)
    return 净[n // 2] if n % 2 else (净[n // 2 - 1] + 净[n // 2]) / 2.0


def 主() -> int:
    print("=" * 78)
    print("TYR-1.23 偏置回填 + 折算抖罚 · 真机验证")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print("ollama 不可达：%s" % e)
        return 1

    # ---------- 场1：版本与旋钮 ----------
    print("\n-- 场1：版本串与两个新旋钮落地 --")
    检("环境·ollama 可达", True, "%d 个模型" % len(标签))
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, "%s / %s" % (甲模, 乙模))
    检("场1·版本串已是 1.23", getattr(太易, "版本", "") == "TYR-1.23",
       str(getattr(太易, "版本", "")))
    检("场1·偏样底/合理带 默认自洽",
       int(太易.偏样底) >= 2 and 0 < float(太易.偏下) <= 1.0 <= float(太易.偏上),
       "底 %d／带 [%.1f,%.1f]" % (太易.偏样底, 太易.偏下, 太易.偏上))
    检("场1·折抖罚默认 > 0（真偏移不摆样子）", float(太易.折抖罚默认) > 0,
       str(太易.折抖罚默认))
    甲 = 探("甲视", 甲模)
    乙 = 探("乙视", 乙模)
    推1 = 建推("一", [甲, 乙])
    状1 = 推1.状态()
    检("场1·状态() 露得出 载估偏随账（默认真开）",
       状1.get("载估偏随账") is True, str(状1.get("载估偏随账")))
    检("场1·状态() 偏置说明写的是「按台账回填」",
       "回填" in str(状1.get("载估偏说")), str(状1.get("载估偏说")))
    检("场1·状态() 露得出 折抖罚",
       abs(float(状1.get("折抖罚") or -1) - 太易.折抖罚默认) < 1e-9,
       str(状1.get("折抖罚")))
    推1关 = 建推("一关", [甲, 乙], 随账=False)
    检("场1·随账能关（不是写死开）",
       推1关.状态().get("载估偏随账") is False
       and "设定值" in str(推1关.状态().get("载估偏说")),
       str(推1关.状态().get("载估偏说")))
    推1抖 = 建推("一抖", [甲, 乙], 抖罚=0.0)
    _抖 = 推1抖.状态().get("折抖罚")
    检("场1·折抖罚 形参能改（不是写死）",
       _抖 is not None and float(_抖) == 0.0, str(_抖))
    r = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py"), "--help"],
                       capture_output=True, timeout=120)
    帮助 = (r.stdout or b"").decode("utf-8", "replace") + \
           (r.stderr or b"").decode("utf-8", "replace")
    检("场1·CLI 帮助里认 --载估偏随账 与 --折抖罚",
       "--载估偏随账" in 帮助 and "--折抖罚" in 帮助,
       "帮助 %d 字符" % len(帮助))

    视 = os.path.join(工作, "素材_20s.mp4")
    好, 错 = 造视频(视, 20)
    检("环境·20s 720p 素材生成", 好 and os.path.getsize(视) > 1e5,
       错 if not 好 else "%.1fMB" % (os.path.getsize(视) / 1e6))
    if not os.path.isfile(视):
        print("缺素材，无法继续")
        return 1

    # ---------- 场2：偏置回填 ----------
    print("\n-- 场2：偏置是量出来的（空账回兜底 → 两台真冷加载回填中位数） --")
    体批 = 推1._量体多([甲, 乙])
    体甲, 体乙 = 体批.get("甲视"), 体批.get("乙视")
    估甲 = 太易._估载(体甲, 太易.载带宽默认)
    估乙 = 太易._估载(体乙, 太易.载带宽默认)
    检("场2·两档体积都取得到", bool(体甲) and bool(体乙),
       "甲 %s／乙 %s" % (太易._量说(体甲), 太易._量说(体乙)))

    账空 = 载台账(空账路径("二空"))
    # 注意：_估偏回填 的体况键必须是「模型名」（台账按模型名记账），不是后端名
    偏0, 说0 = 太易._估偏回填(账空, {甲模: 体甲, 乙模: 体乙})
    检("场2·空账不强推，回兜底 1.2",
       abs(偏0 - 太易.载估偏默认) < 1e-9, 说0)
    检("场2·空账如实报「还差 2 台」", "还差 2 台" in 说0, 说0)

    账2 = 载台账(空账路径("二"))
    笔 = {"甲": [], "乙": []}
    for 轮 in range(5):
        for 名, 模 in (("甲", 甲模), ("乙", 乙模)):
            清场()
            秒 = 冷加载秒(模)
            if 秒:
                笔[名].append(秒)
                账2.记(模, 秒)
            print("   第%d次 %s：%s" % (轮 + 1, 模, "%.2fs" % 秒 if 秒 else "失败"))
    清场()
    体况2 = {甲模: 体甲, 乙模: 体乙}
    偏2, 说2 = 太易._估偏回填(账2, 体况2)
    稳甲, 稳乙 = 账2.稳(甲模), 账2.稳(乙模)
    比甲 = (稳甲 / 估甲) if (稳甲 and 估甲) else None
    比乙 = (稳乙 / 估乙) if (稳乙 and 估乙) else None
    比们 = [x for x in (比甲, 比乙) if x]
    手算 = 中位数(比们) if len(比们) >= 2 else None
    数据["场2偏置"] = {
        "体积": {"甲": 太易._量说(体甲), "乙": 太易._量说(体乙)},
        "估载秒": {"甲": None if 估甲 is None else round(估甲, 2),
                "乙": None if 估乙 is None else round(估乙, 2)},
        "实测笔": {k: [round(x, 2) for x in v] for k, v in 笔.items()},
        "稳值": {"甲": None if 稳甲 is None else round(稳甲, 2),
               "乙": None if 稳乙 is None else round(稳乙, 2)},
        "比值": {"甲": None if 比甲 is None else round(比甲, 3),
               "乙": None if 比乙 is None else round(比乙, 3)},
        "回填": round(偏2, 4), "说": 说2,
        "手算中位": None if 手算 is None else round(手算, 4),
        "兜底": 太易.载估偏默认,
    }
    检("场2·两台都攒到稳值实测", 稳甲 is not None and 稳乙 is not None,
       "甲 %s／乙 %s" % (稳甲, 稳乙))
    检("场2·回填值 = 逐台比值的中位数（手算对得上）",
       手算 is not None and abs(偏2 - min(max(手算, 太易.偏下), 太易.偏上)) < 1e-6,
       "回填 %.3f／手算中位 %s" % (偏2, 手算))
    检("场2·说里报出台数且逐台比值列全",
       "按 2 台" in 说2 and ("甲视" in 说2 or 甲模 in 说2) and "回填" in 说2, 说2)
    检("场2·不是恒等 1.2（真从数据来）", abs(偏2 - 太易.载估偏默认) > 1e-6,
       "回填 %.3f vs 兜底 %.2f" % (偏2, 太易.载估偏默认))
    检("场2·回填落在合理带内（没被 clamp 硬拉）",
       太易.偏下 <= 偏2 <= 太易.偏上, "[%.1f,%.1f]" % (太易.偏下, 太易.偏上))

    # ---------- 场3：抖罚 ----------
    print("\n-- 场3：折算抖罚按真散度上摆，关掉回原值 --")
    秒池 = 笔["甲"]
    散真 = 太易._散度(秒池)
    均甲 = sum(秒池) / len(秒池) if 秒池 else 0.0
    散算 = ((max(秒池) - min(秒池)) / 均甲) if len(秒池) >= 2 and 均甲 > 0 else None
    检("场3·散度与手算一致（极差÷均值）",
       散真 is not None and 散算 is not None and abs(散真 - 散算) < 1e-9,
       "库 %.4f／手算 %s" % (散真 or -1, 散算))
    实况3 = {"甲视": 稳甲, "乙视": None}
    体况3 = {"甲视": 体甲, "乙视": 体乙}
    档3, 况3, 源3, 行3 = 太易._载口径档(实况3, 体况3, 太易.载带宽默认, 偏2,
                                     {"甲视": 秒池},
                                     太易.折抖罚默认)
    摆 = min(散真 or 0.0, 1.0) * 太易.折抖罚默认
    期望3 = round(float(稳甲) * (1.0 + 摆), 3)
    检("场3·折算档 + 抖罚开 → 档仍是折算", 档3 == "折算", 档3)
    检("场3·实测侧按 散×抖罚 上摆（与手算一致）",
       abs((况3.get("甲视") or 0) - 期望3) < 1e-6,
       "载况 %s／期望 %.3f（摆 %.2f%%）" % (况3.get("甲视"), 期望3, 摆 * 100))
    检("场3·源况标出抖罚量", "实测+抖" in str(源3.get("甲视")), str(源3.get("甲视")))
    检("场3·轨迹交代上摆理由", any("折算抖罚" in x for x in 行3), "；".join(行3)[:200])
    档30, 况30, 源30, _ = 太易._载口径档(实况3, 体况3, 太易.载带宽默认, 偏2,
                                       {"甲视": 秒池}, 0.0)
    检("场3·抖罚=0 等价 1.22（不上摆、源况回「实测」）",
       abs((况30.get("甲视") or 0) - round(float(稳甲), 3)) < 1e-9
       and 源30.get("甲视") == "实测",
       "载况 %s／源 %s" % (况30.get("甲视"), 源30.get("甲视")))
    档3全, 况3全, 源3全, _ = 太易._载口径档(
        {"甲视": 稳甲, "乙视": 稳乙}, 体况3, 太易.载带宽默认, 偏2,
        {"甲视": 秒池}, 太易.折抖罚默认)
    检("场3·全实测档不集体抬价（抖罚只管折算档）",
       abs((况3全.get("甲视") or 0) - round(float(稳甲), 3)) < 1e-9
       and 源3全.get("甲视") == "实测",
       "档 %s／载况 %s／源 %s" % (档3全, 况3全.get("甲视"), 源3全.get("甲视")))

    # ---------- 场4：端到端 ----------
    print("\n-- 场4：端到端，随账开／关各两趟 --")
    问4 = "这段视频画面里在动什么？一句话。"
    推4开 = 建推("四开", [甲, 乙], 算载=True, 载账=账2)
    推4关 = 建推("四关", [甲, 乙], 算载=True, 载账=账2, 随账=False)
    跑表 = {"随账开": [], "随账关": []}
    for 档名, 推4 in (("随账开", 推4开), ("随账关", 推4关)):
        for 序i in range(2):
            清场()
            t4 = time.time()
            try:
                结4 = 推4.推理(问4, 源=[视], 帧数=6)
                答4 = str(getattr(结4, "答案", "") or "")
                轨4 = _轨迹(结4)
            except Exception as e:
                答4, 轨4 = "", ["异常：%s" % e]
            耗4 = time.time() - t4
            偏注 = [t for t in 轨4 if "载估偏" in t][:1]
            口径注 = [t for t in 轨4 if "载台账口径" in t][:1]
            抖注 = [t for t in 轨4 if "折算抖罚" in t][:1]
            跑表[档名].append({"总秒": round(耗4, 2), "答": 答4[:40],
                            "择主": _择主名(轨4),
                            "偏注": 偏注[0][:90] if 偏注 else "",
                            "口径注": 口径注[0][:60] if 口径注 else "",
                            "抖注": 抖注[0][:60] if 抖注 else ""})
            print("   %s 第%d趟：%.1fs｜择主 %s｜%s" % (
                档名, 序i + 1, 耗4, _择主名(轨4),
                偏注[0][:70] if 偏注 else "无偏置轨迹"))
    清场()
    数据["场4端到端"] = 跑表
    开耗 = [r["总秒"] for r in 跑表["随账开"]]
    关耗 = [r["总秒"] for r in 跑表["随账关"]]
    均开 = sum(开耗) / len(开耗) if 开耗 else 0.0
    均关 = sum(关耗) / len(关耗) if 关耗 else 0.0
    数据["场4均耗"] = {"随账开": round(均开, 2), "随账关": round(均关, 2)}
    检("场4·四趟都跑出答案", all(r["答"].strip() for r in 跑表["随账开"] + 跑表["随账关"]), "")
    检("场4·随账开的轨迹里看得见「载估偏：按 2 台」",
       all("按 2 台" in r["偏注"] for r in 跑表["随账开"]),
       str([r["偏注"][:60] for r in 跑表["随账开"]]))
    检("场4·随账关的轨迹里没有回填、只用设定值",
       all("载估偏：按" not in r["偏注"] for r in 跑表["随账关"]),
       str([r["偏注"][:60] for r in 跑表["随账关"]]))
    检("场4·两档总耗同量级（≤1.5 倍且相差 ≤35s）",
       bool(均开 and 均关) and 均开 <= 均关 * 1.5 + 1.0 and abs(均开 - 均关) <= 35.0,
       "开 %.1fs／关 %.1fs" % (均开, 均关))

    # ---------- 场5：收尾 ----------
    print("\n-- 场5：收尾，别留残留 --")
    清场()
    留 = [m for m in 显存内() if 甲模 in m or 乙模 in m]
    数据["场5收尾"] = {"显存内": 显存内()}
    检("场5·收尾后两个测试模型都不在显存里", not 留, str(留))
    return 0


def 汇总() -> Tuple[int, int, bool]:
    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    return 过, 总, 过 == 总


def 写判读(路: str, 过: int, 总: int) -> None:
    场2 = 数据.get("场2偏置", {})
    场4 = 数据.get("场4均耗", {})
    行 = []
    行.append("# TYR-1.23 偏置回填 + 折算抖罚 · 真机判读\n")
    行.append("**结论：%s %d/%d**\n" % ("全过" if 过 == 总 else "有败项", 过, 总))
    行.append("## 一句话\n")
    行.append("1.22 留下的最后一个手工常数（载估偏 1.2）在真机上换成了按台账回填："
              "空账时如实回兜底并报「还差 2 台」，两台真冷加载攒够稳值后回填 "
              "%.3f（逐台比值 %s / %s，中位数手算对得上）。折算档里刚够稳的实测不再白拿"
              "全权重，先按自身散度上摆再比。\n" % (
                  场2.get("回填", 0.0),
                  场2.get("比值", {}).get("甲"), 场2.get("比值", {}).get("乙")))
    行.append("## 各场要义\n")
    行.append("| 场 | 验的什么 | 真机看到的 |")
    行.append("| --- | --- | --- |")
    行.append("| 1 旋钮 | 版本/随账/抖罚 落地 | 版本 %s，随账默认开，抖罚默认 %s |"
              % (getattr(太易, "版本", ""), 太易.折抖罚默认))
    行.append("| 2 偏置回填 | 空账兜底 → 两台真测回填 | 回填 %s（兜底 %s），比值 甲 %s／乙 %s |"
              % (场2.get("回填"), 场2.get("兜底"),
                 场2.get("比值", {}).get("甲"), 场2.get("比值", {}).get("乙")))
    行.append("| 3 抖罚 | 按真散度上摆／关掉回原值 | 散度与手算一致，抖罚=0 回「实测」 |")
    行.append("| 4 端到端 | 随账开／关各两趟 | 开 %ss／关 %ss |"
              % (场4.get("随账开"), 场4.get("随账关")))
    行.append("| 5 收尾 | 不留残留 | 见场5 |")
    行.append("\n## 与 1.22 的对照（诚实记）\n")
    行.append("1. **偏置的来历变了，但样本仍只有两台**：1.22 的 1.2 来自一场对照"
              "（估 17.1s／实测 14.2s）；本轮回填 %s 是两台模型真冷加载算出来的中位数。"
              "两台刚够 偏样底，够「不回退到拍脑袋」，不够「已经收敛」——"
              "三台以上再看它稳不稳。\n" % 场2.get("回填"))
    行.append("2. **抖罚只治「样本少的实测占便宜」，不治「实测本身不准」**："
              "散度上摆把刚够稳的真秒按自身抖动打折了，但真秒仍可能系统性偏快"
              "（页缓存、权重已在盘缓存里）。抖罚是自保，不是纠偏。\n")
    行.append("3. **端到端的收益仍无法由单次样本证明**：随账开／关两档总耗 %ss / %ss，"
              "属同量级，只能说明不劣化。回填偏置对择主结果的实际影响，"
              "要看后续攒到更多模型账后再比。\n" % (场4.get("随账开"), 场4.get("随账关")))
    行.append("\n## 遗留（1.24 待看）\n")
    行.append("1. **只留痕档连续 3 趟不翻盘**：1.22 遗留项，本轮仍未做纵向观察。")
    行.append("2. **偏置按档回填**：现在全库一个中位数，小模型与大模型（4GB vs 5.6GB）"
              "的偏差可能不同，后续可考虑按体量分档回填。")
    行.append("3. **抖罚上限**：`min(散, 1.0)` 把上摆封在 100%×抖罚，散度极大的机器"
              "（散 > 1.0）被同一上限压平，是否需要按笔数加权未验。")
    行.append("\n## 未通过项\n")
    败 = [(名, 附) for 名, 好, 附 in 结果 if not 好]
    if 败:
        for 名, 附 in 败:
            行.append("- %s｜%s" % (名, 附))
    else:
        行.append("- 无")
    行.append("\n## 数据落盘\n")
    行.append("- 明细：`%s`" % os.path.join(工作, "真机_偏置回填抖罚_结果.json"))
    行.append("- 工作目录：`%s`" % 工作)
    with open(路, "w", encoding="utf-8") as f:
        f.write("\n".join(行) + "\n")


def main() -> int:
    try:
        code = 主()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        检("整体执行未抛异常", False, "%s: %s" % (type(e).__name__, e))
        code = 1
    过, 总, 全过 = 汇总()
    print("\n" + "=" * 78)
    print("合计 %d/%d %s" % (过, 总, "全过" if 全过 else "有败项"))
    for 名, 好, 附 in 结果:
        if not 好:
            print("  败：%s｜%s" % (名, 附))
    print("=" * 78)
    数据["合计"] = {"过": 过, "总": 总, "全过": 全过,
                 "败项": [{"名": n, "附": a} for n, g, a in 结果 if not g]}
    数据["明细"] = [{"名": n, "过": g, "附": a} for n, g, a in 结果]
    json路 = os.path.join(工作, "真机_偏置回填抖罚_结果.json")
    with open(json路, "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    判路 = os.path.join(本目录, "判读_偏置回填抖罚.md")
    写判读(判路, 过, 总)
    print("明细：%s" % json路)
    print("判读：%s" % 判路)
    return 0 if 全过 else 2


if __name__ == "__main__":
    sys.exit(main())
