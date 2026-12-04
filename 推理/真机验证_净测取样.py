# -*- coding: utf-8 -*-
"""TYR-1.26 预热净测取样（让手自适应 + 命中先查显存）· 真机验证

1.25 的净测取样在真机跑通了 35/35，但留下两处「拿经验值撑着」的地方：

  A. 让手写死 0.35s —— 起预热后死睡 0.35s 赌「预热请求已递进 ollama 队列」。
     机器快就白等，机器慢又不一定够；秒数是试出来的，不是测出来的。
     1.26 让预热线程在真正发起调用前置一个「已递出」事件，主调用等这个事件
     （封顶 1s）再加一小段 loopback 传输余量，正常几十毫秒。

  B. 驻留命中仍先起预热 —— 1.25 明知模型已在显存，照旧发一趟空请求、照旧让手
     0.35s，测出 0.16s 才判「命中驻留不记账」。1.26 起预热前先走 _显存决 看
     /api/ps，热就压根不起预热，主调用直接命中。

两项都留了退路：关 --预热探测 即退回 1.25 的「先预热后判命中」行为。

真机要验的这些真事：

  ① 旋钮落地 —— 版本 TYR-1.26；构造器 预热净测 默认开、状态() 露开关与让手常量、
     CLI 认 --预热净测 关；环境变量可关。
  ② 真冷取样 —— 清场后跑一趟纯文本，净账 +1，样本秒与独立冷加载实测同量级，
     轨迹写明「纯冷加载…已记净账」，且让手秒是老写死的 0.35s 以下（自适应生效）。
  ③ 热则不唤醒 —— 模型还在显存时紧接着再跑一趟：不起预热、不发空请求、
     <1s 的秒不许当冷加载记账（真机上若 ps 显示已卸载，如实走冷加载口径记）。
  ③b 退路有效 —— 同样的热态场景，关掉探测即退回 1.25 老路：照旧起预热、
     照旧让手，样本仍被「<1s 不记账」挡住。
  ④ 关掉就一笔不取 —— 同样清场跑一趟，净账零增长，轨迹写明「已按要求关闭」；
     总耗与开时同量级（证明取样没多花时间）。
  ⑤ 有源轮不走净测 —— 带视频跑一趟，净账不增，走的是 1.24 的并行并账老路。
  ⑥ 两笔即回填 —— 净账攒到 2 笔后 _估偏回填 认得出这台（"可回填样 1/2 台"），
     不再是"还差 2 台"的全兜底。
  ⑦ 收尾对账 —— 状态() 的净笔/并笔与账文件一致，全程显存清干净。

真机模型：qwen2.5vl:7b（甲）/ llava:latest（乙）；素材 ffmpeg 现造 12s 720p。
只读本机接口，不联网、不读密钥。

用法：python 真机验证_净测取样.py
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
甲体 = 5.6e9      # 甲模体积（GB 量级估计，仅用于回填比例，不作结论）
乙体 = 4.4e9

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "净测取样_真机", _戳)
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


def 冷加载秒(模: str) -> Optional[float]:
    """真冷加载：先卸干净再打一发，量到的就是纯加载秒（与净测口径对照）。"""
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


def _轨迹(结: Any) -> List[str]:
    return [str(t) for t in (getattr(结, "轨迹", []) or [])]


def _命中(轨: List[str], 关键: str) -> Optional[str]:
    for 行 in 轨:
        if 关键 in 行:
            return 行
    return None


def _秒(行: Optional[str]) -> Optional[float]:
    if not 行:
        return None
    m = re.search(r"(\d+\.\d+)s", 行)
    return float(m.group(1)) if m else None


def _取秒(轨: List[str], 关键: str) -> Optional[float]:
    """在轨迹里找带秒数的那一行（起预热那行只讲口径，秒在结算行）。"""
    for 行 in 轨:
        if 关键 in 行:
            s = _秒(行)
            if s is not None:
                return s
    return None


def 主() -> int:
    print("=" * 78)
    print("TYR-1.26 预热净测取样 · 真机验证（让手自适应 + 命中先查显存）")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print("ollama 不可达：%s" % e)
        return 1

    # ---------- 场1：旋钮 ----------
    print("\n-- 场1：版本串与净测旋钮落地 --")
    检("环境·ollama 可达", True, "%d 个模型" % len(标签))
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, "%s / %s" % (甲模, 乙模))
    检("场1·版本串已是 1.26", getattr(太易, "版本", "") == "TYR-1.26",
       str(getattr(太易, "版本", "")))
    _推默 = 建推("旋钮", [探("甲", 甲模)], 载账路径=账路径("旋钮"))
    检("场1·净测默认开", _推默.预热净测 is True, "")
    _推关 = 建推("旋钮关", [探("甲", 甲模)], 净测=False, 载账路径=账路径("旋钮关"))
    检("场1·构造器可关", _推关.预热净测 is False, "")
    _态1 = _推默.状态()
    检("场1·状态露开关", _态1.get("预热净测") is True, str(_态1.get("预热净测")))
    检("场1·状态露让手封顶与递余量",
       isinstance(_态1.get("净测让手封顶"), (int, float))
       and isinstance(_态1.get("净测递余量"), (int, float)),
       f"封顶 {_态1.get('净测让手封顶')} / 余量 {_态1.get('净测递余量')}")
    检("场1·让手常量不再是写死 0.35",
       float(_态1.get("净测让手封顶") or 0) == float(太易.让手封顶)
       and float(_态1.get("净测递余量") or 0) == float(太易.递余量),
       f"太易.让手封顶={太易.让手封顶} 太易.递余量={太易.递余量}")
    try:
        帮助 = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py"), "--help"],
                              capture_output=True, timeout=120)
        帮文 = (帮助.stdout or b"").decode("utf-8", "replace")
    except Exception as e:
        帮文 = ""
        print("--help 取不到：%s" % e)
    检("场1·CLI 认 --预热净测", "--预热净测" in 帮文, "")
    os.environ["TYR_PREWARM_NET"] = "0"
    _推环 = 建推("旋钮环", [探("甲", 甲模)], 载账路径=账路径("旋钮环"))
    os.environ.pop("TYR_PREWARM_NET", None)
    检("场1·环境变量可关", _推环.预热净测 is False, "")

    # ---------- 场2：真冷取样 ----------
    print("\n-- 场2：清场后纯文本一趟，净账进账 --")
    清场()
    print("  显存清空后：", 显存内() or "（空）")
    路2 = 账路径("取样")
    推2 = 建推("取样", [探("甲", 甲模)], 净测=True, 载账路径=路2)
    时0 = time.time()
    结2 = 推2.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗2 = round(time.time() - 时0, 3)
    净2 = 推2.载账.净笔(甲模)
    并2 = 推2.载账.并笔(甲模)
    轨2 = _轨迹(结2)
    行2 = _命中(轨2, "已记净账")
    样2 = 推2.载账.账.get(甲模) or []
    数据["场2"] = {"耗": 耗2, "净笔": 净2, "并笔": 并2, "样": 样2, "行": 行2,
                 "答案": (结2.答案 or "")[:40]}
    检("场2·推理本身出活", bool(结2.成 and (结2.答案 or "").strip()),
       f"{耗2}s；{((结2.答案 or '') or (结2.提示 or ''))[:60]}")
    检("场2·净账进了一笔", 净2 == 1, str(样2))
    检("场2·并账未被污染", 并2 == 0, str(推2.载账.账))
    检("场2·起预热那行交代了口径", bool(_命中(轨2, "与主调用共用一份权重")), "")
    检("场2·结算行写明已记净账", bool(行2), str(行2))
    _秒2 = _取秒(轨2, "已记净账")
    检("场2·样本秒过 1s 门槛", (_秒2 or 0) >= 1.0, f"{_秒2}s")

    # TYR-1.26：让手不再死睡 0.35s，而是等预热线程「已递出」信号 + 一小段传输余量
    _让2: Optional[float] = None
    for _行 in 轨2:
        _m = re.search(r"让手\s*([\d.]+)s（等递出自适应）", _行)
        if _m:
            _让2 = float(_m.group(1))
            break
    数据["场2"]["让手"] = _让2
    检("场2·让手秒是等出来的、且快于旧写死 0.35s",
       _让2 is not None and _让2 < 0.35, f"让手 {_让2}s（1.25 写死 0.35s）")

    独2 = 冷加载秒(甲模)
    数据["场2"]["独冷"] = 独2
    if 独2 and _秒2:
        差 = abs(_秒2 - 独2)
        检("场2·样本秒与独立冷加载同量级", 差 <= max(6.0, 独2 * 0.6),
           f"净测 {_秒2:.2f}s vs 独立 {独2:.2f}s，差 {差:.2f}s")

    # ---------- 场3：热则不唤醒 ----------
    print("\n-- 场3：模型还在显存，紧接着再跑一趟 --")
    路3 = 账路径("驻留")
    shutil.copyfile(路2, 路3)            # 接着场2 那本账走，验的是同一本账的增账规则
    推3 = 建推("驻留", [探("甲", 甲模)], 净测=True, 载账路径=路3)
    检("场3·承接了场2 的净样本", 推3.载账.净笔(甲模) == 1, str(推3.载账.账))
    _余3 = 显存内()
    检("场3·起手模型确实还在显存", bool(_余3), "、".join(_余3) or "（空）")
    时0 = time.time()
    结3 = 推3.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗3 = round(time.time() - 时0, 3)
    净3 = 推3.载账.净笔(甲模)
    轨3 = _轨迹(结3)
    行3 = _命中(轨3, "已在显存")
    行3b = _命中(轨3, "不起预热")
    让3 = _命中(轨3, "让手")
    数据["场3"] = {"耗": 耗3, "净笔": 净3, "热行": 行3, "不起预热": 行3b,
                 "让手行": 让3, "成": 结3.成, "答案": (结3.答案 or "")[:40]}
    检("场3·推理本身出活", bool(结3.成 and (结3.答案 or "").strip()),
       f"{耗3}s；{((结3.答案 or '') or (结3.提示 or ''))[:60]}")
    检("场3·先查显存、认出已在驻留", bool(行3), str(行3))
    检("场3·热态不起预热也不让手", bool(行3b) and 让3 is None,
       str(行3b) if 让3 is None else ("仍起预热：" + str(让3)))
    if 行3b:
        检("场3·热态一笔净账都不记", 净3 == 1, f"净账仍 {净3} 笔：{推3.载账.账.get(甲模)}")
        检("场3·没被空预热拖成慢轮", 耗3 < 5.0, f"{耗3}s")
    else:
        检("场3·ps 说已卸载则如实走冷加载口径记", 净3 == 2,
           f"{耗3}s，净账 {净3} 笔，按冷加载口径如实记")

    # ---------- 场3b：关探测退回老路 ----------
    print("\n-- 场3b：热态下关掉探测，退回 1.25 的「先预热后判命中」 --")
    路3b = 账路径("退路")
    shutil.copyfile(路2, 路3b)
    推3b = 建推("退路", [探("甲", 甲模)], 净测=True, 载账路径=路3b, 探测=False)
    时0 = time.time()
    结3b = 推3b.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗3b = round(time.time() - 时0, 3)
    净3b = 推3b.载账.净笔(甲模)
    轨3b = _轨迹(结3b)
    数据["场3b"] = {"耗": 耗3b, "净笔": 净3b, "成": 结3b.成, "尾": 轨3b[-4:]}
    检("场3b·推理本身出活", bool(结3b.成), f"{耗3b}s")
    if _余3:
        检("场3b·关探测后照旧起预热并让手", bool(_命中(轨3b, "让手")),
           str(_命中(轨3b, "让手")))
        检("场3b·<1s 的命中驻留仍被挡住不入账", 净3b == 1,
           f"净账仍 {净3b} 笔：{推3b.载账.账.get(甲模)}")
    else:
        检("场3b·模型不在显存则照旧记一笔净账", 净3b == 2, f"净账 {净3b} 笔")

    # ---------- 场4：关掉对照 ----------
    print("\n-- 场4：同样清场跑一趟，净测关 --")
    清场()
    路4 = 账路径("关闭")
    推4 = 建推("关闭", [探("甲", 甲模)], 净测=False, 载账路径=路4)
    时0 = time.time()
    结4 = 推4.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
    耗4 = round(time.time() - 时0, 3)
    净4 = 推4.载账.净笔(甲模)
    行4 = _命中(_轨迹(结4), "已按要求关闭")
    数据["场4"] = {"耗": 耗4, "净笔": 净4, "行": 行4}
    检("场4·推理本身出活", bool(结4.成), f"{耗4}s")
    检("场4·一笔净样都不取", 净4 == 0, str(推4.载账.账))
    检("场4·轨迹写明已关", bool(行4), str(行4))
    if 耗2 > 0:
        检("场4·取样没多花时间", abs(耗2 - 耗4) <= max(8.0, 耗4 * 0.5),
           f"开 {耗2}s / 关 {耗4}s")

    # ---------- 场5：有源轮不走净测 ----------
    print("\n-- 场5：带视频一趟，走 1.24 的并行并账老路 --")
    视 = os.path.join(工作, "场5.mp4")
    成视, 错视 = 造视频(视, 12)
    检("场5·素材就绪", 成视, 错视[:120])
    清场()
    路5 = 账路径("有源")
    推5 = 建推("有源", [探("甲", 甲模)], 净测=True, 载账路径=路5)
    时0 = time.time()
    结5 = 推5.推理("这段视频画面里在动什么？一句话。", 源=[视], 帧数=4, 强制阴阳=False)
    耗5 = round(time.time() - 时0, 3)
    净5 = 推5.载账.净笔(甲模)
    并5 = 推5.载账.并笔(甲模)
    轨5 = _轨迹(结5)
    数据["场5"] = {"耗": 耗5, "净笔": 净5, "并笔": 并5}
    检("场5·推理本身出活", bool(结5.成), f"{耗5}s")
    检("场5·有源轮不记净账", 净5 == 0, str(推5.载账.账))
    检("场5·没走净测取样", _命中(轨5, "纯冷加载") is None,
       f"并账 {并5} 笔，净账 {净5} 笔")

    # ---------- 场6：两笔即回填 ----------
    print("\n-- 场6：净账攒到两笔，回填认得出这台 --")
    轮6: List[Dict[str, Any]] = []
    for i in range(3):
        if 载台账(路2).净笔(甲模) >= 2:
            break                      # 已经攒够两笔，不再多跑（不多花一分钟）
        清场()
        if 显存内():
            time.sleep(1.2)            # 卸载没落地就再等一下，别把「还在显存」算成冷加载
        推6 = 建推("回填%d" % i, [探("甲", 甲模)], 净测=True, 载账路径=路2)
        时0 = time.time()
        结6 = 推6.推理("用一句话说明什么是纯中文编程语言。", 强制阴阳=False)
        轮6.append({"轮": i + 1, "耗": round(time.time() - 时0, 3),
                    "净笔": 推6.载账.净笔(甲模), "尾": _轨迹(结6)[-3:]})
        数据.setdefault("场6轮", []).append(轮6[-1])
    经6 = 载台账(路2)
    笔6 = 经6.净笔(甲模)
    稳6 = 经6.稳(甲模)
    值6, 注6 = 太易._估偏回填(经6, {甲模: 甲体, 乙模: 乙体})
    数据["场6"] = {"净笔": 笔6, "稳": 稳6, "偏": 值6, "注": 注6, "轮": 轮6}
    检("场6·每轮冷跑都进了一笔净账", 笔6 == 1 + len(轮6),
       f"场2 起手 1 笔 + 本轮 {len(轮6)} 轮 → 实得 {笔6} 笔：{经6.账.get(甲模)}")
    检("场6·净账已攒到两笔", 笔6 >= 2, f"{笔6} 笔：{经6.账.get(甲模)}")
    检("场6·稳样算得出来", 稳6 is not None and 稳6 > 0, f"{稳6}s")
    检("场6·回填认得出这台", "可回填样 1/2 台" in (注6 or ""), 注6 or "")
    检("场6·偏置落在合理区间", 0.6 <= 值6 <= 2.0, f"×{值6:.3f}")

    # ---------- 场7：收尾对账 ----------
    print("\n-- 场7：状态与账文件对账 --")
    态7 = 推2.状态()
    检("场7·状态露净笔", (态7.get("载账净笔") or {}).get(甲模, 0) >= 1,
       str(态7.get("载账净笔")))
    检("场7·净并不互相串账", (态7.get("载账并笔") or {}).get(甲模, 0) == 0,
       str(态7.get("载账并笔")))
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
