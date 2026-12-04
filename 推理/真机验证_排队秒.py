# -*- coding: utf-8 -*-
"""TYR-1.27 第三口径「排队秒」· 真机验证

1.24 把账分成净账/并账，1.25 让无源轮自然取样，1.26 把让手的 0.35s 换成等「已递出」。
三代下来账上仍缺一件事：主调用到底在预热槽后排队等了几秒？

净测路径能成立，前提就是 ollama 单并发槽按入队先后取活——预热先入队承担加载，
主调用排在它后面。主调用这段时间的等待，一直被打包进「主调用耗时」，账上看不见，
于是「净测几乎不额外花时间」这句话全靠人信，没有数可查。1.27 把它单记一本旁账。

真机要验的这些真事：

  ① 旋钮落地 —— 版本 TYR-1.27；状态() 露 载账排队 / 排队旁账说；旁账落在
     主账同目录的 *_排队.json，主账文件一个字节都没动。
  ② 冷着跑一轮能量出来 —— 清场后纯文本一趟：净账 +1、旁账 +1，排队秒与
     「净测样本秒 − 让手秒」对得上（差 ≤1s），轨迹写明「排队留痕」。
  ③ 热则不记 —— 模型还在显存（命中驻留，不起预热）那轮：无槽释放时刻，
     旁账不增、轨迹无排队留痕，宁可少一笔也不编。
  ③b 笔数对齐 —— 热态关探测退回老路：照旧起预热、照旧让手，但样本被 1s 门槛
     挡住不记净账，此时旁账也不许长（有排队没加载的孤儿数会让判读错位）。
  ④ 关掉一笔不记 —— 净测关：净账 0、旁账 0。
  ⑤ 并账口径也留痕 —— 带视频一趟：并账 +1、旁账 |并 +1，且净账/旁账净口径不动。
  ⑥ 端到端对账 —— 三轮冷跑后：旁账笔数 == 净账笔数；重开账读得回来；
     旁账里的巨值不参与回填（回填只认主账）。
  ⑦ 收尾 —— 状态与账文件一致，显存清干净。

真机模型：qwen2.5vl:7b（甲）/ llava:latest（乙）；素材 ffmpeg 现造 12s 720p。
只读本机接口，不联网、不读密钥。

用法：python 真机验证_排队秒.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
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
甲体 = 5.6e9
乙体 = 4.4e9

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "排队秒_真机", _戳)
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


def 建推(名: str, 后端表: List[后端], *, 净测: Optional[bool] = None,
        载账路径: Optional[str] = None, 分并: Optional[bool] = None,
        探测: Optional[bool] = True) -> 太易推理器:
    return 太易推理器(后端表=后端表, 通道=None, 允许远程=False,
                      台账=体质台账(os.path.join(工作, "账_" + 名 + ".json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=探测, 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=True, 载账路径=载账路径, 载账分并=分并,
                      预热净测=净测)


def 造视频(路径: str, 秒数: int = 12) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", "testsrc2=s=1280x720:r=25:d=%d" % int(秒数), "-an",
          "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    错 = (r.stderr or b"").decode("utf-8", "replace")[-300:]
    return r.returncode == 0 and os.path.isfile(路径), 错


def _轨迹(结: Any) -> List[str]:
    return [str(t) for t in (getattr(结, "轨迹", []) or [])]


def _命中(轨: List[str], 关键: str) -> Optional[str]:
    for 行 in 轨:
        if 关键 in 行:
            return 行
    return None


def _排秒(轨: List[str]) -> Optional[float]:
    """从「排队留痕」那行抠出排队秒（真机读数，不靠内部变量）。"""
    行 = _命中(轨, "排队留痕")
    if not 行:
        return None
    m = re.search(r"排队\s*([\d.]+)s", 行)
    return float(m.group(1)) if m else None


def _取秒(轨: List[str], 关键: str) -> Optional[float]:
    for 行 in 轨:
        if 关键 in 行:
            m = re.search(r"(\d+\.\d+)s", 行)
            if m:
                return float(m.group(1))
    return None


def _让手(轨: List[str]) -> Optional[float]:
    for 行 in 轨:
        m = re.search(r"让手\s*([\d.]+)s", 行)
        if m:
            return float(m.group(1))
    return None


def _旁(账: 载台账) -> Dict[str, List[float]]:
    return {k: list(v) for k, v in (账.排账 or {}).items()}


def 主() -> int:
    print("=" * 78)
    print("TYR-1.27 第三口径 · 排队秒旁账 · 真机验证")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print("ollama 不可达：%s" % e)
        return 1

    # ---------- 场1：旋钮 ----------
    print("\n-- 场1：版本串、旁账路径、状态露键 --")
    检("环境·ollama 可达", True, "%d 个模型" % len(标签))
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, "%s / %s" % (甲模, 乙模))
    检("场1·版本串已是 1.27", getattr(太易, "版本", "") == "TYR-1.27",
       str(getattr(太易, "版本", "")))
    路1 = 账路径("旋钮")
    _账1 = 载台账(路1)
    检("场1·旁账落在主账同目录同前缀", _账1.旁径 == os.path.splitext(路1)[0] + "_排队.json",
       _账1.旁径)
    检("场1·旁账路径与主账不同一个文件", _账1.旁径 != _账1.路径, _账1.旁径)
    _推1 = 建推("旋钮", [探("甲", 甲模)], 载账路径=路1)
    _态1 = _推1.状态()
    检("场1·状态露排队旁账字典", isinstance(_态1.get("载账排队"), dict),
       str(_态1.get("载账排队")))
    检("场1·状态交代旁账口径", "排队旁账" in str(_态1.get("排队旁账说")),
       str(_态1.get("排队旁账说")))
    检("场1·空账就说空、不装样本", "空" in str(_态1.get("排队旁账说")),
       str(_态1.get("排队旁账说")))
    数据["场1"] = {"旁径": _账1.旁径, "说": str(_态1.get("排队旁账说"))}

    # ---------- 场2：冷着跑一轮，排能量出来 ----------
    print("\n-- 场2：清场后纯文本一趟，排队秒该与加载秒对得上 --")
    清场()
    print("  显存清空后：", 显存内() or "（空）")
    路2 = 账路径("冷取样")
    推2 = 建推("冷取样", [探("甲", 甲模)], 净测=True, 载账路径=路2)
    时0 = time.time()
    结2 = 推2.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗2 = round(time.time() - 时0, 3)
    轨2 = _轨迹(结2)
    净2 = 推2.载账.净笔(甲模)
    旁2 = 推2.载账.排队们(甲模)
    排2 = _排秒(轨2)
    样2 = _取秒(轨2, "已记净账")
    让2 = _让手(轨2)
    数据["场2"] = {"耗": 耗2, "净笔": 净2, "旁": 旁2, "排队": 排2, "样本秒": 样2,
                 "让手": 让2, "行": _命中(轨2, "排队留痕"), "答案": (结2.答案 or "")[:40]}
    检("场2·推理本身出活", bool(结2.成 and (结2.答案 or "").strip()),
       f"{耗2}s；{((结2.答案 or '') or (结2.提示 or ''))[:60]}")
    检("场2·净账进了一笔", 净2 == 1, str(推2.载账.账.get(甲模)))
    检("场2·旁账也进了一笔", len(旁2) == 1, str(推2.载账.排账))
    检("场2·轨迹写出排队留痕那行", bool(_命中(轨2, "排队留痕")),
       str(_命中(轨2, "排队留痕")))
    检("场2·排队秒是真读数、不是 0 也不是编的", 排2 is not None and 排2 > 0.0,
       f"{排2}s")
    if 样2 and 排2 is not None and 让2 is not None:
        # 净测样本秒量的就是预热那段加载；主调用在预热递出后 0.08s 起，等槽到最后，
        # 所以排队 ≈ 加载秒 − 让手。差过 1s 就说明两个口径量的不是同一段时间。
        预 = 样2 - 让2
        检("场2·排队秒与「样本秒−让手」对得上（同量同一段时间）",
           abs(排2 - 预) <= 1.0, f"排队 {排2:.2f}s vs 预期 {预:.2f}s（差 {abs(排2 - 预):.2f}s）")
        检("场2·排队占本轮大头，说清是谁省的加载", 排2 / max(耗2, 0.001) > 0.5,
           f"排 {排2:.2f}s / 本轮 {耗2}s")
    检("场2·旁账中位与旁账样本一致",
       abs(float(推2.载账.排队中位(甲模) or -1) - float(旁2[0])) < 1e-6,
       f"{推2.载账.排队中位(甲模)} vs {旁2}")

    # ---------- 场3：热态命中驻留，不记排队 ----------
    print("\n-- 场3：模型还在显存（不起预热）时，旁账不许长 --")
    _余3 = 显存内()
    检("场3·起手模型确实还在显存", bool(_余3), "、".join(_余3) or "（空）")
    路3 = 账路径("驻留")
    shutil.copyfile(路2, 路3)
    if os.path.exists(os.path.splitext(路2)[0] + "_排队.json"):
        shutil.copyfile(os.path.splitext(路2)[0] + "_排队.json",
                        os.path.splitext(路3)[0] + "_排队.json")
    推3 = 建推("驻留", [探("甲", 甲模)], 净测=True, 载账路径=路3)
    检("场3·承接了场2 的旁账一笔", len(推3.载账.排队们(甲模)) == 1,
       str(推3.载账.排账))
    时0 = time.time()
    结3 = 推3.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗3 = round(time.time() - 时0, 3)
    轨3 = _轨迹(结3)
    旁3 = 推3.载账.排队们(甲模)
    数据["场3"] = {"耗": 耗3, "旁": 旁3, "净笔": 推3.载账.净笔(甲模),
                 "不起预热": _命中(轨3, "不起预热"), "排队行": _命中(轨3, "排队留痕")}
    检("场3·推理本身出活", bool(结3.成), f"{耗3}s")
    if _命中(轨3, "不起预热"):
        检("场3·不起预热时旁账一笔不长", len(旁3) == 1, str(推3.载账.排账))
        检("场3·没有槽释放时刻就不写排队留痕", _命中(轨3, "排队留痕") is None,
           str(_命中(轨3, "排队留痕")))
        检("场3·旁账笔数与净账笔数仍对齐",
           len(旁3) == 推3.载账.净笔(甲模), f"旁 {len(旁3)} / 净 {推3.载账.净笔(甲模)}")
    else:
        检("场3·ps 说已卸载则如实记一笔排队", len(旁3) == 2,
           f"{耗3}s，旁账 {旁3}")

    # ---------- 场3b：热态关探测，退回老路，笔数仍对齐 ----------
    print("\n-- 场3b：热态关探测，照旧起预热但不许长出孤儿排队样本 --")
    if _余3:
        路3b = 账路径("退路")
        shutil.copyfile(路2, 路3b)
        if os.path.exists(os.path.splitext(路2)[0] + "_排队.json"):
            shutil.copyfile(os.path.splitext(路2)[0] + "_排队.json",
                            os.path.splitext(路3b)[0] + "_排队.json")
        推3b = 建推("退路", [探("甲", 甲模)], 净测=True, 载账路径=路3b, 探测=False)
        结3b = 推3b.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
        轨3b = _轨迹(结3b)
        净3b = 推3b.载账.净笔(甲模)
        旁3b = 推3b.载账.排队们(甲模)
        数据["场3b"] = {"净笔": 净3b, "旁": 旁3b, "让手": _命中(轨3b, "让手"),
                     "尾": 轨3b[-4:]}
        检("场3b·关探测后照旧起预热并让手", bool(_命中(轨3b, "让手")),
           str(_命中(轨3b, "让手")))
        检("场3b·<1s 命中驻留不入净账", 净3b == 1, f"净账 {净3b} 笔")
        检("场3b·主账不落笔那轮旁账也不许长（笔数对齐）",
           len(旁3b) == 净3b, f"旁 {len(旁3b)} / 净 {净3b}")
    else:
        检("场3b·模型不在显存，本场略过", True, "热态前置不成立")

    # ---------- 场4：关掉净测，一笔不记 ----------
    print("\n-- 场4：净测关，跑一趟，两本账都不许长 --")
    清场()
    路4 = 账路径("关闭")
    推4 = 建推("关闭", [探("甲", 甲模)], 净测=False, 载账路径=路4)
    结4 = 推4.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    检("场4·推理本身出活", bool(结4.成), f"{推4.载账.净笔(甲模)} 笔净账")
    检("场4·净账零增长", 推4.载账.净笔(甲模) == 0, str(推4.载账.账))
    检("场4·旁账零增长", 推4.载账.排队们(甲模) == [], str(推4.载账.排账))
    检("场4·轨迹无排队留痕", _命中(_轨迹(结4), "排队留痕") is None,
       str(_轨迹(结4)[-3:]))

    # ---------- 场5：并账口径也留痕 ----------
    print("\n-- 场5：带视频一趟，并账与 |并 旁账各一笔 --")
    视 = os.path.join(工作, "场5.mp4")
    成视, 错视 = 造视频(视, 12)
    检("场5·素材就绪", 成视, 错视[:120])
    清场()
    路5 = 账路径("有源")
    推5 = 建推("有源", [探("甲", 甲模)], 净测=True, 载账路径=路5)
    结5 = 推5.推理("这段视频画面里在动什么？一句话。", 源=[视], 帧数=4, 强制阴阳=False)
    并5 = 推5.载账.并笔(甲模)
    旁5并 = 推5.载账.排队们(甲模, True)
    旁5净 = 推5.载账.排队们(甲模, False)
    排5 = _排秒(_轨迹(结5))
    数据["场5"] = {"并笔": 并5, "净笔": 推5.载账.净笔(甲模), "旁并": 旁5并,
                 "旁净": 旁5净, "排队": 排5, "成": 结5.成}
    检("场5·推理本身出活", bool(结5.成), str((结5.答案 or "")[:40]))
    检("场5·并账进了一笔", 并5 >= 1, f"并账 {并5} 笔")
    检("场5·旁账 |并 也进了一笔", len(旁5并) >= 1, str(推5.载账.排账))
    检("场5·净口径旁账没被并样本污染", 旁5净 == [], str(推5.载账.排账))
    检("场5·有源轮也写出排队留痕", 排5 is not None, str(_命中(_轨迹(结5), "排队留痕")))

    # ---------- 场6：端到端三轮，笔数对齐、读得回、不进回填 ----------
    print("\n-- 场6：三轮冷跑，旁账笔数==净账笔数，且不参与回填 --")
    轮6: List[Dict[str, Any]] = []
    for i in range(3):
        清场()
        if 显存内():
            time.sleep(1.2)
        推6 = 建推("端到端%d" % i, [探("甲", 甲模)], 净测=True, 载账路径=路2)
        结6 = 推6.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
        轮6.append({"轮": i + 1, "净笔": 推6.载账.净笔(甲模),
                    "旁笔": len(推6.载账.排队们(甲模)),
                    "排队": _排秒(_轨迹(结6)), "成": 结6.成})
        数据.setdefault("场6轮", []).append(轮6[-1])
    经6 = 载台账(路2)
    净6 = 经6.净笔(甲模)
    旁6 = 经6.排队们(甲模)
    偏6, 注6 = 太易._估偏回填(经6, {甲模: 甲体, 乙模: 乙体})
    重6 = 载台账(路2)
    # 往旁账里塞一个荒谬的巨值：若旁账进了回填，偏置会立刻崩；只看主账就该纹丝不动。
    # 塞在副本账上，不弄脏场2 那本（场7 还要拿它对账）。
    路6塞 = 账路径("塞巨值")
    shutil.copyfile(路2, 路6塞)
    if os.path.exists(os.path.splitext(路2)[0] + "_排队.json"):
        shutil.copyfile(os.path.splitext(路2)[0] + "_排队.json",
                        os.path.splitext(路6塞)[0] + "_排队.json")
    经6塞 = 载台账(路6塞)
    经6塞.记排队(甲模, 999.0)
    偏6b, 注6b = 太易._估偏回填(经6塞, {甲模: 甲体, 乙模: 乙体})
    数据["场6"] = {"净笔": 净6, "旁": 旁6, "偏": 偏6, "注": 注6,
                 "偏塞巨值后": 偏6b, "注塞巨值后": 注6b,
                 "重读旁": 重6.排队们(甲模), "轮": 轮6}
    检("场6·三轮都进了净账", 净6 == 1 + len(轮6), f"{净6} 笔：{经6.账.get(甲模)}")
    检("场6·旁账笔数与净账笔数一致", len(旁6) == 净6, f"旁 {len(旁6)} / 净 {净6}")
    检("场6·排队中位是一个像样的秒数", 经6.排队中位(甲模) is not None
       and 经6.排队中位(甲模) > 0.0, str(经6.排队中位(甲模)))
    检("场6·重开账读得回同一批旁样本", 重6.排队们(甲模) == 旁6, str(重6.排账))
    检("场6·回填照旧只认主账（塞巨值后偏置不变）",
       偏6b == 偏6 and 注6b == 注6, f"{偏6:.3f} → {偏6b:.3f}")
    检("场6·回填仍认得出这台", "可回填样 1/2 台" in (注6 or ""), 注6 or "")

    # ---------- 场7：收尾对账 ----------
    print("\n-- 场7：状态与账文件对账，显存清干净 --")
    # 用同一份盘上账对账：推2 是场2 那一刻的对象，它内存里只有 1 笔，
    # 拿它跟攒到 4 笔的盘上账比是比两个时点，不是验落盘一致性。
    推7 = 建推("对账", [探("甲", 甲模)], 载账路径=路2)
    _态7 = 推7.状态()
    _账7 = 载台账(路2)
    检("场7·重开账后状态认得场6 攒下的旁样本",
       len(推7.载账.排队们(甲模)) == 净6, f"重开得 {len(推7.载账.排队们(甲模))} 笔")
    检("场7·状态里的排队键覆盖账上模型",
       set((_态7.get("载账排队") or {}).keys()) >= {甲模}, str(_态7.get("载账排队")))
    检("场7·状态旁账中位与盘上账文件一致",
       abs(float((_态7.get("载账排队") or {}).get(甲模) or -1)
           - float(_账7.排队中位(甲模) or -2)) < 1e-6,
       f"{(_态7.get('载账排队') or {}).get(甲模)} vs {_账7.排队中位(甲模)}")
    检("场7·状态旁账说带得出中位而不是一句空话",
       "11" in str(_态7.get("排队旁账说")) or "10" in str(_态7.get("排队旁账说")),
       str(_态7.get("排队旁账说")))
    检("场7·主账文件没被旁账写脏（仍是纯数字列表）",
       all(isinstance(v, list) for v in (_账7.账 or {}).values()), str(_账7.账)[:120])
    清场()
    余7 = 显存内()
    检("场7·收尾显存清干净", len(余7) == 0, "、".join(余7) or "（空）")

    print("\n" + "=" * 78)
    过 = sum(1 for _n, _ok, _a in 结果 if _ok)
    print(f"合计 {过}/{len(结果)} 项通过")
    失败 = [n for n, ok, _a in 结果 if not ok]
    if 失败:
        print("未过：" + "；".join(失败))
    with open(os.path.join(工作, "结果.json"), "w", encoding="utf-8") as f:
        json.dump({"项": [{"名": n, "过": ok, "附": a} for n, ok, a in 结果],
                   "数据": 数据}, f, ensure_ascii=False, indent=2)
    print("过程数据：" + os.path.join(工作, "结果.json"))
    print("=" * 78)
    return 0 if not 失败 else 2


if __name__ == "__main__":
    raise SystemExit(主())
