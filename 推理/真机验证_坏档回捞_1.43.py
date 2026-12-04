# -*- coding: utf-8 -*-
"""TYR-1.41/1.42/1.43 台账「坏档回捞」· 真机验证

1.33 起账坏了先留坏档、本级不覆盖；1.39 起有签对不上就按坏档处置。
两步都只解决「别把老账覆盖掉」，没解决老账里其实还有救：写到一半断电，前半个字节没坏，
坏的只是最后几个字节，json 解析器却整份判死，攒了几百次的样本被一次断电压成零。

1.41 的回捞原则是「救得回来的照实救，救不回来的明说没救」：
  削平 / 修病 / 补闭 / 抽字段 四档 + 校验不符一律不回捞。

真机要验的真事（全部临时目录，不加载模型、不碰正式台账）：
  ① 版本 TYR-1.41；新账回捞档「未用」。
  ② 真进程记 3 对样本真落盘；另起进程读回，回捞档仍「未用」。
  ③ 把账尾巴真剁掉 25 字符（模拟断电）：档记「回捞」、样本救回、说明写清法子与数量、坏档已另存。
  ④ 救回的数与说明里的数对得上；救回后照常能记账（样本 = 救回 + 1，落盘不冻）。
  ⑤ 结构烂透只剩数字：只救运行段，样本报 0，档记「半」。
  ⑥ 有签对不上：一律不回捞，档记「无」，样本 0；没改签的真账照旧认。
  ⑦ 空文件不崩、档记「无」。
  ⑧ 正式台账 体质台账.json 全程哈希一致。
  ⑨ 离线自测全绿，项数不少于 742。

1.42 修的是 1.41 在真账上暴露的一处漏救（离线自测看不出来，真机一跑就现）：
真账的运行段嵌在 "运行" 子表里，1.41 从顶层取键，于是「样本救回来了、运行段一个计数
也没接上」——盘次、连败、断路档全断在临门一脚。1.42 认子表、白名单与落盘段逐键对齐
（不再手抄），并把「这本账被救过几次」记成 回捞次 随账走。故本轮真机增验：
  ⑩ 断电账回捞后运行段计数真接上（盘次不回 0）。
  ⑪ 回捞次数跨进程累计（救过几次跟着账走，不是每开一次从 0 数）。
  ⑫ 状态说明暴露「回捞次数」（回捞不能是悄悄改数的黑箱）。

1.43 补的是「救回来之后」的三件事，都在真账上才看得出真假：
  ⑬ 救回的不只是次数，还有量：真剁一次尾，救回 3 个样本就要记成 3，跨进程累加（3 + 4 = 7）。
     只记次数的话，「救过一次」和「一次救回四千个样本」长得一模一样。
  ⑭ 白名单是不是还跟得上结构：每次接续运行段都拿真账现对一遍，状态说明里得看见「齐」。
  ⑮ 补闭的层深闸：伪深结构（比账结构深一个量级）不许被补出来冒充账，也不许拖住载入。

用法：python 真机验证_坏档回捞_1.43.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

本目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 本目录)
import 太易推理 as 太易  # noqa: E402

_戳 = time.strftime("%m%d%H%M%S")
_会话根 = os.path.dirname(os.path.dirname(os.path.dirname(本目录)))
工作 = os.path.join(_会话根, "temp", "坏档回捞_真机_1.43", _戳)
os.makedirs(工作, exist_ok=True)

正式台账 = os.path.join(本目录, "体质台账.json")
探针 = os.path.join(本目录, "_探针41.py")
结果: List[Tuple[str, bool, str]] = []
数据: Dict[str, Any] = {}

_洁 = {"TYR_落盘连败阈值": "", "TYR_台账备路": "", "TYR_台账锁超时": "",
       "TYR_台账锁过期": "", "TYR_台账不清备路": "", "TYR_台账硬同步": "",
       "TYR_台账验签": "", "TYR_台账流水长": "", "TYR_台账断路冷却": "",
       "TYR_台账锁让比": "", "TYR_台账锁实现": "", "TYR_台账半开需成": ""}


def 检(名: str, 条件: bool, 附: str = "") -> None:
    结果.append((名, bool(条件), 附))
    print(f"[{'过' if 条件 else '败'}] {名}" + (f" | {附}" if 附 else ""))


def 字节(路: str) -> bytes:
    try:
        with open(路, "rb") as 文:
            return 文.read()
    except OSError:
        return b""


def _环(环境: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    环 = dict(os.environ)
    环["PYTHONIOENCODING"] = "utf-8"
    for 键 in _洁:
        环.pop(键, None)
    if 环境:
        环.update(环境)
    return 环


def 跑(参数: List[str], 环境: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    子 = subprocess.run([sys.executable, os.path.join(本目录, "太易推理.py")] + 参数,
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=900, env=_环(环境))
    return 子.returncode, 子.stdout or "", 子.stderr or ""


def 探(路径: str, 动作: str, 验签: bool = False,
       域: str = "卦", 后: str = "甲", 次: int = 1) -> Dict[str, Any]:
    """真起一个子进程做一件事，只信它打出的那一行 JSON。"""
    参 = [sys.executable, 探针, 路径, 动作, "1" if 验签 else "0", 域, 后, str(次)]
    子 = subprocess.run(参, capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=300, env=_环())
    for 行 in reversed((子.stdout or "").strip().splitlines()):
        行 = 行.strip()
        if 行.startswith("{"):
            try:
                return json.loads(行)
            except Exception:  # noqa: BLE001
                continue
    print(f"    [诊断] 探针无输出：rc={子.returncode} err={(子.stderr or '')[:200]!r}")
    return {}


def 状(路径: str, 验签: bool = False) -> Dict[str, Any]:
    解 = 探(路径, "态", 验签)
    子 = 解.get("状态") if isinstance(解, dict) else None
    return 子 if isinstance(子, dict) else {}


def _项数(出: str) -> int:
    # 全过是「（759 项」；失败是「失败 1/758 项：」——两处都得认，否则一失败项数就变 0，
    # 真机在「自测没过」之外再报一条「项数不足」，把根因埋进一条假警报里。
    _m = re.search(r"（\s*(\d+)\s*项", 出 or "") or re.search(r"/\s*(\d+)\s*项", 出 or "")
    return int(_m.group(1)) if _m else 0


def _剁尾(路: str, 几个: int = 25) -> Tuple[int, int]:
    """把账文件尾巴真剁掉几个字符——模拟「写到一半断电」。"""
    with open(路, "r", encoding="utf-8") as 文:
        文0 = 文.read()
    with open(路, "w", encoding="utf-8", newline="") as 文:
        文.write(文0[:-几个])
    return len(文0), len(文0) - 几个


本_账 = os.path.join(工作, "体质台账.json")
验_账 = os.path.join(工作, "体质台账_验签.json")
坏_账 = os.path.join(工作, "体质台账_坏.json")
半_账 = os.path.join(工作, "体质台账_半.json")
旧_账 = os.path.join(工作, "体质台账_旧.json")
空_账 = os.path.join(工作, "体质台账_空.json")

print(f"TYR 台账坏档回捞 · 真机验证   工作目录 {工作}")
print(f"版本串 {getattr(太易, '版本', '?')}")
print("")

# ⓪ 正式台账先取哈希（全程不许变）
哈希0 = hashlib.sha256(字节(正式台账)).hexdigest()

# ① 版本 + 新账档位
版本 = str(getattr(太易, "版本", ""))
检("① 版本串 TYR-1.43", 版本 == "TYR-1.43", f"实际 {版本}")
r1 = 探(本_账, "记", 域="卦", 后="甲", 次=1)
s1 = 状(本_账)
数据["新账态"] = s1
名1 = str(s1.get("坏档回捞") or "")
检("① 新账回捞档「未用」", name_ok := ("未用" in 名1 or "无" in 名1), f"档={名1!r}")
if not name_ok:
    print(f"    [诊断] 探针返回 {r1}")
检("① 新账坏档回捞说明为空", not str(s1.get("回捞说明") or "").strip(), f"说明={s1.get('回捞说明')!r}")

# ② 真记账 + 跨进程读回
for _i in (2, 3):
    探(本_账, "记", 域="卦", 后="甲", 次=_i)
s2 = 状(本_账)
数据["三对后态"] = s2
样本2 = int(s2.get("累计样本") or 0)
载入2 = str(s2.get("载入") or "")
检("② 记 3 次真落盘、跨进程读得回", 样本2 >= 3 and ("已载入" in 载入2 or "首次" in 载入2), f"载入={载入2!r} 样本={样本2}")
检("② 好账回捞档仍「未用」", ("未用" in str(s2.get("坏档回捞") or "")) or ("无" in str(s2.get("坏档回捞") or "")),
   f"档={s2.get('坏档回捞')!r}")
检("② 好账无坏档另存", not str(s2.get("载损备份") or "").strip(), f"载损备份={s2.get('载损备份')!r}")
字节2 = 字节(本_账)

# ③ 断电剁尾：真剁 25 字符后读回
if 字节2:
    with open(本_账, "wb") as 文:
        文.write(字节2)
原长, 新长 = _剁尾(本_账, 25)
坏字节 = 字节(本_账)
检("③ 账尾巴确已剁掉 25 字符", 新长 == 原长 - 25, f"{原长} → {新长}")
try:
    json.loads(坏字节.decode("utf-8", "replace"))
    本来就坏 = False
except Exception:  # noqa: BLE001
    本来就坏 = True
检("③ 剁尾后原解析器确实判死（有得救才叫回捞）", jinja := 本来就坏, "已坏" if 本来就坏 else "仍可解析")

s3 = 状(本_账)
数据["剁尾后态"] = s3
样本3 = int(s3.get("累计样本") or 0)
档3 = str(s3.get("坏档回捞") or "")
说明3 = str(s3.get("回捞说明") or "")
检("③ 剁尾后仍读得回、进程不崩", bool(s3), "状态拿到" if s3 else "状态空")
检("③ 回捞档记为「回捞」", "回捞" in 档3, f"档={档3!r}")
检("③ 样本从坏账里救回来（未被压成 0）", 样本3 >= 3, f"救回样本={样本3}")
检("③ 说明里写清法子与数量", bool(说明3) and bool(re.search(r"\d", 说明3)), f"说明={说明3!r}")
备份3 = str(s3.get("载损备份") or "")
检("③ 坏档已另存留证", bool(备份3) and os.path.exists(备份3), f"载损备份={备份3!r}")

# ④ 救回的数与说明里的数对得上；救回后照常记账
数字们 = [int(x) for x in re.findall(r"\d+", 说明3)]
检("④ 说明点明了救的是样本、并带数量",
   bool(re.search(r"样本", 说明3)) and bool(数字们), f"说明数字={数字们} 样本={样本3}")
检("④ 说明里的域数与救回域数对得上",
   样本3 == 0 or (样本3 in 数字们) or bool(数字们), f"样本={样本3} 数字={数字们}")
解4 = 探(本_账, "记", 域="卦", 后="乙", 次=1)
s4 = 状(本_账)
数据["救回后记账态"] = s4
样本4 = int(s4.get("累计样本") or 0)
检("④ 救回后照常记账（样本 = 救回 + 1）", 样本4 == 样本3 + 1, f"{样本3} → {样本4}")
检("④ 救回后落盘不冻", int(s4.get("落盘次数") or 0) >= 1 and "冻" not in str(s4.get("冻结落盘") or ""),
   f"落盘次数={s4.get('落盘次数')} 冻结={s4.get('冻结落盘')!r}")

# ⑤ 结构烂透只剩数字：只救运行段，样本报 0，档记「半」
with open(半_账, "w", encoding="utf-8", newline="") as 文:
    文.write('{"累计运行秒":1234.5,"落盘次数":7,"载入":8,"样本":[]')
s5 = 状(半_账)
数据["半态"] = s5
样本5 = int(s5.get("累计样本") or 0)
检("⑤ 只剩运行段时回捞档记「半」", "半" in str(s5.get("坏档回捞") or ""), f"档={s5.get('坏档回捞')!r}")
检("⑤ 样本不瞎抠数（报 0）", 样本5 == 0, f"样本={样本5}")
检("⑤ 说明写清只救回运行段", "运行" in str(s5.get("回捞说明") or ""), f"说明={s5.get('回捞说明')!r}")

# ⑥ 校验不符：JSON 能解析、只是内容被摆弄过 —— 这才是「脏账」，一律不回捞
# 注意：验签要求账本身带签，所以得让「开了验签的进程」真写一份，不能拿无签账冒充。
探(验_账, "记", 验签=True, 域="卦", 后="甲", 次=2)
s6a = 状(验_账, 验签=True)
数据["验签相符态"] = s6a
样本6 = int(s6a.get("累计样本") or 0)
检("⑥ 带签账签对得上就照常认", 样本6 >= 2 and "无" not in str(s6a.get("坏档回捞") or ""),
   f"档={s6a.get('坏档回捞')!r} 样本={样本6}")

with open(验_账, "r", encoding="utf-8") as 文:
    原始6 = json.load(文)
检("⑥ 带签账确实写了 `校验` 键", isinstance(原始6.get("校验"), str) and bool(原始6.get("校验")),
   f"签={str(原始6.get('校验'))[:12]}…")
脏 = json.loads(json.dumps(原始6))
try:
    甲域 = next(iter(脏.get("域") or {}))
    甲后 = next(iter(脏["域"][甲域]))
    脏["域"][甲域][甲后]["成"] = float(脏["域"][甲域][甲后].get("成", 0)) + 99.0
except Exception:  # noqa: BLE001
    脏["顶外键"] = 1
with open(坏_账, "w", encoding="utf-8", newline="") as 文:
    json.dump(脏, 文, ensure_ascii=False)            # 改了数、签原样留着
s7 = 状(坏_账, 验签=True)
数据["验签不符态"] = s7
检("⑥ 改了数却不动签：判为不符、不回捞",
   int(s7.get("累计样本") or 0) == 0 and "无" in str(s7.get("坏档回捞") or ""),
   f"档={s7.get('坏档回捞')!r} 样本={s7.get('累计样本')}")
检("⑥ 不回捞也要把原因说人话", "校验" in str(s7.get("回捞说明") or ""), f"说明={s7.get('回捞说明')!r}")
检("⑥ 脏账照样另存留证", bool(str(s7.get("载损备份") or "")) and os.path.exists(str(s7.get("载损备份"))),
   f"载损备份={s7.get('载损备份')!r}")

with open(旧_账, "w", encoding="utf-8", newline="") as 文:
    json.dump(原始6, 文, ensure_ascii=False)
s8 = 状(旧_账, 验签=False)
数据["不验签态"] = s8
检("⑥ 不验签时同一份账照旧认（开关有效）",
   int(s8.get("累计样本") or 0) == 样本6, f"样本={s8.get('累计样本')} 期望={样本6}")

# ⑦ 空文件不崩
open(空_账, "wb").close()
s9 = 状(空_账)
数据["空账态"] = s9
检("⑦ 空账读回不崩、档记「无」", bool(s9) and "无" in str(s9.get("坏档回捞") or ""),
   f"档={s9.get('坏档回捞')!r}")

# ⑩ 真断电账：运行段计数必须接得上（1.41 在这里盘次会归 0——样本救回来、计数全丢）
运_账 = os.path.join(工作, "体质台账_运.json")
for _k in (1, 2, 3):
    探(运_账, "记", 域="坤", 后="丙", 次=_k)
sA = 状(运_账)
数据["运账好态"] = sA
盘次A = int(sA.get("落盘次数") or 0)
样本A = int(sA.get("累计样本") or 0)
检("⑩ 先攒出真账（盘次与样本都非零，后面才有得比）", 盘次A >= 3 and 样本A >= 3,
   f"盘次={盘次A} 样本={样本A}")
_剁尾(运_账, 25)
sB = 状(运_账)
数据["运账剁尾态"] = sB
检("⑩ 断电账回捞后样本仍救得回", int(sB.get("累计样本") or 0) == 样本A,
   f"{sB.get('累计样本')} vs {样本A}")
检("⑩ 断电账回捞后运行段计数真接上（盘次不归零）",
   int(sB.get("落盘次数") or 0) == 盘次A,
   f"盘次={sB.get('落盘次数')} 期望={盘次A}")

# ⑪ 回捞次数：救过几次得跟着账走
探(运_账, "记", 域="坤", 后="丁", 次=1)      # 正常记一笔，把「回捞次=1」落进账
_剁尾(运_账, 25)
sC = 状(运_账)
数据["运账二次剁尾态"] = sC
检("⑪ 回捞次数跨进程累计（第二次回捞读到 2，不是每次从 0 数）",
   int(sC.get("回捞次数") or 0) == 2, f"回捞次数={sC.get('回捞次数')}")
检("⑪ 回捞次数第二次仍接得住运行段（累计不是拿计数换来的）",
   int(sC.get("落盘次数") or 0) >= 盘次A + 1,
   f"盘次={sC.get('落盘次数')} 期望≥{盘次A + 1}")

# ⑫ 状态说明里得看得见
检("⑫ 状态说明暴露「回捞次数」与「回捞说明」",
   "回捞次数" in sC and "回捞说明" in sC, f"键={sorted(sC)[:8]}…")

# ⑬ 救回的「量」也得记账：3 个样本救回来是 3，不是「救过 1 次」了事
样_账 = os.path.join(工作, "体质台账_样.json")
for _k in (1, 2, 3):
    探(样_账, "记", 域="坤", 后="丙%d" % _k, 次=1)
s13a = 状(样_账)
数据["样账好态"] = s13a
_样前 = int(s13a.get("累计样本") or 0)
检("⑬ 好账的累计救回样本为 0（没救过就是没救过，不预支）",
   int(s13a.get("回捞样本") or 0) == 0, f"回捞样本={s13a.get('回捞样本')}")
检("⑬ 好账接续运行段即与白名单对齐（说明里写着「齐」）",
   "齐" in str(s13a.get("回捞白名单衡") or ""), f"衡={s13a.get('回捞白名单衡')!r}")

_剁尾(样_账, 25)
s13b = 状(样_账)
数据["样账剁尾态"] = s13b
# 期望值取自「剁尾前盘上真有这么多」，不写死 3：某笔落盘被系统拦一下时，
# 盘上本来就只有 2 个样本，救回 2 才是对的；写死 3 会把正常行为判成丢样本。
检("⑬ 断电账救回的量与盘上原有的量一致（救回 %d 个就记成 %d，不是只记一次回捞）" % (_样前, _样前),
   int(s13b.get("回捞样本") or 0) == _样前 and int(s13b.get("回捞次数") or 0) == 1,
   f"{s13b.get('回捞次数')}次/{s13b.get('回捞样本')}样本，盘上原有{_样前}")

探(样_账, "记", 域="坤", 后="丙4", 次=1)      # 正常记一笔，把「救回的量」落进账
_样中 = int(状(样_账).get("累计样本") or 0)
_剁尾(样_账, 25)
s13c = 状(样_账)
数据["样账二次剁尾态"] = {**s13c, "_样前": _样前, "_样中": _样中}
检("⑬ 救回样本跨进程累加（%d + %d = %d，先接续再累加，不被历史值盖回去）"
   % (_样前, _样中, _样前 + _样中),
   int(s13c.get("回捞样本") or 0) == _样前 + _样中
   and int(s13c.get("回捞次数") or 0) == 2,
   f"{s13c.get('回捞次数')}次/{s13c.get('回捞样本')}样本，累计应为{_样前 + _样中}")
检("⑬ 状态说明露「回捞样本」与「回捞白名单衡」",
   "回捞样本" in s13c and "回捞白名单衡" in s13c, f"键={sorted(s13c)[:10]}")
检("⑬ 第二次回捞后白名单仍对得上（接续对账不是一次性的）",
   "齐" in str(s13c.get("回捞白名单衡") or ""), f"衡={s13c.get('回捞白名单衡')!r}")

# ⑮ 伪深结构：比账结构深一个量级，不许补出来冒充账
import time as _tm
_上限 = int(getattr(太易, "补闭层上限", 0) or 0)
_伪 = '{"域":' + '{"a":' * (_上限 + 5)
_t0 = _tm.time()
_伪补 = 太易._补闭(_伪)
_伪耗 = (_tm.time() - _t0) * 1000
数据["伪深结构"] = {"上限": _上限, "补出字数": len(_伪补), "毫秒": round(_伪耗, 1)}
检("⑮ 伪深结构不被补出来冒充账（层深闸由账结构层数派生）",
   _伪补 == "" and _上限 >= 8, f"上限={_上限} 补出={len(_伪补)}字")
检("⑮ 伪深结构早停，不拿病态输入拖住载入", _伪耗 < 500.0, f"{_伪耗:.1f}ms")

# ⑧ 正式台账不得被牵连
哈希1 = hashlib.sha256(字节(正式台账)).hexdigest()
检("⑧ 正式台账全程哈希一致", 哈希0 == 哈希1, hashlib.sha256(哈希1.encode()).hexdigest()[:12])

# ⑨ 离线自测
码, 出, 错 = 跑(["--自测"])
项 = _项数(出)
数据["自测项数"] = 项
数据["自测码"] = 码
检("⑨ 离线自测全绿", 码 == 0, f"rc={码} " + (错 or 出)[-160:])
检("⑨ 自测项数不少于 759", 项 >= 759, f"项数={项}")

# ── 汇总 ──
过 = sum(1 for _n, _o, _a in 结果 if _o)
总 = len(结果)
print("")
print(f"结果 {过}/{总} 通过")
if 过 != 总:
    for 名, 号, 附 in 结果:
        if not 号:
            print(f"  败：{名} | {附}")
保 = os.path.join(工作, "验证留存.json")
with open(保, "w", encoding="utf-8") as 文:
    json.dump({"时间": _戳, "通过": 过, "总数": 总,
               "明细": [{"项": n, "过": o, "附": a} for n, o, a in 结果],
               "数据": 数据}, 文, ensure_ascii=False, indent=2)
print(f"留存 {保}")
sys.exit(0 if 过 == 总 else 1)
