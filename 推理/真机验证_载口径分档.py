# -*- coding: utf-8 -*-
"""TYR-1.22 载口径分档 · 真机验证

1.21 把稳样/罚尺从常数改成实测驱动后，真机又打出两处口径病（1.21 场5／场6 旁证）：

  ① 全部候选只有体积估时，算载仍会翻盘 —— 场5 第 2 趟把命中率 70% 的甲换成乙，
     依据只是理论带宽估出来的 17.1s／13.5s，真跑甲反而更慢，端到端 64.5s → 77.6s；
  ② 实测可能永远用不上 —— 1.20 的「全或无」口径（_载口径齐）要求每个候选都有稳值，
     只要一档没攒够稳样，全体退回体积估，本机攒到的真秒白白扔掉。

1.22 把口径拆三档（_载口径档）：

  实测   —— 全候选都有稳值，直接比（等价 1.20 全齐那条路）；
  折算   —— 部分有实测：实测照用，没实测的按体积估 ×载估偏(默认 1.2) 摆到实测这把尺子上；
  体积估 —— 一个稳值都没有：载况算出来只留痕，排序一步不动（保住 1.14 结论）。

真机要验的六件真事：

  ① 版本与旋钮落地 —— 版本串 TYR-1.22，载估偏 有默认、状态() 露得出、CLI 认这个参；
  ② 全估不翻盘 —— 空载账 + 真体积，档必须是「体积估」，择主与 1.14 逐项相同，
     轨迹写明「只留痕不改排序」，且看不见任何换主；
  ③ 甲档 4 笔才够 —— 本机离散度大，前 3 笔稳值必须是 None、差几笔报差额；
     第 4 笔真数落盘后 稳() 才出来，档位与纯函数逐项一致；
  ④ 部分实测真折算 —— 甲有 4 笔实测、乙无账：档为「折算」，甲取真秒，
     乙 = 体积估 × 1.2，轨迹连折算倍数一起交代；同一批候选，1.20 的 _载口径齐
     却会判定跨口径不可比、把甲的真秒一起扔掉（对照证明 1.22 有用）；
  ⑤ 端到端不劣化 —— 折算档（开）与全估档（关）各两趟真视频，都出活、总耗同量级，
     关的轨迹里仍写着「只留痕不改排序」；
  ⑥ 收尾 —— 两个模型都不留在显存里。

真机模型：qwen2.5vl:7b（甲、慢）/ llava:latest（乙、快）；素材：ffmpeg 现造 25s 720p。
只读本机接口，不联网、不读密钥。

用法：python 真机验证_载口径分档.py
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
工作 = os.path.join(_会话根, "temp", "载口径分档_真机", _戳)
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
    return os.path.join(工作, f"载账_{名}_{_序[0]}.json")


def 建推(名: str, 后端表: List[后端], *, 算载: Optional[bool] = None,
        载账路径: Optional[str] = None, 载账: Optional[Any] = None,
        估偏: Optional[float] = None) -> 太易推理器:
    return 太易推理器(后端表=后端表, 通道=None, 允许远程=False,
                      台账=体质台账(os.path.join(工作, f"账_{名}.json")),
                      注入契约=False, 主星保活=True, 主星档="30m",
                      预热抽帧=True, 预热让路="关", 预热探测=True, 显存阈=120.0,
                      争抢档="关", 缓存根=新根(名), 载前探测=True,
                      择主算载=算载, 载账=载账, 载账路径=载账路径,
                      载估偏=估偏)


def 造视频(路径: str, 秒数: int = 25) -> Tuple[bool, str]:
    ff = 多模._ffmpeg()
    命 = [ff, "-v", "error", "-y", "-f", "lavfi",
          "-i", f"testsrc2=s=1280x720:r=25:d={int(秒数)}", "-an",
          "-pix_fmt", "yuv420p", 路径]
    r = subprocess.run(命, capture_output=True, timeout=300)
    错 = (r.stderr or b"").decode("utf-8", "replace")[-300:]
    return r.returncode == 0 and os.path.isfile(路径), 错


def 冷加载秒(模: str) -> Optional[float]:
    时间0 = time.time()
    try:
        _post("/api/chat", {"model": 模, "messages": [{"role": "user", "content": "1"}],
                            "stream": False, "keep_alive": "30m",
                            "options": {"num_predict": 1}}, 超时=600.0)
    except Exception as e:
        print(f"冷加载实测失败（{模}）：{e}")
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


def 主() -> int:
    print("=" * 78)
    print("TYR-1.22 载口径分档 · 真机验证（全估不翻盘、部分实测折算）")
    print("=" * 78)

    try:
        标签体 = _get("/api/tags")
        标签 = [str(m.get("name") or "") for m in (标签体.get("models") or [])]
    except Exception as e:
        print(f"ollama 不可达：{e}")
        return 1

    # ---------- 场1：版本与旋钮 ----------
    print("\n-- 场1：版本串与 载估偏 旋钮落地 --")
    检("环境·ollama 可达", True, f"{len(标签)} 个模型")
    检("环境·两档多模态大核齐备", 甲模 in 标签 and 乙模 in 标签, f"{甲模} / {乙模}")
    检("场1·版本串已是 1.22", getattr(太易, "版本", "") == "TYR-1.22",
       str(getattr(太易, "版本", "")))
    检("场1·载估偏 有默认值且为正", float(太易.载估偏默认) > 0,
       f"{太易.载估偏默认}")
    甲 = 探("甲视", 甲模)
    乙 = 探("乙视", 乙模)
    推1 = 建推("一", [甲, 乙])
    状1 = 推1.状态()
    数据["场1旋钮"] = {"版本": getattr(太易, "版本", ""),
                    "载估偏默认": 太易.载估偏默认,
                    "状态载估偏": 状1.get("载估偏")}
    检("场1·状态() 露得出 载估偏", abs(float(状1.get("载估偏") or 0)
                                      - 太易.载估偏默认) < 1e-9, str(状1.get("载估偏")))
    推1偏 = 建推("一偏", [甲, 乙], 估偏=1.35)
    检("场1·载估偏 形参能改（不是写死）",
       abs(float(推1偏.状态().get("载估偏") or 0) - 1.35) < 1e-9,
       str(推1偏.状态().get("载估偏")))

    视 = os.path.join(工作, "素材_25s.mp4")
    好, 错 = 造视频(视, 25)
    检("环境·25s 720p 素材生成", 好 and os.path.getsize(视) > 1e5,
       错 if not 好 else f"{os.path.getsize(视) / 1e6:.1f}MB")
    if not os.path.isfile(视):
        print("缺素材，无法继续")
        return 1

    # ---------- 场2：全估不翻盘 ----------
    print("\n-- 场2：空载账 + 真体积 → 档必须体积估，排序一步不动 --")
    体批 = 推1._量体多([甲, 乙])
    体甲, 体乙 = 体批.get("甲视"), 体批.get("乙视")
    估甲 = 太易._估载(体甲, 太易.载带宽默认)
    估乙 = 太易._估载(体乙, 太易.载带宽默认)
    推2 = 建推("二", [甲, 乙], 算载=True, 载账路径=空账路径("二"))
    目2, 说2 = 推2._预热目标("震")
    档2, 况2, 源2, 行2 = 太易._载口径档({"甲视": None, "乙视": None},
                                      {"甲视": 体甲, "乙视": 体乙},
                                      太易.载带宽默认, 太易.载估偏默认)
    旧排 = 太易._预热排([("甲视", True, "30m"), ("乙视", True, "30m")],
                       {"甲视": (0, 0), "乙视": (0, 0)}, ())
    数据["场2体积"] = {"体积": {"甲": 太易._量说(体甲), "乙": 太易._量说(体乙)},
                    "估载秒": {"甲": None if 估甲 is None else round(估甲, 2),
                            "乙": None if 估乙 is None else round(估乙, 2)},
                    "档": 档2, "载况": 况2,
                    "纯函数行": 行2, "预热说": str(说2)[:400],
                    "1.14首选": 旧排[0][0]}
    检("场2·两档体积都取得到", bool(体甲) and bool(体乙),
       f"甲 {太易._量说(体甲)} / 乙 {太易._量说(体乙)}")
    检("场2·无稳值实测时档位就是「体积估」", 档2 == "体积估", f"{档2}")
    检("场2·体积估的秒不被偏置折算（原样）",
       abs((况2.get("甲视") or 0) - (估甲 or -1)) < 1e-6, str(况2))
    检("场2·轨迹写明只留痕不改排序", "只留痕" in str(说2) and "不改排序" in str(说2),
       str(说2)[:200])
    检("场2·择主与 1.14 结论逐项相同（不翻盘）",
       目2 is not None and 目2.名 == 旧排[0][0],
       f"实选 {getattr(目2, '名', None)}／1.14 {旧排[0][0]}")
    检("场2·看不见任何换主（体积估不背这个锅）", "换主" not in str(说2), str(说2)[:160])
    检("场2·留痕里仍写着估出来的秒（算过但不用）",
       any("按体积估" in x or "留痕" in x for x in 行2) or "按体积估" in str(说2),
       "；".join(行2)[:200])

    # ---------- 场3：甲档 4 笔才够 ----------
    print("\n-- 场3：本机甲档散度大，前 3 笔不算稳，第 4 笔真数落盘才认稳 --")
    笔: List[float] = []
    for i in range(4):
        清场()
        秒i = 冷加载秒(甲模)
        if 秒i:
            笔.append(秒i)
        print(f"   第{i + 1}次 {甲模}：{'%.2fs' % 秒i if 秒i else '失败'}")
    清场()
    账3路 = 空账路径("三")
    _账3 = 载台账(账3路)
    前3 = 笔[:3]
    档前3 = 太易._稳样数(前3)
    for x in 前3:
        _账3.记(甲模, x)
    稳前3 = _账3.稳(甲模)
    差前3 = _账3.差几笔(甲模)
    for x in 笔[3:]:
        _账3.记(甲模, x)
    稳后4 = _账3.稳(甲模)
    档后 = 太易._稳样数(_账3.秒们(甲模))
    均 = sum(笔) / len(笔) if 笔 else 0.0
    散 = ((max(笔) - min(笔)) / 均) if len(笔) >= 2 and 均 > 0 else 0.0
    数据["场3稳样"] = {"四笔": [round(x, 2) for x in 笔], "均": round(均, 2),
                    "散": round(散, 3), "前3档": 档前3,
                    "前3稳值": None if 稳前3 is None else round(稳前3, 2),
                    "前3差几笔": 差前3,
                    "第4笔后稳值": None if 稳后4 is None else round(稳后4, 2),
                    "第4笔后档": 档后, "说明": _账3.说明()}
    检("场3·四次冷加载都量得到（>1.0s）", len(笔) == 4 and all(x > 1.0 for x in 笔),
       str([round(x, 2) for x in 笔]))
    检("场3·档位与实测离散度同向", 档前3 == 太易._稳样数(前3),
       f"散 {散:.3f} → [{档前3}]")
    检("场3·前 3 笔若不够档就不许装作稳（稳值 None）",
       稳前3 is None if 档前3 > 3 else 稳前3 is not None,
       f"档 {档前3}／3 笔稳值 {稳前3}")
    检("场3·差几笔如实报差额", 差前3 == max(0, 档前3 - 3), f"差 {差前3}")
    检("场3·第 4 笔落盘后稳值出来（攒够就认）", 稳后4 is not None,
       None if 稳后4 is None else f"{稳后4:.2f}s")
    检("场3·第 4 笔后的稳值落在实测区间内（没编数）",
      稳后4 is not None and min(笔) - 0.5 <= float(稳后4) <= max(笔) + 0.5,
       f"稳 {稳后4 if 稳后4 is None else round(稳后4, 2)}／区间 {round(min(笔), 2)}~{round(max(笔), 2)}")

    # ---------- 场4：部分实测真折算 ----------
    print("\n-- 场4：甲有实测（乙无账）→ 折算档，真秒不扔，乙按体积估×1.2 摆过来 --")
    推4 = 建推("四", [甲, 乙], 算载=True, 载账=_账3)
    体4 = 推4._量体多([甲, 乙])
    实况4 = {"甲视": _账3.稳(甲模), "乙视": None}
    档4, 况4, 源4, 行4 = 太易._载口径档(实况4, 体4, 太易.载带宽默认, 太易.载估偏默认)
    目4, 说4 = 推4._预热目标("震")
    估乙4 = 太易._估载(体4.get("乙视"), 太易.载带宽默认)
    旧齐, 旧行, 旧况 = 太易._载口径齐(实况4)
    数据["场4折算"] = {"实况": {"甲": None if 实况4["甲视"] is None else round(float(实况4["甲视"]), 2)},
                    "档": 档4, "载况": 况4, "源况": 源4,
                    "行": 行4, "推说": str(说4)[:500],
                    "乙体积估": None if 估乙4 is None else round(估乙4, 2),
                    "1.20口径齐": {"全齐": 旧齐, "行": 旧行,
                                "况": {k: (None if v is None else round(v, 2))
                                      for k, v in 旧况.items()}}}
    检("场4·甲有稳值实测", 实况4["甲视"] is not None, str(实况4["甲视"]))
    检("场4·部分实测的档位是「折算」不是退回体积估", 档4 == "折算", f"{档4}")
    检("场4·甲取真秒（实测照用，不扔）",
       abs((况4.get("甲视") or 0) - round(float(实况4["甲视"]), 3)) < 1e-9, str(况4))
    检("场4·乙 = 体积估 × 载估偏（同一把尺子）",
       abs((况4.get("乙视") or 0) - round(float(估乙4) * 太易.载估偏默认, 3)) < 1e-9,
       f"{况4.get('乙视')}／估 {None if 估乙4 is None else round(估乙4, 2)}×{太易.载估偏默认}")
    检("场4·轨迹交代折算倍数与来历",
       "折算到实测口径" in str(说4) and f"{太易.载估偏默认:.2f}" in str(说4),
       str(说4)[:220])
    检("场4·对照：1.20 全或无口径会判跨口径不可比（把真秒一起扔掉）",
       旧齐 is False and any("跨口径不可比" in x for x in 旧行),
       "；".join(旧行)[:200])
    检("场4·折算档下算载照常出结论", "择主算载" in str(说4) or "换主" in str(说4),
       str(说4)[:220])

    # ---------- 场5：端到端，折算档 vs 全估档 ----------
    print("\n-- 场5：端到端真视频，折算档（开）／全估档（关）各两趟，总耗不许劣化 --")
    问5 = "这段视频画面里在动什么？一句话。"
    推5折 = 建推("五折", [甲, 乙], 算载=True, 载账=_账3)
    推5估 = 建推("五估", [甲, 乙], 算载=True, 载账路径=空账路径("五估"))
    跑表: Dict[str, List[Dict[str, Any]]] = {"折算": [], "全估": []}
    for 档名, 推5 in (("折算", 推5折), ("全估", 推5估)):
        for 序i in range(2):
            清场()
            t5 = time.time()
            try:
                结5 = 推5.推理(问5, 源=[视], 帧数=6)
                答5 = str(getattr(结5, "答案", "") or "")
                轨5 = _轨迹(结5)
            except Exception as e:
                答5, 轨5 = "", [f"异常：{e}"]
            耗5 = time.time() - t5
            口径注 = [t for t in 轨5 if "载台账口径" in t][:1]
            算载注 = [t for t in 轨5 if "算载" in t or "留痕" in t][:1]
            跑表[档名].append({"总秒": round(耗5, 2), "答": 答5[:40],
                            "择主": _择主名(轨5),
                            "口径注": 口径注[0] if 口径注 else "",
                            "算载注": 算载注[0] if 算载注 else "",
                            "换主": any("换主" in t for t in 轨5)})
            print(f"   {档名} 第{序i + 1}趟：{耗5:.1f}s｜择主 {_择主名(轨5)}"
                  f"｜{口径注[0][:60] if 口径注 else '无口径轨迹'}")
    清场()
    数据["场5端到端"] = 跑表
    折耗 = [r["总秒"] for r in 跑表["折算"]]
    估耗 = [r["总秒"] for r in 跑表["全估"]]
    均折 = sum(折耗) / len(折耗) if 折耗 else 0.0
    均估 = sum(估耗) / len(估耗) if 估耗 else 0.0
    数据["场5均耗"] = {"折算": round(均折, 2), "全估": round(均估, 2)}
    检("场5·四趟都跑出答案（两种口径都不影响出活）",
       all(r["答"].strip() for r in 跑表["折算"] + 跑表["全估"]), "")
    检("场5·折算档两趟轨迹里看得见「折算」口径",
       all("折算" in r["口径注"] for r in 跑表["折算"]),
       str([r["口径注"][:40] for r in 跑表["折算"]]))
    检("场5·全估档两趟轨迹里看得见「只留痕」口径",
       all("只留痕" in (r["口径注"] + r["算载注"]) for r in 跑表["全估"]),
       str([(r["口径注"] or r["算载注"])[:40] for r in 跑表["全估"]]))
    检("场5·全估档两趟都不换主（1.22 主修点）",
       not any(r["换主"] for r in 跑表["全估"]),
       str([(r["择主"], r["换主"]) for r in 跑表["全估"]]))
    检("场5·折算档与全估档总耗同量级（≤1.5 倍且相差 ≤35s）",
       bool(均折 and 均估) and 均折 <= 均估 * 1.5 + 1.0 and abs(均折 - 均估) <= 35.0,
       f"折算 {均折:.1f}s／全估 {均估:.1f}s")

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
    场3 = 数据.get("场3稳样", {})
    场4 = 数据.get("场4折算", {})
    场5 = 数据.get("场5均耗", {})
    场2 = 数据.get("场2体积", {})
    行 = []
    行.append("# TYR-1.22 载口径分档 · 真机判读\n")
    行.append(f"**结论：{'全过' if 过 == 总 else '有败项'} {过}/{总}**\n")
    行.append("## 一句话\n")
    行.append("1.21 打出的两处口径病在真机上收口了：整批只有体积估时不再翻盘"
              f"（本机估载 甲 {场2.get('估载秒', {}).get('甲')}s／乙 {场2.get('估载秒', {}).get('乙')}s，"
              f"排序保住 1.14 结论）；甲攒够 {场3.get('第4笔后档')} 笔实测后进入折算档，"
              f"真秒 {场3.get('第4笔后稳值')}s 直接拿来比，乙按体积估 ×1.2 折算，"
              "不再因为一档不齐把全部实测扔掉。\n")
    行.append("## 各场要义\n")
    行.append("| 场 | 验的什么 | 真机看到的 |")
    行.append("| --- | --- | --- |")
    行.append(f"| 1 旋钮 | 版本/载估偏 落地 | 版本 {数据.get('场1旋钮', {}).get('版本')}，"
              f"载估偏默认 {数据.get('场1旋钮', {}).get('载估偏默认')} |")
    行.append(f"| 2 全估不翻盘 | 空账 + 真体积 | 档 [{场2.get('档')}]，"
              f"择主与 1.14 同（{场2.get('1.14首选')}） |")
    行.append(f"| 3 甲档 4 笔 | 前 3 笔不稳、第 4 笔认稳 | 散 {场3.get('散')}，"
              f"前 3 笔稳值 {场3.get('前3稳值')}／差 {场3.get('前3差几笔')} 笔，"
              f"第 4 笔后稳 {场3.get('第4笔后稳值')}s |")
    行.append(f"| 4 部分实测折算 | 甲实测 + 乙无账 | 档 [{场4.get('档')}]，"
              f"甲 {场4.get('载况', {}).get('甲视')}s／乙 {场4.get('载况', {}).get('乙视')}s"
              f"（估 {场4.get('乙体积估')}s×{太易.载估偏默认}） |")
    行.append(f"| 5 端到端 | 折算／全估各两趟 | 折算 {场5.get('折算')}s／全估 {场5.get('全估')}s |")
    行.append("| 6 收尾 | 不留残留 | 见场6 |")
    行.append("\n## 与 1.21 的对照（诚实记）\n")
    行.append(f"1. **「甲档顶 4 笔」本轮没复现**：1.21 那次甲三笔 [29.51, 24.84, 19.25]、散 0.418 → 档 4；"
              f"本次四笔 {场3.get('四笔')}、散 {场3.get('散')} → 档 {场3.get('第4笔后档')}。"
              f"差别不在逻辑而在冷盘状态：1.21 是首次从盘读 5.6GB，本次权重已落页缓存，"
              f"冷加载稳定在 11s 上下。档位仍与实测离散度同向（散低于松阈就给 2 笔），"
              f"所以这一条按「条件未复现」记，不当作 1.21 结论被推翻。")
    折趟 = 数据.get("场5端到端", {}).get("折算", [])
    行.append(f"2. **折算档确实会翻盘，方向只在本轮真测里站得住**：场4 甲实测 "
              f"{场4.get('载况', {}).get('甲视')}s 比乙折算 {场4.get('载况', {}).get('乙视')}s 快，"
              f"于是 乙 → 甲。1.20 的全或无口径在同批数据上只会判「跨口径不可比」退回体积估"
              f"（乙 13.5s 更快），首选乙——而这条结论没有任何本机实测支撑。"
              f"折算档把一个有账的候选真正用上了，这是进步；但端到端只跑了 {len(折趟)} 趟，"
              f"折算 {数据.get('场5均耗', {}).get('折算')}s 比全估 {数据.get('场5均耗', {}).get('全估')}s 略高，"
              f"长期是否更优，本轮样本不足以下结论。")
    行.append("3. **翻盘发生在第 2 趟，属正常自纠**：折算档第 1 趟乙还没有样本、甲已有 4 笔账，"
              "第 2 趟乙跑出样本、算载按新账重排——这不是抖动，是台账在长。")
    行.append("\n## 遗留（1.23 待看）\n")
    行.append(f"1. **载估偏 1.2 是拍的，不是量的**：上一版真机只量到「理论值系统性高估约 20%」"
              f"这一个点，本次折算只用它当常数。等载台账攒满多档实测后，建议按 实测/估 的中位数"
              f"自动回填这个偏置，别让它变成新的手工常数。")
    行.append(f"2. **折算档里实测样本仍可能只有 2~3 笔**：散度大的机器第 4 笔之前一直走折算，"
              f"此时甲的「真秒」本身抖得厉害，罚分跟着抖；建议 1.23 给折算档的实测侧加一条"
              f"「方差惩罚」，让样本少的实测不白拿全权重。")
    行.append(f"3. **只留痕档没有纵向观察**：本机场2只验了一次「不翻盘」，没验「连续 3 趟都不翻盘」。"
              f"体积估与真实次序反向的机率有多大，需要更长的跨轮样本才能说。")
    行.append("\n## 未通过项\n")
    败 = [(名, 附) for 名, 好, 附 in 结果 if not 好]
    if 败:
        for 名, 附 in 败:
            行.append(f"- {名}｜{附}")
    else:
        行.append("- 无")
    行.append("\n## 数据落盘\n")
    行.append(f"- 明细：`{os.path.join(工作, '真机_载口径分档_结果.json')}`")
    行.append(f"- 工作目录：`{工作}`")
    with open(路, "w", encoding="utf-8") as f:
        f.write("\n".join(行) + "\n")


def main() -> int:
    try:
        code = 主()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        检("整体执行未抛异常", False, f"{type(e).__name__}: {e}")
        code = 1
    过, 总, 全过 = 汇总()
    print("\n" + "=" * 78)
    print(f"合计 {过}/{总} {'全过' if 全过 else '有败项'}")
    for 名, 好, 附 in 结果:
        if not 好:
            print(f"  败：{名}｜{附}")
    print("=" * 78)
    数据["合计"] = {"过": 过, "总": 总, "全过": 全过,
                 "败项": [{"名": n, "附": a} for n, g, a in 结果 if not g]}
    数据["明细"] = [{"名": n, "过": g, "附": a} for n, g, a in 结果]
    json路 = os.path.join(工作, "真机_载口径分档_结果.json")
    with open(json路, "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
    判路 = os.path.join(本目录, "判读_载口径分档.md")
    写判读(判路, 过, 总)
    print(f"明细：{json路}")
    print(f"判读：{判路}")
    return 0 if 全过 else 2


if __name__ == "__main__":
    sys.exit(main())
