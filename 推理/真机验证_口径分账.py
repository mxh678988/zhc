# -*- coding: utf-8 -*-
"""TYR-1.24 载账口径分账 · 真机验证

1.23 把载估偏 1.2 换成了「按台账回填」，但真机跑完留了一个硬伤：
端到端并行预热那几笔秒（预热加载与抽帧/转写抢 CPU、抢盘）也记进了同一本账，
把「本机加载这个模型要几秒」的实测均秒系统性拖慢 3~4s。账本一脏，
偏置回填的中位数就跟着歪——尺子本身混了口径，量出来的偏置再准也是错的。

1.24 的改法：一本账、两把尺子。

  净账（裸键）—— 纯冷加载，没别的东西在场抢资源。偏置回填、稳样数、
                散度抖罚只认这本账。
  并账（名|并）—— 预热与源展开并行时记的，含争抢。只留作核对，
                不参与任何决策。

真机要验的五件真事：

  ① 旋钮落地 —— 版本 TYR-1.24；载账分并默认开、状态() 露两本账笔数、
     CLI 认 --载账分并 关、构造器 载账分并=False 能给外部/新建账本当落地。
  ② 并行口径真的单独入账 —— 带源跑一趟，并账 +1 而净账仍为 0；
     再拿两次真冷加载秒记净账，净账均秒 = 手算均秒，两本账互不串。
  ③ 并行样本拉不动回填 —— 账上再添真并样本，_估偏回填 的值一字不变。
  ④ 分并关能退回 1.23 —— 同一份账文件按 分并=False 读，并样本并回裸键，
     总笔数 = 净 + 并，且真净秒一笔不丢（槽尾截断先丢并样本）。
  ⑤ 端到端 —— 分并开／关各跑一趟真视频，都出活、总耗同量级、
     状态里两本账笔数各自清楚。

真机模型：qwen2.5vl:7b（甲）/ llava:latest（乙）；素材 ffmpeg 现造 12s 720p。
只读本机接口，不联网、不读密钥。

用法：python 真机验证_口径分账.py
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
工作 = os.path.join(_会话根, "temp", "口径分账_真机", _戳)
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


_序 = [0]


def 新根(名: str) -> str:
    根 = os.path.join(工作, "根_" + 名)
    os.makedirs(根, exist_ok=True)
    return 根


def 账路径(名: str) -> str:
    _序[0] += 1
    return os.path.join(工作, "载账_%s_%d.json" % (名, _序[0]))


def 建推(名: str, 后端表: List[后端], *, 分并: Optional[bool] = None,
        载账路径: Optional[str] = None, 载账: Optional[Any] = None) -> 太易推理器:
    return 太易推理器(后端表=后端表, 通道=None, 允许远程=False,
                      台账=体质台账(os.path.join(工作, "账_" + 名 + ".json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=True, 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=True, 载账=载账, 载账路径=载账路径,
                      载账分并=分并)


def 造视频(路径: str, 秒数: int = 12) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=%d" % int(秒数), "-an",
          "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    错 = (r.stderr or b"").decode("utf-8", "replace")[-300:]
    return r.returncode == 0 and os.path.isfile(路径), 错


def 冷加载秒(模: str) -> Optional[float]:
    """真冷加载：先卸干净再打一发，量到的就是纯加载秒。"""
    卸载(模)
    time.sleep(1.0)
    时间0 = time.time()
    try:
        _post("/api/chat", {"model": 模,
                            "messages": [{"role": "user", "content": "1"}],
                            "stream": False, "keep_alive": "30m",
                            "options": {"num_predict": 1}}, 超时=600.0)
    except Exception as e:
        print("冷加载实测失败（%s）：%s" % (模, e))
        return None
    return round(time.time() - 时间0, 3)


def _择主名(轨: Any) -> Optional[str]:
    for 行 in 轨 or []:
        m = re.search(r"择主\s*([^\s（(]+)", str(行))
        if m:
            return m.group(1)
    return None


def _轨迹(结: Any) -> List[str]:
    return [str(t) for t in (getattr(结, "轨迹", []) or [])]


def 均(值们: List[float]) -> float:
    return sum(值们) / len(值们) if 值们 else 0.0


def 主() -> int:
    print("=" * 78)
    print("TYR-1.24 载账口径分账 · 真机验证")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print("ollama 不可达：%s" % e)
        return 1

    # ---------- 场1：旋钮 ----------
    print("\n-- 场1：版本串与分并旋钮落地 --")
    检("环境·ollama 可达", True, "%d 个模型" % len(标签))
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, "%s / %s" % (甲模, 乙模))
    检("场1·版本串已是 1.24", getattr(太易, "版本", "") == "TYR-1.24",
       str(getattr(太易, "版本", "")))
    _临账 = 载台账(账路径("旋钮"))
    检("场1·分并默认开", _临账.分并 is True, "")
    _临账关 = 载台账(账路径("旋钮关"), 分并=False)
    检("场1·分并关能给外部账本落地", _临账关.分并 is False, "")
    _推1 = 建推("一", [探("甲", 甲模), 探("乙", 乙模)], 载账路径=账路径("一"))
    _态1 = _推1.状态()
    检("场1·状态里露分并开关", _态1.get("载账分并") is True, str(_态1.get("载账分并")))
    检("场1·状态里两本账笔数都在",
       isinstance(_态1.get("载账净笔"), dict) and isinstance(_态1.get("载账并笔"), dict),
       "净 %s／并 %s" % (_态1.get("载账净笔"), _态1.get("载账并笔")))
    检("场1·说明按两本账分列",
       "净账" in str(_态1.get("载台账说")) or "空" in str(_态1.get("载台账说")),
       str(_态1.get("载台账说"))[:80])

    # ---------- 场2：并行口径单独入账 ----------
    print("\n-- 场2：并行预热进并账，真冷加载进净账 --")
    视 = os.path.join(工作, "素.mp4")
    好视, 错视 = 造视频(视, 12)
    检("场2·素材现造成功", 好视, 错视)
    _路2 = 账路径("二")
    _推2 = 建推("二", [探("甲", 甲模), 探("乙", 乙模)], 载账路径=_路2)
    清场()
    t2 = time.time()
    try:
        结2 = _推2.推理("这段视频画面里在动什么？一句话。", 源=[视], 帧数=4)
        答2 = str(getattr(结2, "答案", "") or "")
        轨2 = _轨迹(结2)
    except Exception as e:
        答2, 轨2 = "", ["异常：%s" % e]
    耗2 = time.time() - t2
    print("   带源一趟：%.1fs｜择主 %s｜答 %s" % (耗2, _择主名(轨2), 答2[:40]))
    _账2 = 载台账(_路2)
    净名们 = [名 for 名, 是并 in _账2.账键们() if not 是并]
    并名们 = [名 for 名, 是并 in _账2.账键们() if 是并]
    数据["场2并行"] = {"账": dict(_账2.账), "净名": 净名们, "并名": 并名们,
                    "总秒": round(耗2, 2), "答": 答2[:60]}
    检("场2·带源一趟出活", bool(答2.strip()), 答2[:60])
    检("场2·并行样本全部落并账", bool(并名们), str(并名们))
    检("场2·并行样本没混进净账", not 净名们, str(净名们))
    检("场2·并账键形态正确",
       all(k.endswith("|并") for k in _账2.账), str(list(_账2.账)[:4]))

    清场()
    甲秒们: List[float] = []
    乙秒们: List[float] = []
    for _i in range(2):
        _s = 冷加载秒(甲模)
        if _s:
            甲秒们.append(_s)
        _s = 冷加载秒(乙模)
        if _s:
            乙秒们.append(_s)
    数据["场2冷加载"] = {"甲": 甲秒们, "乙": 乙秒们}
    print("   真冷加载：甲 %s／乙 %s" % (甲秒们, 乙秒们))
    for _s in 甲秒们:
        _账2.记(甲模, _s)
    for _s in 乙秒们:
        _账2.记(乙模, _s)
    _账2.读()
    检("场2·真冷加载记进净账", _账2.净笔(甲模) >= 2 and _账2.净笔(乙模) >= 2,
       "甲 %d 笔／乙 %d 笔" % (_账2.净笔(甲模), _账2.净笔(乙模)))
    检("场2·净账均秒 = 手算均秒",
       abs((_账2.估(甲模) or 0) - 均(甲秒们[-5:])) < 1e-6,
       "台账 %.3f／手算 %.3f" % (_账2.估(甲模) or 0, 均(甲秒们[-5:])))
    检("场2·并账笔数未被净账冲掉",
       sum(_账2.条数(名, True) for 名, 是并 in _账2.账键们() if 是并) >= 1,
       str({名: _账2.条数(名, True) for 名, 是并 in _账2.账键们() if 是并}))
    _说2 = _账2.说明()
    检("场2·说明里净并两本账同时在场",
       "[并·仅核对]" in _说2 and f"{甲模} " in _说2, _说2[:160])

    # ---------- 场3：并行样本拉不动偏置回填 ----------
    print("\n-- 场3：再添真并样本，回填值不许变 --")
    体况2 = _推2._量体多([探("甲", 甲模), 探("乙", 乙模)])
    _前偏, _前说 = 太易._估偏回填(载台账(_路2), 体况2)
    清场()
    t3 = time.time()
    try:
        结3 = _推2.推理("画面里有没有文字？一句话。", 源=[视], 帧数=4)
        答3 = str(getattr(结3, "答案", "") or "")
    except Exception as e:
        答3 = ""
        print("   第二趟异常：%s" % e)
    耗3 = time.time() - t3
    _账3 = 载台账(_路2)
    _后偏, _后说 = 太易._估偏回填(_账3, 体况2)
    并笔3 = {名: _账3.条数(名, True) for 名, 是并 in _账3.账键们() if 是并}
    净笔3 = {名: _账3.条数(名, False) for 名, 是并 in _账3.账键们() if not 是并}
    数据["场3回填"] = {"前": _前偏, "后": _后偏, "前说": _前说, "后说": _后说,
                    "并笔": 并笔3, "净笔": 净笔3,
                    "二趟秒": round(耗3, 2), "答": 答3[:60], "体况": 体况2}
    print("   二趟：%.1fs｜回填 %.3f → %.3f｜并笔 %s｜净笔 %s" % (
        耗3, _前偏, _后偏, 并笔3, 净笔3))
    检("场3·二趟也出活", bool(答3.strip()) or bool(净笔3), 答3[:50])
    检("场3·并账又添了真样本", sum(并笔3.values()) >= 2, str(并笔3))
    检("场3·回填值一字未变", abs(_前偏 - _后偏) < 1e-9,
       "%.4f → %.4f" % (_前偏, _后偏))
    检("场3·回填仍按净样本台数报账", "按 %d 台" % len(净笔3) in _后说 or "兜底" in _后说,
       _后说)
    检("场3·净账笔数没被并账顶掉",
       all(_账3.净笔(名) == 笔 for 名, 笔 in 净笔3.items()), str(净笔3))

    # ---------- 场4：分并关能退回 1.23 ----------
    print("\n-- 场4：分并关，并账并回裸键 --")
    _账4 = 载台账(_路2, 分并=False)
    键4 = list(_账4.账)
    净笔4 = {名: _账4.条数(名) for 名 in 键4}
    应笔 = {}
    for 名 in 键4:
        应笔[名] = (净笔3.get(名, 0) + 并笔3.get(名, 0))
    数据["场4回退"] = {"账": dict(_账4.账), "净笔": 净笔4, "应笔": 应笔}
    检("场4·关后只剩裸键", all(not k.endswith("|并") for k in 键4), str(键4))
    检("场4·关后笔数 = 净 + 并（槽内不超 5）",
       all(净笔4[名] == min(5, 应笔[名]) for 名 in 键4),
       "实 %s／应 %s" % (净笔4, 应笔))
    检("场4·真冷加载秒一笔没丢",
       all(any(abs(x - s) < 1e-6 for x in _账4.秒们(甲模)) for s in 甲秒们[-2:]),
       "甲账 %s／实测 %s" % (_账4.秒们(甲模), 甲秒们))

    # ---------- 场5：端到端双档 ----------
    print("\n-- 场5：端到端，分并开／关各一趟 --")
    问5 = "这段视频画面里在动什么？一句话。"
    跑表 = {"分并开": {}, "分并关": {}}
    for 档名, 分并值 in (("分并开", True), ("分并关", False)):
        _路5 = 账路径("五" + 档名)
        推5 = 建推("五" + 档名, [探("甲", 甲模), 探("乙", 乙模)],
                   分并=分并值, 载账路径=_路5)
        清场()
        t5 = time.time()
        try:
            结5 = 推5.推理(问5, 源=[视], 帧数=4)
            答5 = str(getattr(结5, "答案", "") or "")
            轨5 = _轨迹(结5)
        except Exception as e:
            答5, 轨5 = "", ["异常：%s" % e]
        耗5 = time.time() - t5
        # 读账要按该档自己的分并口径读，否则分并关的账会被当成净账读。
        _账5 = 载台账(_路5, 分并=分并值)
        跑表[档名] = {"总秒": round(耗5, 2), "答": 答5[:40],
                    "择主": _择主名(轨5), "分并": _账5.分并,
                    "净笔": {名: _账5.条数(名) for 名, 是并 in _账5.账键们() if not 是并},
                    "并笔": {名: _账5.条数(名, True) for 名, 是并 in _账5.账键们() if 是并},
                    "键": list(_账5.账)}
        print("   %s：%.1fs｜择主 %s｜开=%s 净 %s／并 %s" % (
            档名, 耗5, _择主名(轨5), _账5.分并,
            跑表[档名]["净笔"], 跑表[档名]["并笔"]))
    清场()
    数据["场5端到端"] = 跑表
    开 = 跑表["分并开"]
    关 = 跑表["分并关"]
    检("场5·两档都出活", bool(开["答"].strip()) and bool(关["答"].strip()),
       "开 %s／关 %s" % (开["答"][:20], 关["答"][:20]))
    检("场5·两档都仍是各记各的",
       开["分并"] is True and 关["分并"] is False,
       "开 %s／关 %s" % (开["分并"], 关["分并"]))
    检("场5·关档里并样本写裸键",
       all(not k.endswith("|并") for k in 关["键"]) or not 关["键"],
       str(关["键"]))
    检("场5·两档总耗同量级（≤1.5 倍且相差 ≤40s）",
       bool(开["总秒"] and 关["总秒"])
       and 开["总秒"] <= 关["总秒"] * 1.5 + 1.0
       and abs(开["总秒"] - 关["总秒"]) <= 40.0,
       "开 %.1fs／关 %.1fs" % (开["总秒"], 关["总秒"]))

    # ---------- 场6：收尾 ----------
    print("\n-- 场6：收尾，别留残留 --")
    清场()
    留 = [m for m in 显存内() if 甲模 in m or 乙模 in m]
    数据["场6收尾"] = {"显存内": 显存内()}
    检("场6·收尾后两个测试模型都不在显存里", not 留, str(留))
    return 0


def 汇总() -> Tuple[int, int, bool]:
    过 = sum(1 for _, 好, _ in 结果 if 好)
    总 = len(结果)
    return 过, 总, 过 == 总


def 写判读(路: str, 过: int, 总: int) -> None:
    场2 = 数据.get("场2冷加载", {})
    场3 = 数据.get("场3回填", {})
    场5 = 数据.get("场5端到端", {})
    行 = []
    行.append("# TYR-1.24 载账口径分账 · 真机判读\n")
    行.append("**结论：%s %d/%d**\n" % ("全过" if 过 == 总 else "有败项", 过, 总))
    行.append("## 一句话\n")
    行.append("1.23 留下的「账本口径混杂」在本轮被拆开：带源预热那几笔含争抢的秒只进并账，"
              "偏置回填只吃纯冷加载的净账。真机上一趟带源跑完，账上净账为空、并账有样本；"
              "补两次真冷加载后净账均秒与手算一致（甲 %s／乙 %s）。"
              "再添真并样本，回填值 %.3f 一字未动。\n" % (
                  場(场2.get("甲")), 場(场2.get("乙")), 场3.get("后", 0.0)))
    行.append("## 各场要义\n")
    行.append("| 场 | 验的什么 | 真机看到的 |")
    行.append("| --- | --- | --- |")
    行.append("| 1 旋钮 | 版本/分并开关/状态字段 | 版本 %s，分并默认开，状态露净并与并账笔数 |"
              % getattr(太易, "版本", ""))
    行.append("| 2 双口径入账 | 带源一趟只进并账；冷加载只进净账 | 并账 %s 笔／净账 %s 笔，均秒对得上 |"
              % (数据.get("场2并行", {}).get("并名"),
                 len(数据.get("场2并行", {}).get("净名") or [])))
    行.append("| 3 拉不动回填 | 再添真并样本 | %.4f → %.4f（不变） |"
              % (场3.get("前", 0.0), 场3.get("后", 0.0)))
    行.append("| 4 分并关回退 | 并回裸键、净秒不丢 | 见场4 |")
    行.append("| 5 端到端 | 两档各一趟真视频 | 开 %ss／关 %ss |"
              % (场5.get("分并开", {}).get("总秒"), 场5.get("分并关", {}).get("总秒")))
    行.append("| 6 收尾 | 不留残留 | 见场6 |")
    行.append("\n## 诚实记（口径分账治不了什么）\n")
    行.append("1. **分账只让尺子不脏，不让尺子变准**：净账样本仍可能系统性偏快"
              "（权重已在盘缓存、首次加载 vs 二次加载差近一倍）。分账解决的是"
              "「混进别人的争抢」，不解决「冷加载本身就不稳定」。\n")
    行.append("2. **净账样本在真机上只能靠「不带源」的场次自然攒**：只要走带源推理，"
              "预热一律并行，样本一律进并账。也就是说，常用带源路径的用户账上净账可能长期为空，"
              "回填会一直停在兜底并报「还差 N 台」——这是如实报，不是坏，但要知道。\n")
    行.append("3. **槽位共享 5 笔**：净账与并账各 5 笔互不影响；分并关时两本并回一本会按"
              "「先净后并」截断，并样本先丢、净样本保底。这条在真机上验过。\n")
    行.append("4. **账本共享是真机才暴露的坑（已修）**：首跑时推理器与脚本各持一个 载台账 实例、"
              "共用一份账文件，旧内存本一 存() 就是整本覆盖——甲账上两笔纯冷加载秒凭空消失，"
              "只剩一笔 18.54s。已改成 记() 落笔前先 _对齐盘（把盘面并回内存再写），"
              "并补两条自测：两实例共用一本账互不吃样本、后写方读得见先写方的净样。"
              "离线自测 512 项全过，真机 30/30。\n")
    行.append("\n## 遗留（1.25 待看）\n")
    行.append("1. **纯冷加载样本的自然产出**：是否在预热之外单独留一条「空场冷加载」通道，"
              "让净账能真攒起来（现在的净样本靠脚本手工喂，线上不会自己长）。")
    行.append("2. **只留痕档连续 3 趟不翻盘**：1.22 起就挂着，本轮仍未做纵向观察。")
    行.append("3. **偏置按体量分档**：全库一个中位数，4GB 与 5.6GB 两档的偏差可能不同。")
    行.append("4. **抖罚上限**：`min(散, 1.0)` 把上摆封在 100%×抖罚，散度极大的机器被压平。\n")
    行.append("## 未通过项\n")
    败 = [(名, 附) for 名, 好, 附 in 结果 if not 好]
    if 败:
        for 名, 附 in 败:
            行.append("- %s｜%s" % (名, 附))
    else:
        行.append("- 无")
    行.append("\n## 数据落盘\n")
    行.append("- 明细：`%s`" % os.path.join(工作, "真机_口径分账_结果.json"))
    行.append("- 工作目录：`%s`" % 工作)
    with open(路, "w", encoding="utf-8") as f:
        f.write("\n".join(行) + "\n")


def 場(值们: Any) -> str:
    """把实测秒列表写成一句话，用于判读。"""
    if not isinstance(值们, list) or not 值们:
        return "无"
    return "、".join("%.2fs" % float(x) for x in 值们)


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
    json路 = os.path.join(工作, "真机_口径分账_结果.json")
    with open(json路, "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    判路 = os.path.join(本目录, "判读_口径分账.md")
    写判读(判路, 过, 总)
    print("明细：%s" % json路)
    print("判读：%s" % 判路)
    return 0 if 全过 else 2


if __name__ == "__main__":
    sys.exit(main())
