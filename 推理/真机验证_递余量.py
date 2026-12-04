# -*- coding: utf-8 -*-
"""TYR-1.29 递余量实测 · 真机验证

1.26 让手自适应里的等递余量是人工拍的 0.08s：本机 ollama 回环其实只有几毫秒，
那 0.08s 等于每趟白等几十倍；换台慢机器又未必够。1.29 改成开机后对本机回环打几次
/api/version 量 RTT，取中位折半当单程余量，夹在 [0.02, 0.30]；云端后端一个探针都不发。

真机要验的这些真事：

  ① 旋钮 —— 版本 TYR-1.29；下限/兜底/上限 三个旋钮不打架；状态() 把现值/兜底/区间/
     样数/来历分开露，没探之前不许自称实测。
  ② 真探针量到东西 —— 对着真 ollama 探出的余量落在区间内、样数对得上，并且自己用墙钟
     手量三条 RTT 交叉核对（说法与墙钟不许差太远）。
  ③ 探针不惊动模型 —— 探前探后 /api/ps 一样（空还是空）：量网络不等于把 7B 顶进显存。
  ④ 真跑一轮看话术 —— 甲模冷着跑一轮，轨迹写明「传递余量 X.YYYs」+ 实测来历；
     让手那行报出的实等秒数不小于该余量（真等了，不是嘴上说说）。
  ⑤ 与旧 0.08s 对比 —— 实测值比旧常量省多少如实报；不论大小都不许放宽「<1s 不记账」。
  ⑥ 三种退路 —— 关探测 / 无本机后端 / 探不通，各自回兜底 0.08s，0.5s 内返回，不抛，
     更不许装成实测。
  ⑦ 只探一次 —— 第二次取直接吃缓存，不再发请求。
  ⑧ 收尾 —— 显存清干净。

真机模型：qwen2.5vl:7b（甲）。只读本机接口，不联网、不读密钥。

用法：python 真机验证_递余量.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

后端 = 太易.后端
体质台账 = 太易.体质台账
太易推理器 = 太易.太易推理器

本机 = "http://127.0.0.1:11434"
甲模 = "qwen2.5vl:7b"

_戳 = time.strftime("%m%d%H%M%S")
_本文件 = os.path.dirname(os.path.abspath(__file__))
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(_本文件)))
工作 = os.path.join(_会话根, "temp", "递余量_真机", _戳)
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


def 建推(名: str, 后端表: List[后端], *, 探测: Optional[bool] = None,
        载账路径: Optional[str] = None) -> 太易推理器:
    kw: Dict[str, Any] = {}
    if 探测 is not None:
        kw["预热探测"] = 探测
    return 太易推理器(后端表=后端表, 通道=None, 允许远程=False,
                      台账=体质台账(os.path.join(工作, "账_" + 名 + ".json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=True, 载账路径=载账路径, **kw)


def _轨迹(结: Any) -> List[str]:
    return [str(t) for t in (getattr(结, "轨迹", []) or [])]


def _命中(轨: List[str], 关键: str) -> Optional[str]:
    for 行 in 轨:
        if 关键 in 行:
            return 行
    return None


def _取秒(行: Optional[str]) -> Optional[float]:
    if not 行:
        return None
    m = re.search(r"(\d+\.\d+)s", 行)
    return float(m.group(1)) if m else None


def 手量(次: int = 3) -> List[float]:
    """自己直接量 /api/version 的墙钟，用来交叉核对脚本内部探针的说法。"""
    样: List[float] = []
    for _ in range(次):
        t0 = time.perf_counter()
        try:
            _get("/api/version", 超时=5.0)
        except Exception:
            return 样
        样.append(time.perf_counter() - t0)
    return 样


def _中位(xs: List[float]) -> Optional[float]:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def 主() -> int:
    print("=" * 78)
    print("TYR-1.29 递余量实测 · 真机验证")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print("ollama 不可达：%s" % e)
        return 1

    下 = float(getattr(太易, "递余下限"))
    兜 = float(getattr(太易, "递余量"))
    上 = float(getattr(太易, "递余上限"))
    样数 = int(getattr(太易, "递余探样"))
    数据["旋钮"] = {"下限": 下, "兜底": 兜, "上限": 上, "探样": 样数}

    # ---------- 场1：旋钮 ----------
    print("\n-- 场1：版本串、三个旋钮打不打架、状态键齐不齐 --")
    检("环境·ollama 可达", True, "%d 个模型" % len(标签))
    检("环境·甲模在册", 甲模 in 标签, 甲模)
    检("场1·版本串 ≥ 1.29（本脚本验的机制自 1.29 起生效，后续版本不必改脚本）",
       getattr(太易, "版本", "") >= "TYR-1.29",
       str(getattr(太易, "版本", "")))
    检("场1·三个旋钮不打架（0 < 下限 < 兜底 < 上限 ≤ 让手封顶）",
       0 < 下 < 兜 < 上 <= float(getattr(太易, "让手封顶")), f"{下} / {兜} / {上}")
    检("场1·探样是个能干活的次数", 1 <= 样数 <= 10, str(样数))
    _余0, _说0 = 太易._递余算([])
    检("场1·空样时纯函数回兜底且自称兜底", abs(_余0 - 兜) < 1e-9 and "兜底" in _说0, _说0)

    路1 = 账路径("旋钮")
    推1 = 建推("旋钮", [探("甲", 甲模)], 载账路径=路1)
    态1 = 推1.状态()
    数据["场1态"] = {k: 态1.get(k) for k in
                     ("净测递余量", "净测递余量现", "净测递余量说", "净测递余量样",
                      "净测递余兜底", "净测递余区间", "净测让手封顶")}
    检("场1·状态把兜底/区间/样数老实分开露",
       态1.get("净测递余量") == 兜 and 态1.get("净测递余兜底") == 兜
       and 态1.get("净测递余区间") == [下, 上]
       and 态1.get("净测递余量样") == 0, str(态1.get("净测递余区间")))
    检("场1·没探之前状态不自称实测（现值空、来历空）",
       态1.get("净测递余量现") is None and not str(态1.get("净测递余量说") or ""),
       f"现={态1.get('净测递余量现')} 说={态1.get('净测递余量说')!r}")

    # ---------- 场2：真探针，量到东西，但不惊动模型 ----------
    print("\n-- 场2：对着真 ollama 探 RTT，探完显存还得是空的 --")
    清场()
    前 = 显存内()
    _t0 = time.perf_counter()
    余2, 说2 = 推1._递余取()
    耗2 = time.perf_counter() - _t0
    后 = 显存内()
    样2 = 推1._递余样
    数据["场2"] = {"余": 余2, "说": 说2, "样": 样2, "耗": 耗2, "前": 前, "后": 后}
    检("场2·探出的余量落在 [下限, 上限] 区间内", 下 - 1e-9 <= 余2 <= 上 + 1e-9, str(余2))
    检("场2·来历写的是实测 RTT 而不是含糊话", "实测 RTT 中位" in 说2, 说2)
    检("场2·样数与旋钮对得上", 样2 == 样数, f"{样2} vs {样数}")
    检("场2·探针只花几百毫秒，不是拿超时当结果", 耗2 < 0.6, f"{耗2:.3f}s")
    检("场2·探前探后 /api/ps 一模一样（量网络不等于加载模型）",
       前 == 后, f"{前 or '（空）'} → {后 or '（空）'}")

    我样 = 手量(3)
    我中 = _中位(我样)
    m = re.search(r"中位\s*([\d.]+)ms", 说2)
    说中 = float(m.group(1)) if m else None
    数据["场2交叉"] = {"我量": [round(x, 5) for x in 我样],
                       "我中位ms": None if 我中 is None else round(我中 * 1000, 2),
                       "脚本中位ms": 说中}
    检("场2·脚本报的中位 RTT 与我自己手量的在同一量级（差不超过 5 倍）",
       我中 is not None and 说中 is not None
       and 0.2 <= (说中 / max(1e-6, 我中 * 1000)) <= 5.0,
       f"脚本 {说中}ms vs 我量 {'%.2f' % (我中 * 1000)}ms")

    # ---------- 场3：只探一次 ----------
    print("\n-- 场3：第二次取余量必须吃缓存，不再发请求 --")
    _t1 = time.perf_counter()
    再 = 推1._递余取()
    耗3 = time.perf_counter() - _t1
    数据["场3"] = {"耗": 耗3, "同对象": 再 is 推1._递余, "样": 推1._递余样}
    检("场3·两次取到的是同一个缓存对象", 再 is 推1._递余 and 再 == (余2, 说2), str(再))
    检("场3·第二次不再发请求（耗时近乎为零）", 耗3 < 0.02, f"{耗3 * 1000:.2f}ms")
    检("场3·样数不因再取一次而翻倍", 推1._递余样 == 样数, str(推1._递余样))

    # ---------- 场4：真跑一轮，轨迹必须写明余量与来历，让手真等够 ----------
    print("\n-- 场4：冷着真跑一轮，看轨迹里让手让了多少、是不是真等了 --")
    清场()
    路4 = 账路径("真跑")
    推4 = 建推("真跑", [探("甲", 甲模)], 载账路径=路4)
    _t2 = time.perf_counter()
    果4 = 推4.推理("用一句话说明什么是纯中文语言", 强制阴阳=False)
    耗4 = time.perf_counter() - _t2
    轨4 = _轨迹(果4)
    行余 = _命中(轨4, "传递余量")
    行手 = _命中(轨4, "让手")
    手秒 = _取秒(行手)
    余4 = 推4._递余取()[0]
    数据["场4"] = {"成": 果4.成, "耗": round(耗4, 2), "行余": 行余, "行手": 行手,
                   "余": 余4, "净笔": 推4.载账.净笔(甲模), "答案": 果4.答案[:120]}
    检("场4·这一轮真跑成了", bool(果4.成), str(果4.提示)[:120])
    检("场4·轨迹写明「传递余量 X.YYYs」", 行余 is not None and
       re.search(r"传递余量\s*(\d+\.\d+)s", 行余 or "") is not None, str(行余))
    检("场4·轨迹交代了这余量的来历（实测/兜底/封顶）",
       行余 is not None and any(x in 行余 for x in ("实测", "兜", "封顶")), str(行余))
    检("场4·轨迹里的余量就是实例实测值，不是另报一个数",
       行余 is not None and abs((_取秒(行余) or -1) - 余4) < 5e-3,
       f"轨迹 {_取秒(行余)} vs 实例 {余4}")
    检("场4·让手那行报出的实等秒数不小于余量（真等了，不是嘴上说）",
       手秒 is not None and 手秒 >= 余4 - 5e-3, f"手 {手秒}s vs 余 {余4}s")
    检("场4·余量变小也没让这一轮白跑（耗时仍正常、答案非空）",
       耗4 < 300 and bool(果4.答案), f"{耗4:.1f}s / {len(果4.答案)} 字")

    # ---------- 场5：与旧写死的 0.08s 对比，口径不许跟着放宽 ----------
    print("\n-- 场5：本机实测 vs 旧常量 0.08s；<1s 不记账这条不许松 --")
    旧 = 0.08
    差 = 余4 - 旧
    数据["场5"] = {"实测": 余4, "旧常量": 旧, "差": round(差, 4),
                   "每趟省": round(-差, 4), "说": 推4._递余取()[1]}
    检("场5·实测值与旧常量已不是同一个数（写死被真值替掉了）",
       推4.状态().get("净测递余量现") == 余4, f"{余4} vs {旧}")
    print("  实测 %.3fs / 旧 %.2fs / 差 %+.3fs（%s）" %
          (余4, 旧, 差, "比旧常量省" if 差 < 0 else "比旧常量更保守"))
    推5 = 建推("门槛", [探("甲", 甲模)], 载账路径=账路径("门槛"))
    推5._记载账({"耗": 0.9, "模型": 甲模, "态": "成"})
    数据["场5"]["门槛净笔"] = 推5.载账.净笔(甲模)
    检("场5·0.9s 的样本仍不进净账（<1s = 没加载，不是加载快）",
       推5.载账.净笔(甲模) == 0, str(推5.载账.账))

    # ---------- 场6：三种退路都回兜底，且都不许装成实测 ----------
    print("\n-- 场6：关探测 / 无本机 / 探不通，三条退路各自回兜底 --")
    推关 = 建推("关探", [探("甲", 甲模)], 探测=False, 载账路径=账路径("关探"))
    _t3 = time.perf_counter()
    余关, 说关 = 推关._递余取()
    耗关 = time.perf_counter() - _t3
    云后 = 后端(名="云后", 平台="qwen", 层级=2, 五行="金", 域=("*",),
                地址="https://example.com/v1/chat/completions", 模型="不存在")
    推云 = 建推("云端", [云后], 载账路径=账路径("云端"))
    _t4 = time.perf_counter()
    余云, 说云 = 推云._递余取()
    耗云 = time.perf_counter() - _t4
    死后 = 后端(名="死", 平台="ollama", 层级=0, 五行="水", 域=("*",),
                地址="http://127.0.0.1:9/api/chat", 模型="不存在")
    推死 = 建推("死路", [死后], 载账路径=账路径("死路"))
    _t5 = time.perf_counter()
    余死, 说死 = 推死._递余取()
    耗死 = time.perf_counter() - _t5
    数据["场6"] = {"关": [余关, 说关, round(耗关, 4)],
                   "云": [余云, 说云, round(耗云, 4)],
                   "死": [余死, 说死, round(耗死, 4), 推死._递余样]}
    检("场6·关 --预热探测 就明说是关的，不回实测",
       abs(余关 - 兜) < 1e-9 and "关 --预热探测" in 说关, 说关)
    检("场6·关探测时一个探针都不发（秒回）", 耗关 < 0.05, f"{耗关 * 1000:.2f}ms")
    检("场6·云端后端不打探针、不发外网（example.com 会挂住，秒回即证明没发）",
       abs(余云 - 兜) < 1e-9 and "无本机" in 说云 and 耗云 < 0.5,
       f"{说云} / {耗云:.3f}s")
    检("场6·探不通回兜底、不抛、也不登记假样数",
       abs(余死 - 兜) < 1e-9 and "兜底" in 说死 and 推死._递余样 == 0,
       f"{说死} / 样{推死._递余样} / {耗死:.2f}s")

    # ---------- 场7：收尾 ----------
    print("\n-- 场7：状态与实测对得上、显存清干净 --")
    态4 = 推4.状态()
    数据["场7"] = {"现": 态4.get("净测递余量现"), "说": 态4.get("净测递余量说"),
                   "样": 态4.get("净测递余量样")}
    检("场7·状态报的现值/来历/样数与实测一致",
       态4.get("净测递余量现") == 余4 and str(态4.get("净测递余量说")) == 推4._递余取()[1]
       and 态4.get("净测递余量样") >= 1,
       f"{态4.get('净测递余量现')} / {态4.get('净测递余量样')}")
    检("场7·三档退路的实例在状态里也没有一个装实测",
       all("实测" not in str(x[1]) for x in
           (("关", 说关), ("云", 说云), ("死", 说死))), 说死)
    清场()
    检("场7·收尾显存清干净", not 显存内(), "、".join(显存内()) or "（空）")

    # ---------- 汇总 ----------
    过 = sum(1 for _, ok, _ in 结果 if ok)
    print("\n" + "=" * 78)
    print(f"合计 {过}/{len(结果)} 项通过")
    _坏 = [n for n, ok, _ in 结果 if not ok]
    if _坏:
        print("未过：" + "；".join(_坏))
    print("=" * 78)
    with open(os.path.join(工作, "结果.json"), "w", encoding="utf-8") as f:
        json.dump({"过": 过, "总": len(结果),
                   "结果": [{"名": n, "过": ok, "附": a} for n, ok, a in 结果],
                   "数据": 数据}, f, ensure_ascii=False, indent=1)
    return 0 if not _坏 else 1


if __name__ == "__main__":
    raise SystemExit(主())
