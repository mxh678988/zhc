# -*- coding: utf-8 -*-
"""TYR-1.10 大核常驻 · 真机验证

不跑桩，全部走真 ollama（127.0.0.1:11434）+ 真模型 qwen2.5vl:7b，验六件事：
  ① keep_alive 在 OpenAI 兼容口（/v1/chat/completions）真被接受——这是本改造的前提，
     若只认 /api/chat，产品侧接线就得改道，必须先钉死
  ② 冷启动 vs 热命中的耗时差（常驻到底省了什么，值不值得占显存）
  ③ 10m 保活真生效，且热态再发 30m 能续命刷新（长文分块场景靠这个不掉档）
  ④ 不传 keep_alive 时回落服务端默认 5m（改造必须不动老行为）
  ⑤ keep_alive=0 立刻卸载，显存能马上还回去（12G 卡跟 ComfyUI 抢显存时的退路）
  ⑥ TYR 接线：--驻留 只落本机后端、轨迹首条声明、真跑一轮后 ps 到期时间对得上

用法：python 真机验证_大核常驻.py
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 太易推理 as T  # noqa: E402

根 = "http://127.0.0.1:11434"
模型 = "qwen2.5vl:7b"
记录: list[tuple[str, bool, str]] = []


def 判(名: str, 条件: bool, 详情: str = "") -> None:
    记录.append((名, bool(条件), str(详情)))
    print(f"{'通过' if 条件 else '失败'} · {名}" + (f"（{详情}）" if 详情 else ""))


def 取(url: str, 超时: float = 15.0) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url), timeout=超时) as r:
        return json.loads(r.read().decode("utf-8"))


def 调(keep=None, 上限: int = 8, 超时: float = 300.0) -> tuple[float, str, str]:
    """走产品同一条 OpenAI 兼容口发一次真请求，返回 (耗时, 正文, 错误)。"""
    体 = {"model": 模型, "stream": False, "max_tokens": 上限, "temperature": 0.0,
          "messages": [{"role": "user", "content": "只回一个字：好"}]}
    if keep is not None:
        体["keep_alive"] = keep
    t0 = time.time()
    req = urllib.request.Request(
        f"{根}/v1/chat/completions",
        data=json.dumps(体, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=超时) as r:
            d = json.loads(r.read().decode("utf-8"))
        文 = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return round(time.time() - t0, 2), 文.strip(), ""
    except Exception as e:  # noqa: BLE001 真机全类型错误都要显性留痕
        return round(time.time() - t0, 2), "", f"{type(e).__name__}: {str(e)[:160]}"


def 载入表() -> list[tuple[str, float | None, int]]:
    """当前已载模型：[（名, 剩余分钟, 显存MB）]。"""
    now = datetime.datetime.now(datetime.timezone.utc)
    果 = []
    for m in (取(f"{根}/api/ps").get("models") or []):
        剩 = None
        try:
            e = datetime.datetime.fromisoformat(str(m.get("expires_at")).replace("Z", "+00:00"))
            剩 = round((e - now).total_seconds() / 60, 2)
        except Exception:  # noqa: BLE001
            pass
        果.append((m.get("name"), 剩, int(m.get("size_vram") or 0) // 1048576))
    return 果


def 等卸载(目标: str, 上限秒: float = 8.0) -> list[tuple[str, float | None, int]]:
    t0 = time.time()
    while time.time() - t0 < 上限秒:
        if not any(名 == 目标 for 名, _, _ in 载入表()):
            break
        time.sleep(0.5)
    return 载入表()


def 找(名: str) -> float | None:
    for n, 剩, _ in 载入表():
        if n == 名:
            return 剩
    return None


# ---------------- ① 环境 + 兼容口认 keep_alive ----------------
print("=" * 60)
版本 = 取(f"{根}/api/version").get("version", "")
判("① ollama 在线", bool(版本), f"version={版本}")
判("① 目标模型在库", 模型 in [m.get("name") for m in
                          (取(f"{根}/api/tags").get("models") or [])], 模型)

调(keep=0)                                   # 先清场：保证下一条是冷启动
等卸载(模型)
判("① 清场成功（ps 无该模型）", 找(模型) is None, str(载入表()))

冷, 冷文, 冷错 = 调(keep="10m")
判("① 兼容口接受 keep_alive（有正文返回）", bool(冷文) and not 冷错, f"文={冷文}")
判("① 冷启动完成", 冷错 == "", f"{冷}s {冷错}")
剩10 = 找(模型)
判("① keep_alive=10m 生效", 剩10 is not None and 8.5 <= 剩10 <= 11.5, f"剩余 {剩10} 分钟")

# ---------------- ② 冷 vs 热 ----------------
热, _, 热错 = 调()
加速 = (冷 - 热) / 冷 if 冷 > 0 else 0.0
判("② 热命中明显快于冷启动", 热错 == "" and 热 < 冷 and 加速 >= 0.5,
   f"冷 {冷}s → 热 {热}s，省 {加速 * 100:.0f}%")

# ---------------- ③ 续命刷新 ----------------
调(keep="30m")
剩30 = 找(模型)
判("③ 热态续命到 30m", 剩30 is not None and 27.5 <= 剩30 <= 31.5, f"剩余 {剩30} 分钟")

# ---------------- ④ 不传 keep_alive 回落默认 ----------------
调(keep=0)
等卸载(模型)
调(keep=None)                                 # 改造前的老行为：body 里没有 keep_alive
剩默 = 找(模型)
判("④ 未指定回落服务端默认 5m", 剩默 is not None and 3.5 <= 剩默 <= 6.5, f"剩余 {剩默} 分钟")

# ---------------- ⑤ 0 即卸 ----------------
调(keep=0)
剩零 = 找(模型)
判("⑤ keep_alive=0 立刻卸载", 剩零 is None, str(载入表()))

# ---------------- ⑥ TYR 接线 ----------------
推 = T.太易推理器(驻留="10m", 允许远程=False)
本机 = [b for b in 推.后端表 if b.本机]
判("⑥ 驻留只落本机后端", 本机 and all(b.驻留 == "10m" for b in 本机)
   and all(not b.驻留 for b in 推.后端表 if not b.本机),
   str({b.名: b.驻留 for b in 推.后端表}))
判("⑥ 请求体带 keep_alive", "keep_alive" in 本机[0].参数(0.3, 64),
   str(本机[0].参数(0.3, 64)))

大核 = next((b for b in 本机 if "大核" in b.名), 本机[0])
真 = T.兼容通道().调用(大核, [{"role": "user", "content": "只回一个字：好"}], 0.0, 8)
判("⑥ 推理器后端真能带上保活发出", 真.成 and 找(模型) is not None,
   f"{真.耗时}s 文={真.文本[:12]} 错={真.错误}")
剩真 = 找(模型)
判("⑥ 真发一次后到期≈10m", 剩真 is not None and 8.5 <= 剩真 <= 11.5, f"剩余 {剩真} 分钟")

端 = 推.推理("为什么天空是蓝的", 源=[])
判("⑥ 端到端推理成功", 端.成, 端.提示 or 端.答案[:20] or "")
判("⑥ 轨迹首条声明驻留", bool(端.轨迹) and "本机驻留=10m" in 端.轨迹[0],
   端.轨迹[0] if 端.轨迹 else "空轨迹")

推零 = T.太易推理器(驻留="0", 允许远程=False)
零后端 = next(b for b in 推零.后端表 if b.本机)
零模 = 零后端.模型
T.兼容通道().调用(零后端, [{"role": "user", "content": "只回一个字：好"}], 0.0, 8)
判("⑥ --驻留 0 用完即卸（接线可关）",
   零模 not in [名 for 名, _, _ in 载入表()],
   f"被卸的是 {零模}；ps={载入表()}")

# ---------------- 汇总 ----------------
总 = len(记录)
过 = sum(1 for _, ok, _ in 记录 if ok)
print("=" * 60)
print(f"判据 {过}/{总} 通过")
结果 = {"版本": T.版本, "ollama": 版本, "模型": 模型,
        "冷启动秒": 冷, "热命中秒": 热, "加速比": round(加速, 3),
        "keep10m剩余": 剩10, "keep30m剩余": 剩30, "默认剩余": 剩默,
        "判据": [{"项": n, "通过": ok, "详情": s} for n, ok, s in 记录]}
路径 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "真机_大核常驻_结果.json")
with open(路径, "w", encoding="utf-8") as f:
    json.dump(结果, f, ensure_ascii=False, indent=2)
print("结果已存", 路径)
raise SystemExit(0 if 过 == 总 else 1)
