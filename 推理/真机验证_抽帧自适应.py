# -*- coding: utf-8 -*-
"""TYR-1.9 震卦抽帧阈值自适应 · 真机验证

不跑桩，全部走真 ffmpeg + 真视频文件，验四件事：
  ① 静态视频不再硬套场景阈（老代码空转，靠运气补帧）
  ② 慢变化视频（持续小幅运动）不被 0.12 饿死——这是老代码最典型的失效面
  ③ 真切换视频仍走场景路，且命中数合理（不因改造误伤老行为）
  ④ 快剪长片：老逻辑把 -frames:v 预算吃在片头，新逻辑覆盖全片（核心改收益）

用法：python 真机验证_抽帧自适应.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 多模态源 as M  # noqa: E402

FF = M._ffmpeg()
工作 = os.path.join(tempfile.gettempdir(), "tyr19_真机")
os.makedirs(工作, exist_ok=True)
记录: list[tuple[str, bool, str]] = []


def 判(名: str, 条件: bool, 详情: str = "") -> None:
    记录.append((名, bool(条件), str(详情)))


def 跑(命: list[str], 超时: int = 180) -> tuple[int, str]:
    r = subprocess.run(命, capture_output=True, timeout=超时)
    return r.returncode, (r.stderr or b"").decode("utf-8", "replace").strip()


# ---------------- 素材 ----------------
def 造静态(path: str) -> None:
    """纯灰 6 秒：整片零变化。"""
    跑([FF, "-v", "error", "-y", "-f", "lavfi",
        "-i", "color=c=gray:s=320x240:r=25:d=6", "-pix_fmt", "yuv420p", path])


def 造慢变(path: str) -> None:
    """testsrc2 持续小幅变化：峰值常 0.05~0.08，老阈 0.12 抽不到帧。"""
    跑([FF, "-v", "error", "-y", "-f", "lavfi",
        "-i", "testsrc2=s=320x240:r=25:d=6", "-pix_fmt", "yuv420p", path])


def 造切换(path: str) -> None:
    """四段纯色各 1.5s：明确 3 个切换点。"""
    跑([FF, "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=red:s=320x240:r=25:d=1.5",
        "-f", "lavfi", "-i", "color=c=green:s=320x240:r=25:d=1.5",
        "-f", "lavfi", "-i", "color=c=blue:s=320x240:r=25:d=1.5",
        "-f", "lavfi", "-i", "color=c=white:s=320x240:r=25:d=1.5",
        "-filter_complex", "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0",
        "-pix_fmt", "yuv420p", path])


def 造快剪(path: str) -> None:
    """30 段 0.2s（共 6s），每段色相 +12°、明度递增：既保色相分散，也让灰度各不同。"""
    from PIL import Image
    from PIL import ImageDraw
    目 = os.path.join(工作, "快剪帧")
    os.makedirs(目, exist_ok=True)
    行表 = []
    for i in range(30):
        h = i * 12.0
        v = 0.40 + 0.60 * (i / 29.0)
        图 = Image.new("HSV", (320, 240), (int(h / 2), 255, int(v * 255)))
        图 = 图.convert("RGB")
        d = ImageDraw.Draw(图)
        d.rectangle([4, 4, 40, 40], fill=(255, 255, 255) if i % 2 else (0, 0, 0))
        f = os.path.join(目, f"{i:03d}.png")
        图.save(f)
        行表.append(f"file '{f}'")
        行表.append("duration 0.2")
    列 = os.path.join(目, "list.txt")
    with open(列, "w", encoding="utf-8") as fh:
        fh.write("\n".join(行表) + f"\nfile '{行表[-2][6:-1]}'\n")
    跑([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", 列,
        "-r", "25", "-pix_fmt", "yuv420p", path])


def 色相(path: str) -> tuple[float, float]:
    """取图中心区域平均色的 (色相°, 明度)。"""
    from PIL import Image
    im = Image.open(path).convert("RGB").resize((32, 24))
    raw = im.tobytes()
    总 = len(raw) // 3
    r = sum(raw[0::3]) / 总
    g = sum(raw[1::3]) / 总
    b = sum(raw[2::3]) / 总
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        h = 0.0
    elif mx == r:
        h = (60 * ((g - b) / (mx - mn))) % 360
    elif mx == g:
        h = 60 * ((b - r) / (mx - mn)) + 120
    else:
        h = 60 * ((r - g) / (mx - mn)) + 240
    return h, mx / 255.0


def 环形跨度(hs: list[float]) -> float:
    """一组色相在 0~360 环上的最小覆盖弧长；越大说明取到的颜色越分散。"""
    if not hs:
        return 0.0
    s = sorted(set(round(x, 1) for x in hs))
    if len(s) == 1:
        return 0.0
    最大间隙 = 0.0
    for i in range(len(s)):
        间 = (s[(i + 1) % len(s)] - s[i]) % 360
        if 间 > 最大间隙:
            最大间隙 = 间
    return 360.0 - 最大间隙


# ---------------- 主流程 ----------------
静 = os.path.join(工作, "still.mp4")
慢 = os.path.join(工作, "motion.mp4")
切 = os.path.join(工作, "cut.mp4")
快 = os.path.join(工作, "fastcut.mp4")
for f, 造 in [(静, 造静态), (慢, 造慢变), (切, 造切换), (快, 造快剪)]:
    if not os.path.isfile(f) or os.path.getsize(f) < 1024:
        造(f)
print(f"素材就绪：{工作}")

# 判据 1-3：探测本身准不准
for 名, f, 期望 in [("静态", 静, "低"), ("慢变", 慢, "低"), ("切换", 切, "高")]:
    分 = M._场景分(f)
    峰 = max(分) if 分 else 0.0
    判(f"{名}：探测有采样点", len(分) >= 2, f"{len(分)} 点")
    if 期望 == "低":
        判(f"{名}：峰值低于场景阈（证明老 0.12 会失效）", 峰 < M.场景阈, f"峰={峰:.3f}")
    else:
        判(f"{名}：峰值高于场景阈", 峰 >= M.场景阈, f"峰={峰:.3f}")

# 判据 4-6：静态
帧1, 轨1 = M.抽帧(静, 上限=6)
判("静态：走均匀路", any("均匀" in x or "无变化" in x for x in 轨1), 轨1[0])
判("静态：有帧可交", len(帧1) >= 1, f"{len(帧1)} 帧")
判("静态：轨迹交代感知去重", any("去重" in x or "最终" in x for x in 轨1), " / ".join(轨1[-2:]))

# 判据 7-9：慢变
帧2, 轨2 = M.抽帧(慢, 上限=6)
判("慢变：不硬套场景阈，改均匀", any("均匀" in x for x in 轨2), 轨2[0])
判("慢变：帧数补到上限附近", len(帧2) >= 3, f"{len(帧2)} 帧")
判("慢变：轨迹写明峰值与判定依据", any("峰值" in x for x in 轨2), 轨2[0])

# 判据 10-11：切换
帧3, 轨3 = M.抽帧(切, 上限=6)
判("切换：仍走场景路", any("场景抽帧" in x for x in 轨3), " / ".join(x for x in 轨3 if "场景" in x))
# 判据重定（TYR-1.45 回归时发现）：场景帧不足时多模态源会走「补足档」按时间补齐缺口，
# 四段切换片场景命中 3~4 帧后仍会补到上限附近（实测 6 帧），老的 2~4 帧判据是补足档之前的口径。
# 改钉语义：帧数不超上限 + 四段内容各有代表（色相覆盖），比数帧更能验"抽到的是切换点"。
hs3 = [色相(x)[0] for x in 帧3]
覆盖3 = len({round(h / 30.0) for h in hs3})
判("切换：帧数不超上限（补足只补缺口）", 1 <= len(帧3) <= 6, f"{len(帧3)} 帧 / 上限 6")
判("切换：四段内容都有代表（色相覆盖≥3 档）", 覆盖3 >= 3,
  f"覆盖{覆盖3}档 色相={[round(h) for h in hs3]} 轨={' / '.join(轨3)}")

# 判据 12-14：快剪覆盖度（本轮核心收益）
帧4, 轨4 = M.抽帧(快, 上限=6)
hs = [色相(x)[0] for x in 帧4]
跨新 = 环形跨度(hs)
判("快剪：命中数超过上限（说明有缓冲）", any("命中" in x and "帧" in x for x in 轨4), " / ".join(轨4))
判("快剪：帧数不超上限", len(帧4) <= 6, f"{len(帧4)} 帧")
判("快剪：取帧覆盖全片（色相跨度≥180°）", 跨新 >= 180.0, f"跨={跨新:.1f}° 色相={[round(h) for h in hs]}")

# 老逻辑对照：-frames:v 6 直接取 → 只吃片头
旧目 = os.path.join(工作, "旧逻辑")
os.makedirs(旧目, exist_ok=True)
跑([FF, "-v", "error", "-y", "-i", 快, "-vf",
    "select='gt(scene,0.12)',scale='min(1024,iw)':-2,format=yuvj420p",
    "-frames:v", "6", "-q:v", "3", os.path.join(旧目, "scene_%03d.jpg")])
旧帧 = sorted(os.path.join(旧目, f) for f in os.listdir(旧目) if f.endswith(".jpg"))
hs旧 = [色相(x)[0] for x in 旧帧]
跨旧 = 环形跨度(hs旧)
判("老逻辑对照：确实只吃到片头（色相跨度窄）", 跨旧 < 跨新, f"旧={跨旧:.1f}° vs 新={跨新:.1f}°")
判("老逻辑对照：同为上限帧数时覆盖明显更差", 跨新 - 跨旧 >= 60.0,
   f"差 {跨新 - 跨旧:.1f}°（旧{len(旧帧)}帧/新{len(帧4)}帧）")

# ---------------- 汇总 ----------------
过 = sum(1 for _, ok, _ in 记录 if ok)
for 名, ok, 详情 in 记录:
    print(f"[{'过' if ok else '败'}] {名}" + (f" —— {详情}" if 详情 else ""))
print(f"\n[真机] {过}/{len(记录)} 项通过")
print("轨迹样例：")
for line in (轨1, 轨2, 轨3, 轨4):
    print("  " + " | ".join(line))
sys.exit(0 if 过 == len(记录) else 1)
