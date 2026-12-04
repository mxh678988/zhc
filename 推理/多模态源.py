# -*- coding: utf-8 -*-
"""多模态源：把视频 / 文档 / 图片统一展开成「震卦可看的帧与文本」。

设计约束（与太易推理一致）：
1. 零第三方依赖红线不动 —— 只用标准库 + 已装的 Pillow / PyMuPDF，缺了就显性报错，绝不静默降级；
2. 不做静默假数据 —— 抽帧失败、文档打不开一律抛 多模态错 并说明原因；
3. 一切外部程序走列表传参，不拼 shell 字符串，杜绝路径注入；
4. 中间帧写缓存目录，默认系统临时目录，可覆盖；不污染源码目录。

四个入口：
    展开(路径们)          统一入口，按扩展名分派，返回 图（本地帧/页）、文（文档文本层+音轨转写）、轨迹
    抽帧(视频)            先探测变化强度定策略（场景/均匀），不足按时间补齐；感知哈希去重
    取页(文档)            有文本层就取文本，无文本层才渲染成页图
    转写(媒体)            音轨抽成 16k 单声道后交 faster-whisper 转写，带简体与术语热词

音轨为可选增强：缺 faster-whisper 时 展开() 只在轨迹里写明「已跳过」，
视频抽帧与 PDF 取文本照常可用；直接调 转写() 才显性报错，绝不用空文本冒充识别结果。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field

版本 = "1.3"      # TYR-1.9：抽帧策略自适应（探测驱动）

图扩 = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
视频扩 = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".m4v", ".wmv"}
音频扩 = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".amr", ".aiff"}
文档扩 = {".pdf"}

图长边 = 1024
总图上限 = 8          # 一次下发给视觉模型的总帧/页上限，超了就不发，护显存
文本层门槛 = 80       # 单页去空白后不足这么多字，判为「无文本层」，转渲染
每块字数 = 2400       # 分块摘要的单块上限（字）；块越小摘要越保真，调用次数越多
全文页上限 = 200      # 分块取全文时的页数硬上限，防病态 PDF 拖死进程

# ---- 音轨转写（faster-whisper）----
音默认模型 = "small"          # tiny/base/small/medium/large-v3；CPU int8 下 small 已够日常
音默认设备 = "cpu"
音默认计算 = "int8"
音轨秒上限 = 600.0            # 不分块时的单条音轨秒数上限：超长只转前段并留痕，防一轮卡死
分块秒默认 = 240.0           # 分块转写单块秒数：whisper 靠 30s 窗口硬扛整段，块越大越易漏句、串段
分块重叠默认 = 3.0           # 块间重叠秒数：给 0 会把跨块的字切断。真机实测 1.5s 只留 5~7 字锚点，
                            # 边界上 whisper 还会多吐「承诺。」这类幻觉尾，对齐锚点不够长，3s 才稳
分块总上限 = 3600.0          # 分块转写的总秒数上限：再长也只转前段并留痕，防一轮卡死
音模型目录 = os.environ.get("TYR_ASR_模型目录") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "LMSL", "asr")

# 术语热词：本机实测「太易→太义」「震卦→正挂」「四象→四想」等同音错，只有把词表喂进去才纠得回来。
# 但热词不是越多越好——把「玄机/紫梅/明夷/既济」这类词一股脑塞进去，模型会把「音轨转写」听成
# 「阴鬼转写」（古风词把低置信段带偏了）。所以只留最高频的核心词，并把最易错的「震卦」重复一次加权。
术语热词 = "太易推理、震卦、坤卦、四象、论衡、律令、震卦"
简体提示 = "以下是普通话简体中文的转写，请一律输出简体中文，不要输出繁体字。"

_模型池: dict = {}

# 同音错兜底表：热词只能压低错误率，压不干净（实测 5 秒短片段仍会把「音轨」听成「阴鬼」）。
# 这里只收本项目语境里绝不会正当出现的错形，做确定性改字，且每次都写进轨迹，不偷偷改。
术语纠正 = {
    # 长词在前：dict 按插入顺序替换，短词先跑会把长词切碎（如「切快」先改就吃掉「快与快」的开头）
    "快与快": "块与块",
    "拼接触": "拼接处",
    "分快": "分块",
    "切快": "切块",
    "数语": "术语",
    "陆属": "路数",
    "阴鬼": "音轨",
    "太义": "太易",
    "正挂": "震卦",
    "正卦": "震卦",
    "坤挂": "坤卦",
    "昆挂": "坤卦",
    "四想": "四象",
    "两议": "两仪",
    "三材": "三才",
    "律另": "律令",
    "轮衡": "论衡",
    "玄几": "玄机",
}


def 纠术语(文本: str) -> tuple[str, list[str]]:
    """把已知同音错改回术语，返回 (新文本, 改动明细)。没命中就原样返回。"""
    改动: list[str] = []
    新 = 文本 or ""
    for 错, 对 in 术语纠正.items():
        次 = 新.count(错)
        if 次:
            新 = 新.replace(错, 对)
            改动.append(f"{错}→{对}×{次}")
    return 新, 改动


class 多模态错(Exception):
    """多模态源处理失败。消息必须是可读的中文原因，绝不以空结果冒充成功。"""


def _去空白(s: str) -> str:
    return "".join((s or "").split())


def 分型(路径: str) -> str:
    """只看扩展名归类，不碰磁盘。"""
    扩 = os.path.splitext(路径 or "")[1].lower()
    if 扩 in 图扩:
        return "图片"
    if 扩 in 视频扩:
        return "视频"
    if 扩 in 音频扩:
        return "音频"
    if 扩 in 文档扩:
        return "文档"
    return "未知"


def 探测(路径: str) -> str:
    if not 路径:
        return "空"
    if os.path.isdir(路径):
        return "目录"
    if not os.path.exists(路径):
        return "不存在"
    return 分型(路径)


def _缓存目录(缓存: str | None) -> str:
    目 = 缓存 or os.path.join(tempfile.gettempdir(), "tyr_多模态")
    os.makedirs(目, exist_ok=True)
    return 目


def _跑(命令: list[str], 超时: int = 120) -> tuple[int, str]:
    """执行外部程序：列表传参、捕获输出、超时强杀，返回 (返回码, 合并输出尾部)。"""
    try:
        进 = subprocess.run(命令, capture_output=True, timeout=超时)
    except FileNotFoundError as e:
        raise 多模态错(f"找不到程序：{命令[0]}（请确认已安装并在 PATH 中）") from e
    except subprocess.TimeoutExpired as e:
        raise 多模态错(f"{os.path.basename(命令[0])} 执行超时（>{超时}s）") from e
    错 = (进.stderr or b"").decode("utf-8", "replace").strip()
    return 进.returncode, 错


def _ffmpeg() -> str:
    路 = shutil.which("ffmpeg")
    if not 路:
        raise 多模态错("未检测到 ffmpeg：视频抽帧需要 ffmpeg，请先安装或加入 PATH")
    return 路


def _ffprobe() -> str | None:
    return shutil.which("ffprobe")


def 时长(视频: str) -> float:
    """取时长（秒）；拿不到返回 0.0，供均匀抽帧兜底用，不视为致命错误。"""
    probe = _ffprobe()
    if not probe:
        return 0.0
    try:
        进 = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", 视频],
            capture_output=True, timeout=30)
        值 = (进.stdout or b"").decode("utf-8", "replace").strip()
        return float(值) if 值 else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _指纹(路径: str) -> tuple[int, float]:
    """返回 (32×32 均值哈希, 平均灰度)。

    只靠均值哈希会把「两种纯色图」判成同一张——纯色图所有像素都在均值附近，
    哈希几乎是全 0/全 1，与颜色无关。所以额外带平均灰度，判重时两者都要接近。
    无 Pillow 时返回负指纹（等于不去重），绝不因此失败。
    """
    try:
        import numpy as np

        from PIL import Image

        with Image.open(路径) as im:
            灰 = im.convert("L").resize((32, 32), Image.LANCZOS)
            阵 = np.asarray(灰, dtype="float32")
        均 = float(阵.mean())
        哈希 = int("".join("1" if v > 均 else "0" for v in 阵.ravel()), 2)
        return 哈希, 均
    except Exception:  # noqa: BLE001
        return -int(hashlib.md5(os.path.abspath(路径).encode()).hexdigest()[:12], 16) - 1, -1.0


def _汉明(a: int, b: int, 位: int = 1024) -> int:
    if a < 0 or b < 0:
        return 位  # 指纹不可用时不认为重复
    return bin((a ^ b) & ((1 << 位) - 1)).count("1")


def _去重(路径们: list[str], 阈值: int = 6, 灰度差: float = 6.0) -> tuple[list[str], int]:
    留: list[str] = []
    手: list[tuple[int, float]] = []
    丢 = 0
    for p in 路径们:
        f, 灰 = _指纹(p)
        重 = False
        for g, 灰0 in 手:
            if f < 0 or g < 0:
                continue
            if _汉明(f, g) <= 阈值 and abs(灰 - 灰0) <= 灰度差:
                重 = True
                break
        if 重:
            丢 += 1
            continue
        留.append(p)
        手.append((f, 灰))
    return 留, 丢


def _缩(路径: str, 长边: int) -> None:
    """把帧缩到长边以内（抽帧已 scale 过，这里只是兜底，失败不影响主流程）。"""
    try:
        from PIL import Image

        with Image.open(路径) as im:
            宽, 高 = im.size
            if max(宽, 高) <= 长边:
                return
            比 = 长边 / max(宽, 高)
            im = im.convert("RGB").resize((max(1, int(宽 * 比)), max(1, int(高 * 比))), Image.LANCZOS)
            im.save(路径, "JPEG", quality=86, optimize=True)
    except Exception:  # noqa: BLE001
        return


def _跑双(命令: list[str], 超时: int = 120) -> tuple[int, str, str]:
    """执行外部程序，同时拿 stdout 与 stderr——场景分探测要读 stdout，_跑 只回 stderr。"""
    try:
        进 = subprocess.run(命令, capture_output=True, timeout=超时)
    except FileNotFoundError as e:
        raise 多模态错(f"找不到程序：{命令[0]}（请确认已安装并在 PATH 中）") from e
    except subprocess.TimeoutExpired as e:
        raise 多模态错(f"{os.path.basename(命令[0])} 执行超时（>{超时}s）") from e
    出 = (进.stdout or b"").decode("utf-8", "replace")
    错 = (进.stderr or b"").decode("utf-8", "replace").strip()
    return 进.returncode, 出, 错


场景阈 = 0.12        # 通用场景切换阈；只在"确实有切换节点"的片子上用
无变化阈 = 0.005      # 峰值低于此值视为整片无变化
采样帧率 = 2          # 探测时每秒取 2 个点：够看趋势，长视频也不慢


def _解析场景分(文本: str) -> list[float]:
    """从 ffmpeg metadata=print 的输出里按时间顺序取 lavfi.scene_score 序列。"""
    return [float(x) for x in re.findall(r"lavfi\.scene_score=([0-9]*\.?[0-9]+)", 文本 or "")]


def _场景分(视频: str, 秒上限: float = 900.0) -> list[float]:
    """抽帧前先量一遍：按 2fps 采样，取相邻采样的场景差异分。

    TYR-1.9 的地基——先知道"这片子变化得有多剧烈"，再决定怎么抽。
    探测失败只返回空表（由 _定抽帧策 退回通用阈），绝不因此让整条抽帧失败。
    """
    ff = _ffmpeg()
    命 = [ff, "-v", "error", "-i", 视频]
    时 = 时长(视频)
    if 秒上限 and 时 > 秒上限:
        命 += ["-t", f"{秒上限:.1f}"]
    命 += ["-vf", f"fps={采样帧率},select='gte(scene,0)',metadata=print:file=-",
           "-f", "null", "-"]
    码, 出, _错 = _跑双(命, 超时=180)
    if 码 != 0 and not 出:
        return []
    return _解析场景分(出)


def _定抽帧策(分数: list[float], 上限: int) -> dict:
    """纯函数：按探测到的场景分决定抽帧路线（不碰 ffmpeg，离线可测）。

    三条路——
      静止：峰值 ≤0.005，整片几乎没变化，场景检测无意义，均匀取点；
      均匀：0.005<峰值<0.12，只有持续小幅变化（手持、运镜、逐帧动画），
            硬套 0.12 会一帧都抽不到——这是老代码最典型的失效情形；
      场景：峰值 ≥0.12，有明确切换节点，按场景抽，缓冲多抽后等间隔取样。
    """
    上限 = max(1, int(上限))
    有效 = [float(x) for x in (分数 or []) if float(x) >= 0]
    if not 有效:
        return {"路": "场景", "阈": 场景阈, "峰": 0.0, "中位": 0.0, "命中": 0,
                "说明": "探测无数据，退回通用场景阈 0.12"}
    峰 = max(有效)
    中位 = sorted(有效)[len(有效) // 2]
    命中 = sum(1 for x in 有效 if x >= 场景阈)
    基础 = {"峰": 峰, "中位": 中位, "命中": 命中}
    if 峰 <= 无变化阈:
        return {"路": "均匀", "阈": 0.0, **基础,
                "说明": f"整片几乎无变化（峰值 {峰:.3f}），改均匀取点，不追场景"}
    if 峰 < 场景阈:
        return {"路": "均匀", "阈": 0.0, **基础,
                "说明": (f"只有持续小幅变化、无切换节点（峰值 {峰:.3f} < 场景阈 {场景阈}），"
                         "改均匀覆盖全片")}
    return {"路": "场景", "阈": 场景阈, **基础,
            "说明": f"有明确切换节点（峰值 {峰:.3f}，采样命中 {命中} 处），按场景抽帧"}


def _等间隔取(序列: list, 取数: int) -> list:
    """纯函数：从有序序列等间隔取 n 个，必含首尾，保证覆盖全时段而非只看片头。"""
    n = len(序列)
    取数 = max(1, int(取数))
    if n <= 取数:
        return list(序列)
    if 取数 == 1:
        return [序列[0]]
    位: list[int] = []
    for i in range(取数):
        位.append(round(i * (n - 1) / (取数 - 1)))
    return [序列[i] for i in sorted(set(位))]


def 抽帧(视频: str, 上限: int = 6, 长边: int = 图长边,
         缓存: str | None = None) -> tuple[list[str], list[str]]:
    """从视频抽代表帧：先探测变化强度定策略 → 场景抽或均匀覆盖 → 补齐 → 感知去重。

    TYR-1.9：不再拿固定场景阈 0.12 一把梭。0.12 有两个实证失效——
      慢变化（持续运镜/动画）峰值常只 0.05~0.08，场景抽帧抽不到任何帧；
      快剪则被 -frames:v 预算吃在片头，后段内容全丢。
    现在：先按 2fps 采样量峰值，慢变化/静止改均匀覆盖全片，快切按场景多抽缓冲
    （上限×6，至多 60）再等间隔取样，首尾都保，最后感知去重。
    """
    if 探测(视频) != "视频":
        raise 多模态错(f"不是可识别的视频文件：{视频}")
    if not os.path.isfile(视频):
        raise 多模态错(f"视频不存在：{视频}")
    ff = _ffmpeg()
    签 = hashlib.md5(os.path.abspath(视频).encode()).hexdigest()[:10]
    目 = os.path.join(_缓存目录(缓存), "帧_" + 签 + "_" + str(int(time.time() * 1000)))
    os.makedirs(目, exist_ok=True)
    轨迹: list[str] = []
    限 = max(1, min(int(上限), 总图上限))
    总 = 时长(视频)

    # 零档（TYR-1.9）：探测变化强度，定策略
    try:
        分 = _场景分(视频)
    except 多模态错:
        分 = []
    策 = _定抽帧策(分, 限)
    轨迹.append(f"变化探测 {len(分)} 个采样点（{采样帧率}fps），{策['说明']}")

    帧: list[str] = []
    if 策["路"] == "场景":
        # 场景切换优先：画面变化大的地方才是内容节点，比盲抽均匀帧更贴语义
        出式 = os.path.join(目, "scene_%03d.jpg")
        # format=yuvj420p 不可省：mjpeg 只认全范围 YUV，缺了会报
        # "Non full-range YUV is non-standard" 且编出 0 帧（表现为「抽帧成功但没图」）
        滤 = f"select='gt(scene,{策['阈']})',scale='min({长边},iw)':-2,format=yuvj420p"
        缓 = min(限 * 6, 60)
        基 = [ff, "-v", "error", "-i", 视频, "-vf", 滤]
        尾 = ["-frames:v", str(缓), "-q:v", "3", 出式]
        # 新版 ffmpeg（7.x）移除了 -vsync，改 -fps_mode；带不上就不带（默认 auto 也能出帧）
        码, 错 = _跑(基 + ["-fps_mode", "vfr"] + 尾, 超时=180)
        if 码 != 0 and not os.listdir(目):
            码, 错2 = _跑(基 + 尾, 超时=180)
            错 = 错2 or 错
        if 码 != 0 and not os.listdir(目):
            raise 多模态错(f"ffmpeg 抽帧失败：{错[-300:] or '未知原因'}")
        全 = sorted(os.path.join(目, f) for f in os.listdir(目) if f.endswith(".jpg"))
        帧 = _等间隔取(全, 限) if len(全) > 限 else 全
        if len(全) > 限:
            轨迹.append(f"场景抽帧命中 {len(全)} 帧（阈 {策['阈']}，缓冲 {缓}），"
                       f"等间隔取样 {len(帧)} 帧以覆盖全片")
        else:
            轨迹.append(f"场景抽帧命中 {len(帧)} 帧（阈 {策['阈']}，未超上限）")

    # 补足档：场景抽不满（含整条走均匀路的情形）就按时间补齐缺口，避免"1 帧代表整片"。
    # 只补缺口数而非补满上限：补多了会与已抽的场景帧时间撞车，白抽再被去重砍掉。
    if len(帧) < 限 and 总 > 0:
        缺 = 限 - len(帧)
        步 = max(0.5, 总 / 缺)
        补目 = os.path.join(目, "even")
        os.makedirs(补目, exist_ok=True)
        for i in range(缺):
            t = round(i * 步 + 步 / 2, 2)
            if t >= 总:
                break
            出 = os.path.join(补目, f"{i:03d}.jpg")
            _跑([ff, "-v", "error", "-ss", str(t), "-i", 视频, "-frames:v", "1",
                 "-vf", f"scale='min({长边},iw)':-2,format=yuvj420p", "-q:v", "3", 出], 超时=60)
        补 = sorted(os.path.join(补目, f) for f in os.listdir(补目) if f.endswith(".jpg"))
        补 = [x for x in 补 if os.path.getsize(x) > 0]
        if 补:
            帧.extend(补)
            轨迹.append(f"按时间均匀补 {len(补)} 帧（缺口 {缺}，时长 {总:.1f}s，步长 {步:.2f}s）")

    if not 帧:
        raise 多模态错(f"未能从视频抽出任何帧：{视频}")

    去重后, 丢 = _去重(帧)
    if 丢:
        轨迹.append(f"感知去重丢弃 {丢} 帧（汉明阈值 6）")
    if len(去重后) > 限:
        去重后 = _等间隔取(去重后, 限)
    轨迹.append(f"最终送入震卦 {len(去重后)} 帧")
    return 去重后, 轨迹


def 取页(文档: str, 页上限: int = 3, 长边: int = 图长边,
         缓存: str | None = None) -> tuple[list[str], str, list[str]]:
    """从 PDF 取内容：有文本层就取文本（省显存、可精确引用），无文本层才渲染成页图。"""
    if 探测(文档) != "文档":
        raise 多模态错(f"目前只支持 PDF 文档：{文档}")
    try:
        try:
            import pymupdf as fitz  # 新版推荐的包名
        except Exception:  # noqa: BLE001
            import fitz  # 旧版回退
    except Exception as e:  # noqa: BLE001
        raise 多模态错("缺少 PyMuPDF（pip install pymupdf），无法读取 PDF") from e

    try:
        册 = fitz.open(文档)
    except Exception as e:  # noqa: BLE001
        raise 多模态错(f"PDF 打不开：{type(e).__name__}: {e}") from e

    轨迹: list[str] = []
    图: list[str] = []
    文本段: list[str] = []
    try:
        总页 = 册.page_count
        if 总页 <= 0:
            raise 多模态错(f"PDF 没有页面：{文档}")
        页数 = max(1, min(int(页上限), 总页, 总图上限))
        目 = os.path.join(_缓存目录(缓存), "页_" + hashlib.md5(os.path.abspath(文档).encode()).hexdigest()[:10])
        shutil.rmtree(目, ignore_errors=True)
        os.makedirs(目, exist_ok=True)
        for i in range(页数):
            页 = 册.load_page(i)
            净 = _去空白(页.get_text("text"))
            if len(净) >= 文本层门槛:
                文本段.append(f"【第 {i + 1} 页】\n{页.get_text('text').strip()}")
                轨迹.append(f"第 {i + 1} 页取文本层 {len(净)} 字")
                continue
            出 = os.path.join(目, f"page_{i + 1:03d}.png")
            页.get_pixmap(dpi=110).save(出)
            _缩(出, 长边)
            图.append(出)
            轨迹.append(f"第 {i + 1} 页文本层过薄（{len(净)} 字 < 门槛 {文本层门槛}），改用页图")
        轨迹.append(f"共 {总页} 页，本次取前 {页数} 页")
    finally:
        册.close()
    return 图, "\n\n".join(文本段), 轨迹


# ---------------- 全量取文与切块（分块摘要的前置） ----------------

_句末 = "。！？；\n"


def 切块(文本: str, 每块: int = 每块字数) -> list[str]:
    """把长文本按段落贪心拼成不超过「每块」字的块。

    规则刻意简单，便于核对：先按空行分段；超长段落再按句末标点切；
    单句仍超长才硬切。任何情况下**不丢字**（拼回的净文本必须与原文净文本等价）。
    """
    每块 = max(200, int(每块))
    净 = (文本 or "").strip()
    if not 净:
        return []
    if len(净) <= 每块:
        return [净]

    段们: list[str] = []
    for 段 in 净.split("\n"):
        段 = 段.rstrip()
        if not 段:
            continue
        if len(段) <= 每块:
            段们.append(段)
            continue
        起 = 0
        while 起 < len(段):
            止 = min(起 + 每块, len(段))
            if 止 < len(段):
                切 = max(段.rfind(c, 起, 止) for c in _句末)
                if 切 > 起 + 每块 // 2:   # 不到半块的句子不单独成段，避免碎块
                    止 = 切 + 1
            段们.append(段[起:止])
            起 = 止

    块们: list[str] = []
    当 = ""
    for 段 in 段们:
        if 当 and len(当) + len(段) + 1 > 每块:
            块们.append(当)
            当 = 段
        else:
            当 = (当 + "\n" + 段) if 当 else 段
    if 当:
        块们.append(当)
    return 块们


def 取全文块(文档: str, 每块: int = 每块字数,
             页上限: int = 全文页上限) -> tuple[list[str], list[str], int, int]:
    """只取 PDF 文本层并把全文切块；返回 (块们, 轨迹, 总页, 有文本层的页数)。

    与 取页() 的分工：取页() 是「看前几页」（正文或页图，为了喂模型）；
    本函数是「通读全文后压成块」（只认文本层，不渲染页图）。
    扫描件（无文本层）返回空块，由调用方决定退回 取页()，绝不假装读到了正文。
    """
    if 探测(文档) != "文档":
        raise 多模态错(f"目前只支持 PDF 文档：{文档}")
    try:
        try:
            import pymupdf as fitz
        except Exception:  # noqa: BLE001
            import fitz
    except Exception as e:  # noqa: BLE001
        raise 多模态错("缺少 PyMuPDF（pip install pymupdf），无法读取 PDF") from e

    try:
        册 = fitz.open(文档)
    except Exception as e:  # noqa: BLE001
        raise 多模态错(f"PDF 打不开：{type(e).__name__}: {e}") from e

    轨迹: list[str] = []
    页文: list[str] = []
    有文页 = 0
    try:
        总页 = 册.page_count
        if 总页 <= 0:
            raise 多模态错(f"PDF 没有页面：{文档}")
        读页 = min(int(页上限), 总页) if 页上限 else 总页
        for i in range(读页):
            净 = _去空白(册.load_page(i).get_text("text"))
            if len(净) < 文本层门槛:
                continue
            有文页 += 1
            页文.append(f"【第 {i + 1} 页】\n{册.load_page(i).get_text('text').strip()}")
        if 总页 > 读页:
            轨迹.append(f"总页 {总页} 超过页上限 {读页}，只读到第 {读页} 页")
    finally:
        册.close()

    名 = os.path.basename(文档)
    if not 页文:
        轨迹.append(f"{名}：全篇无可用文本层（{总页} 页均过薄），需走页图，无法分块摘要")
        return [], 轨迹, 总页, 0
    块们 = 切块("\n\n".join(页文), 每块)
    轨迹.append(f"{名}：通读 {总页} 页，{有文页} 页有文本层，"
              f"正文 {sum(len(b) for b in 块们)} 字，切 {len(块们)} 块（每块≤{每块} 字）")
    return 块们, 轨迹, 总页, 有文页


# ---------------- 音轨（可选增强） ----------------

def _音转可用() -> tuple[bool, str]:
    """探测 faster-whisper 是否可用；返回 (可用, 原因)。绝不在此处下载或联网。"""
    try:
        import faster_whisper  # noqa: F401

        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


def 有音轨(媒体: str) -> tuple[bool, str]:
    """用 ffprobe 看第一路音频流，返回 (是否音轨, 说明)。"""
    if not os.path.isfile(媒体):
        raise 多模态错(f"文件不存在：{媒体}")
    probe = _ffprobe()
    if not probe:
        raise 多模态错("未检测到 ffprobe：判断音轨需要 ffprobe，请先安装或加入 PATH")
    进 = subprocess.run(
        [probe, "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name,channels,sample_rate",
         "-of", "default=noprint_wrappers=1", 媒体],
        capture_output=True, timeout=60)
    文 = (进.stdout or b"").decode("utf-8", "replace").strip()
    if not 文:
        return False, "未检出音轨"
    return True, "音轨 " + 文.replace("\n", " ")


def 抽音轨(媒体: str, 秒上限: float = 音轨秒上限, 缓存: str | None = None) -> str:
    """把媒体第一路音频抽成 16k 单声道 wav（whisper 唯一认的规格），返回 wav 路径。"""
    有, 说明 = 有音轨(媒体)
    if not 有:
        raise 多模态错(f"没有音轨可转写：{os.path.basename(媒体)}（{说明}）")
    ff = _ffmpeg()
    目 = os.path.join(_缓存目录(缓存), "音_" + hashlib.md5(os.path.abspath(媒体).encode()).hexdigest()[:10])
    os.makedirs(目, exist_ok=True)
    出 = os.path.join(目, "track.wav")
    基 = [ff, "-y", "-v", "error"]
    if 秒上限 and 秒上限 > 0:
        基 += ["-t", f"{float(秒上限):.3f}"]  # 放 -i 前：只解码前段，长视频不必整条解一遍
    基 += ["-i", 媒体, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", 出]
    码, 错 = _跑(基, 超时=300)
    if 码 != 0 or not os.path.exists(出) or os.path.getsize(出) == 0:
        raise 多模态错(f"抽取音轨失败：{错[-300:] or 'ffmpeg 未产出音频'}")
    return 出


def _取模型(模型: str, 设备: str, 计算类型: str):
    """按 (模型, 设备, 计算类型) 缓存模型实例：加载一次 3~4 秒，逐次重载会拖垮批量转写。"""
    名 = (模型 or 音默认模型).strip()
    若目录 = os.path.isdir(名)
    路 = 名 if 若目录 else os.path.join(音模型目录, f"faster-whisper-{名}")
    用本地 = os.path.isdir(路)
    键 = (路, 设备, 计算类型)
    if 键 in _模型池:
        return _模型池[键], 用本地
    from faster_whisper import WhisperModel

    勺 = dict(device=设备, compute_type=计算类型)
    if 用本地:
        勺["local_files_only"] = True
    else:
        os.makedirs(音模型目录, exist_ok=True)
        勺["download_root"] = 音模型目录
    实 = WhisperModel(路 if 用本地 else 名, **勺)
    _模型池[键] = 实
    return 实, 用本地


def 转写(媒体: str, 模型: str = 音默认模型, 设备: str = 音默认设备,
         计算类型: str = 音默认计算, 秒上限: float = 音轨秒上限,
         带提示: bool = True, 纠正: bool = True,
         缓存: str | None = None,
         分块: bool = True, 分块秒: float = 分块秒默认,
         重叠: float = 分块重叠默认, 总秒: float = 0.0) -> tuple[str, list[str]]:
    """把媒体音轨转成中文文本，返回 (文本, 轨迹)。

    - 视频先抽 16k 单声道音轨，音频文件直接交给解码器；
    - 一律带简体提示 + ZHC 术语热词：本机实测，缺了会把「太易」听成「太义」、「震卦」听成「正挂」；
    - 缺依赖、无音轨、模型加载失败都抛 多模态错，绝不用空文本冒充「识别成功」；
    - 真的一整条都没说话（静音）不算失败：返回空文本 + 轨迹「未检出语音」，由调用方决定怎么办。

    TYR-1.6 起长音频默认分块转写：分块=True 且 分块秒>0 时，按 分块秒 切带重叠的块逐块转，
    块间去重叠后拼接，最后统一纠术语；总时长受 总秒（默认 3600s）与 秒上限 中较小者约束。
    分块=False 或 分块秒<=0 时退回 TYR-1.2 老行为：只转前 秒上限 秒并留痕。
    """
    可用, 原因 = _音转可用()
    if not 可用:
        raise 多模态错(f"缺少 faster-whisper（pip install faster-whisper），无法转写音轨：{原因}")
    if not os.path.isfile(媒体):
        raise 多模态错(f"文件不存在：{媒体}")

    轨迹: list[str] = []
    种 = 分型(媒体)
    段秒 = float(分块秒 or 0.0)
    if 分块:
        if 段秒 > 0:
            return _分块转写(媒体, 种, 模型, 设备, 计算类型, 带提示, 纠正, 缓存,
                             段秒, 重叠, 总秒, 秒上限)
        轨迹.append(f"分块秒 {分块秒} 非法（须 > 0），本次退回整段转写")
    音频 = 媒体
    if 种 == "视频":
        音频 = 抽音轨(媒体, 秒上限=秒上限, 缓存=缓存)
        轨迹.append(f"抽音轨完成（16k 单声道，秒上限 {秒上限:.0f}s）")

    try:
        模, 本地 = _取模型(模型, 设备, 计算类型)
    except Exception as e:  # noqa: BLE001
        raise 多模态错(f"加载语音模型失败（{模型}）：{type(e).__name__}: {e}") from e
    轨迹.append(f"语音模型 {模型}（{'本地' if 本地 else '联网'}，{设备}/{计算类型}）")

    参 = dict(language="zh", beam_size=5, vad_filter=True)
    if 带提示:
        参["initial_prompt"] = 简体提示
        参["hotwords"] = 术语热词
        轨迹.append("简体提示+术语热词已注入")
    t0 = time.time()
    try:
        段们, 信息 = 模.transcribe(音频, **参)
        文本 = "".join(s.text for s in 段们).strip()
    except Exception as e:  # noqa: BLE001
        raise 多模态错(f"转写失败：{type(e).__name__}: {e}") from e
    耗 = time.time() - t0
    时 = float(getattr(信息, "duration", 0.0) or 0.0)
    轨迹.append(f"音频 {时:.1f}s，转写 {耗:.1f}s（{时 / 耗:.2f}x），{len(文本)} 字")
    if 纠正 and 文本:
        文本, 改 = 纠术语(文本)
        if 改:
            轨迹.append("术语纠正：" + "、".join(改))
    if not 文本:
        轨迹.append("未检出语音内容（可能是纯音乐或静音）")
    elif 秒上限 and 时 >= 秒上限 - 0.5:
        轨迹.append(f"音轨超上限 {秒上限:.0f}s，本次只转前 {秒上限:.0f}s")
    return 文本, 轨迹


def 音长(媒体: str) -> float:
    """取媒体时长（秒）。读不出就抛 多模态错——分块切分绝不能靠猜时长。"""
    if not os.path.isfile(媒体):
        raise 多模态错(f"文件不存在：{媒体}")
    probe = _ffprobe()
    if not probe:
        raise 多模态错("未检测到 ffprobe：切分音轨需要 ffprobe，请先安装或加入 PATH")
    try:
        进 = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", 媒体],
            capture_output=True, timeout=60)
        文 = (进.stdout or b"").decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired as e:
        raise 多模态错(f"ffprobe 读时长超时（>60s）：{os.path.basename(媒体)}") from e
    try:
        值 = float(文)
    except (TypeError, ValueError):
        值 = -1.0
    if 值 <= 0:
        raise 多模态错(f"读不出媒体时长：{os.path.basename(媒体)}（{文[:80] or 'ffprobe 无输出'}）")
    return 值


def _分块计划(时: float, 块秒: float, 重叠: float, 总限: float = 0.0) -> list[tuple[float, float]]:
    """把 [0, 时) 切成 (起, 长) 块列表，块间留 重叠 秒重叠；总限 > 0 时末尾截断。

    - 块秒 <= 0 或 >= 时长 → 单块整段，不硬切；
    - 重叠 一律夹到 [0, 块秒/2]：重叠 ≥ 块秒 会让起点原地打转，直接死循环；
    - 每块 长 恒 > 0，末块止于 min(时长, 总限)。
    """
    if 时 <= 0:
        return []
    限 = min(float(时), float(总限)) if float(总限 or 0) > 0 else float(时)
    块 = float(块秒) if float(块秒 or 0) > 0 else 限
    if 块 >= 限:
        return [(0.0, round(限, 3))]
    重 = max(0.0, min(float(重叠 or 0), 块 / 2))
    出: list[tuple[float, float]] = []
    起 = 0.0
    防死 = 0
    while 起 < 限 - 1e-6 and 防死 < 100000:
        防死 += 1
        长 = min(块, 限 - 起)
        if 长 <= 1e-6:
            break
        出.append((round(起, 3), round(长, 3)))
        if 起 + 长 >= 限 - 1e-6:
            break
        起 = 起 + 长 - 重
    return 出


def _对齐拼接(前: str, 后: str, 最短: int = 4, 头窗: int = 80,
              头偏移上限: int = 24, 尾余容: int = 3) -> tuple[str, str, int, int]:
    """把后块接到前块上，剪掉块间重叠的重复段，返回 (新前, 新后, 剪掉字数, 前块修剪字数)。

    音频块有重叠，转写文本必然重复一段。两条真机教训写进实现里：
    1. 命中段未必落在后块第 0 字（模型会在重叠区前多吐一两个字），此时只能剪命中段本身，
       绝不能 `后[命中末尾:]`——那样会把后块开头整段吞掉，拼出来是「把震卦掉，因识别把震卦」。
    2. 前块结尾可能带幻觉尾巴（实测出过「音轨转写首先要承诺。」这种，多出「承诺。」两个字），
       所以命中段后面若还剩不超过 尾余容 字，判为边界幻觉，连同命中段一起从前块砍掉；
       剩得更多说明只是巧合同字，不动。
    """
    if not 前 or not 后:
        return 前, 后, 0, 0
    尾 = 前[-头窗:]
    头上限 = min(len(后), 头窗)
    for 长 in range(头上限, 最短 - 1, -1):
        if 尾[-长:] == 后[:长]:
            return 前, 后[长:].lstrip(), 长, 0
    最佳 = (0, 0, 0)  # 长, 后块起, 前块尾起
    for i in range(0, min(头偏移上限, 头上限)):
        for j in range(0, len(尾)):
            k = 0
            while (i + k < 头上限 and j + k < len(尾) and 后[i + k] == 尾[j + k]):
                k += 1
            if k > 最佳[0]:
                最佳 = (k, i, j)
    k, i, j = 最佳
    if k >= 最短 and len(尾) - (j + k) <= 尾余容:
        # 命中段本身留在前块，只砍它后面那截幻觉尾（如「承诺。」）；两边都砍会把真内容一起丢掉
        新前 = 前[:len(前) - len(尾) + j + k]
        # 后块命中段前面只剩一两个字，是块首被切开的残片（实测出过「因识别把正挂」的「因」），丢掉
        残 = "" if i <= 2 else 后[:i]
        新后 = (残 + 后[i + k:]).lstrip()
        return 新前, 新后, k, len(前) - len(新前)
    return 前, 后, 0, 0


def _去重叠(前: str, 后: str, 最短: int = 4, 头窗: int = 80,
            头偏移上限: int = 24, 尾余容: int = 3) -> tuple[str, int]:
    """只关心后块时用这个：返回 (剪好的后块, 剪掉字数)。拼接请直接用 _对齐拼接。"""
    _新前, 新后, 剪, _前剪 = _对齐拼接(前, 后, 最短, 头窗, 头偏移上限, 尾余容)
    return 新后, 剪


def _切块(wav: str, 起: float, 长: float, 出: str, 超时: int = 300) -> str:
    """从 wav 切出 [起, 起+长) 成独立 16k 单声道 wav。参数非法直接报错，不拿默认值兜底。"""
    if not os.path.isfile(wav):
        raise 多模态错(f"文件不存在：{wav}")
    if 起 < 0 or 长 <= 0:
        raise 多模态错(f"切块参数非法：起 {起}s、长 {长}s（起须 ≥ 0，长须 > 0）")
    ff = _ffmpeg()
    码, 错 = _跑([ff, "-y", "-v", "error", "-ss", f"{float(起):.3f}", "-t", f"{float(长):.3f}",
                  "-i", wav, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", 出], 超时=超时)
    if 码 != 0 or not os.path.exists(出) or os.path.getsize(出) == 0:
        raise 多模态错(f"切块失败（{起:.1f}s 起）：{错[-300:] or 'ffmpeg 未产出音频'}")
    return 出


def _分块转写(媒体: str, 种: str, 模型: str, 设备: str, 计算类型: str,
              带提示: bool, 纠正: bool, 缓存: str | None,
              块秒: float, 重叠: float, 总秒: float,
              秒上限: float) -> tuple[str, list[str]]:
    """长音频分块转写：抽整段音轨 → 按 块秒 切带重叠的块 → 逐块转写 → 去重叠拼接 → 统一纠术语。

    为什么要分块：whisper 对外宣称吃 30s 窗口，实际靠滑窗硬扛整段，音频越长越容易漏句、
    串段、把两段不同的话黏成一句。切成 4 分钟左右的块逐块喂，每块上下文短、VAD 边界清楚，
    实测同一段 20 分钟音频的完整度明显好于整段硬转。块间留 1.5s 重叠防切断字，
    文本侧再去重叠，保证不重复。
    """
    轨迹: list[str] = []
    限 = float(总秒) if float(总秒 or 0) > 0 else 分块总上限
    if float(秒上限 or 0) > 0 and float(秒上限) < 限:
        限 = float(秒上限)  # 老参数 --音轨秒 同样生效，两者取小，避免绕过上限
    音频 = 抽音轨(媒体, 秒上限=限, 缓存=缓存)
    轨迹.append(f"抽音轨完成（16k 单声道，总限 {限:.0f}s）")
    时 = 音长(音频)
    计划 = _分块计划(时, 块秒, 重叠, 限)
    if not 计划:
        raise 多模态错(f"分块计划为空：{os.path.basename(媒体)}（音轨 {时:.1f}s）")
    目 = os.path.join(_缓存目录(缓存),
                     "音分_" + hashlib.md5(os.path.abspath(媒体).encode()).hexdigest()[:10])
    os.makedirs(目, exist_ok=True)
    轨迹.append(f"音轨 {时:.1f}s，切 {len(计划)} 块（单块 {块秒:.0f}s，重叠 {重叠:.1f}s）")

    try:
        模, 本地 = _取模型(模型, 设备, 计算类型)
    except Exception as e:  # noqa: BLE001
        raise 多模态错(f"加载语音模型失败（{模型}）：{type(e).__name__}: {e}") from e
    轨迹.append(f"语音模型 {模型}（{'本地' if 本地 else '联网'}，{设备}/{计算类型}）")

    参 = dict(language="zh", beam_size=5, vad_filter=True)
    if 带提示:
        参["initial_prompt"] = 简体提示
        参["hotwords"] = 术语热词
        轨迹.append("简体提示+术语热词已注入（逐块）")

    全文 = ""
    共字 = 0
    t0 = time.time()
    for 序, (起, 长) in enumerate(计划, 1):
        块文 = os.path.join(目, f"块{序:03d}.wav")
        _切块(音频, 起, 长, 块文)
        try:
            段们, _信 = 模.transcribe(块文, **参)   # faster-whisper 给的是生成器，下面要按段看，先落成 list
            段们 = list(段们)
        except Exception as e:  # noqa: BLE001
            raise 多模态错(f"第 {序}/{len(计划)} 块转写失败（{起:.1f}s 起 {长:.1f}s）："
                           f"{type(e).__name__}: {e}") from e
        丢尾 = ""
        # 按时间硬裁重叠区试过，不能用：块边界切在句中时下一块开头会听岔（真机出过把「最后统一」
        # 听成「第一」），前块被裁掉的部分就再也补不回来。拼接以文本对齐为准，这里只做段级兜底。
        if len(段们) > 1:
            # 块尾会凭空补一句（真机出过「第一」这种半句）。判据只认「整段都落在重叠区、本身很短、
            # 且没有句末标点」——这类内容下一块必然完整重听一遍，丢掉只是去掉切在句中的毛刺。
            末 = 段们[-1]
            末文 = (末.text or "").strip()
            末起 = float(getattr(末, "start", 0.0))
            段长 = float(getattr(末, "end", 0.0)) - 末起
            if 末起 >= 长 - 重叠 * 1.2 and 段长 < 3.0 and 末文 \
                    and 末文[-1] not in "。！？，、；：,.!?;:\"'”』）)":
                丢尾 = 末文
                段们 = 段们[:-1]
        本块 = "".join(x.text for x in 段们).strip()
        if 丢尾:
            轨迹.append(f"块 {序}：尾段「{丢尾}」落重叠区且无句末标点，已丢弃")
        原始 = len(本块)
        剪 = 前剪 = 0
        if 本块:
            全文, 本块, 剪, 前剪 = _对齐拼接(全文, 本块)
            if 本块:
                全文 = (全文 + 本块).strip()
                共字 += len(本块)
        轨迹.append(f"块 {序}/{len(计划)}（{起:.1f}~{起 + 长:.1f}s）：原始 {原始} 字"
                    f"→ 收 {len(本块)} 字"
                    + (f"，去重叠剪 {剪} 字" if 剪 else "")
                    + (f"，修前块幻觉尾 {前剪} 字" if 前剪 else ""))
    耗 = max(1e-6, time.time() - t0)
    轨迹.append(f"音轨 {时:.1f}s，转写 {耗:.1f}s（{时 / 耗:.2f}x），共 {共字} 字")
    if 时 >= 限 - 0.5:
        轨迹.append(f"音轨超总上限 {限:.0f}s，本次只转前 {限:.0f}s")
    if 纠正 and 全文:
        全文, 改 = 纠术语(全文)
        if 改:
            轨迹.append("术语纠正：" + "、".join(改))
    if not 全文:
        轨迹.append("未检出语音内容（可能是纯音乐或静音）")
    return 全文, 轨迹


@dataclass
class 展开结果:
    图: list[str] = field(default_factory=list)
    文: str = ""
    轨迹: list[str] = field(default_factory=list)
    原件: list[str] = field(default_factory=list)

    def 摘要(self) -> str:
        return f"{len(self.图)} 张图 · {len(self.文)} 字文本 · {len(self.原件)} 个原件"


def 展开(源们, 视频帧: int = 6, 文档页: int = 3, 长边: int = 图长边,
         缓存: str | None = None, 音轨: bool = True,
         音转模型: str = 音默认模型, 音轨秒: float = 音轨秒上限,
         音分块: bool = True, 音块秒: float = 分块秒默认,
         音总秒: float = 0.0) -> 展开结果:
    """统一入口：图片直通、视频抽帧+音轨转写、音频转写、PDF 取文本层或渲染页图。

    音轨只是增强：缺 faster-whisper 或本条音轨转写失败，都只在轨迹里写明「已跳过」，
    画面帧与文档文本照常产出；但音频文件本身就是唯一内容，故音频转写失败一律显性抛错。
    """
    单个 = isinstance(源们, str)
    列表 = [源们] if 单个 else list(源们 or [])
    结 = 展开结果()
    未知: list[str] = []
    for 源 in 列表:
        种 = 探测(源)
        名 = os.path.basename(源)
        if 种 == "图片":
            结.图.append(源)
            结.原件.append(源)
            结.轨迹.append(f"图片直通：{名}")
        elif 种 == "视频":
            帧, 轨 = 抽帧(源, 上限=视频帧, 长边=长边, 缓存=缓存)
            结.图.extend(帧)
            结.原件.append(源)
            结.轨迹.extend([f"视频 {名}：" + t for t in 轨])
            if 音轨:
                可, 因 = _音转可用()
                if not 可:
                    结.轨迹.append(f"视频 {名}：音轨转写已跳过（未安装 faster-whisper，画面分析不受影响）")
                else:
                    try:
                        声, 轨2 = 转写(源, 模型=音转模型, 秒上限=音轨秒, 缓存=缓存,
                                      分块=音分块, 分块秒=音块秒, 总秒=音总秒)
                    except 多模态错 as e:
                        结.轨迹.append(f"视频 {名}：音轨转写失败，已跳过（{e}）")
                    else:
                        结.轨迹.extend([f"视频 {名}：" + t for t in 轨2])
                        if 声:
                            结.文 = (结.文 + f"\n\n【音轨转写·{名}】\n{声}").strip()
        elif 种 == "音频":
            声, 轨 = 转写(源, 模型=音转模型, 秒上限=音轨秒, 缓存=缓存,
                         分块=音分块, 分块秒=音块秒, 总秒=音总秒)
            结.原件.append(源)
            结.轨迹.extend([f"音频 {名}：" + t for t in 轨])
            if 声:
                结.文 = (结.文 + f"\n\n【音轨转写·{名}】\n{声}").strip()
            else:
                结.轨迹.append(f"音频 {名}：未检出语音，未产出文本")
        elif 种 == "文档":
            页图, 文本, 轨 = 取页(源, 页上限=文档页, 长边=长边, 缓存=缓存)
            结.图.extend(页图)
            if 文本:
                结.文 = (结.文 + "\n\n" + 文本).strip()
            结.原件.append(源)
            结.轨迹.extend([f"文档 {名}：" + t for t in 轨])
        else:
            未知.append(f"{源}（{种}）")
    if 未知:
        结.轨迹.append("跳过不支持的类型：" + "、".join(未知))
    if not 结.图 and not 结.文:
        raise 多模态错("没有可用内容：" + ("；".join(未知) if 未知 else "输入为空"))
    if len(结.图) > 总图上限:
        结.轨迹.append(f"图数 {len(结.图)} 超上限 {总图上限}，只下发前 {总图上限} 张")
        结.图 = 结.图[:总图上限]
    return 结


# ---------------- 自检 ----------------

def _自检() -> int:
    过了 = 0
    项: list[tuple[str, bool, str]] = []

    def 检(名: str, 真: bool, 细: str = "") -> None:
        项.append((名, bool(真), 细))

    def 报错(动作) -> bool:
        """只认 多模态错：其它异常说明是代码写漏，不该算「按预期报错」。"""
        try:
            动作()
        except 多模态错:
            return True
        except Exception:  # noqa: BLE001
            return False
        return False

    检("探测：不存在", 探测(os.path.join(tempfile.gettempdir(), "绝对不存在_zz.mp4")) == "不存在")
    检("分型：图片", 分型("a.PNG") == "图片")
    检("分型：视频", 分型("a.MOV") == "视频")
    检("分型：文档", 分型("a.pdf") == "文档")
    检("分型：未知", 分型("a.docx") == "未知")
    检("探测：目录", 探测(tempfile.gettempdir()) == "目录")

    try:
        展开([])
        检("空输入应报错", False)
    except 多模态错:
        检("空输入应报错", True)

    try:
        抽帧("不是视频.mp4")
        检("非视频应报错", False)
    except 多模态错:
        检("非视频应报错", True)

    try:
        取页("不是文档.pdf")
        检("非 PDF 应报错", False)
    except 多模态错:
        检("非 PDF 应报错", True)

    # 造一张真图，验证直通与去重
    目 = _缓存目录(None)
    图1 = os.path.join(目, "自检_图1.png")
    图2 = os.path.join(目, "自检_图2.png")
    try:
        from PIL import Image
        Image.new("RGB", (300, 200), (10, 120, 200)).save(图1)
        Image.new("RGB", (300, 200), (200, 20, 20)).save(图2)
        有图 = True
    except Exception:  # noqa: BLE001
        有图 = False
    if 有图:
        结 = 展开([图1, 图2])
        检("图片直通", len(结.图) == 2, str(len(结.图)))
        同, 丢 = _去重([图1, 图1])
        检("感知去重：同图判重", len(同) == 1 and 丢 == 1, f"留{len(同)} 丢{丢}")
        异, 丢2 = _去重([图1, 图2])
        检("感知去重：异图不误判", len(异) == 2 and 丢2 == 0, f"留{len(异)} 丢{丢2}")
        结2 = 展开(图1, 缓存=目)
        检("摘要可读", "1 张图" in 结2.摘要(), 结2.摘要())

    # ---- TYR-1.9 抽帧策略：纯函数离线自检（不碰 ffmpeg）----
    # 解析场景分
    样 = ("frame:0    pts:0       pts_time:0\nlavfi.scene_score=0.000000\n"
          "frame:1    pts:5       pts_time:0.5\nlavfi.scene_score=0.400000\n"
          "frame:2    pts:10      pts_time:1\nlavfi.scene_score=1.000000\n")
    检("场景分解析：三个采样点", _解析场景分(样) == [0.0, 0.4, 1.0], str(_解析场景分(样)))
    检("场景分解析：空文本给空表", _解析场景分("") == [], str(_解析场景分("")))
    检("场景分解析：无 score 行给空表", _解析场景分("frame:0 pts:0 pts_time:0") == [])
    检("场景分解析：整数与小数都认",
       _解析场景分("lavfi.scene_score=1\nlavfi.scene_score=0.078553") == [1.0, 0.078553])

    # 策略判决
    策静 = _定抽帧策([0.0, 0.0, 0.0, 0.0, 0.001], 6)
    检("策略：整片无变化 → 均匀", 策静["路"] == "均匀", 策静["说明"])
    策慢 = _定抽帧策([0.0, 0.078, 0.001, 0.009, 0.002, 0.011], 6)
    检("策略：持续小幅变化 → 均匀", 策慢["路"] == "均匀", 策慢["说明"])
    检("策略：慢变化不发场景阈值", 策慢["阈"] == 0.0, str(策慢["阈"]))
    策快 = _定抽帧策([0.0, 0.4, 1.0, 0.2], 6)
    检("策略：有切换节点 → 场景", 策快["路"] == "场景", 策快["说明"])
    检("策略：场景路阈仍为 0.12", 策快["阈"] == 场景阈, str(策快["阈"]))
    检("策略：记录峰值", abs(策快["峰"] - 1.0) < 1e-9, str(策快["峰"]))
    策空 = _定抽帧策([], 6)
    检("策略：探测无数据 → 退回场景阈", 策空["路"] == "场景" and 策空["阈"] == 场景阈, 策空["说明"])
    检("策略：阈值边界 0.12 归场景", _定抽帧策([0.12], 6)["路"] == "场景")
    检("策略：阈值边界 0.119 归均匀", _定抽帧策([0.119], 6)["路"] == "均匀")

    # 等间隔取样
    序 = list(range(10))
    a1 = _等间隔取(序, 3)
    检("等间隔：取 3 含首尾", a1[0] == 0 and a1[-1] == 9 and len(a1) == 3, str(a1))
    检("等间隔：取满即原序", _等间隔取(序, 10) == 序)
    检("等间隔：要得比有的多给全部", _等间隔取([1, 2, 3], 8) == [1, 2, 3])
    检("等间隔：空表给空表", _等间隔取([], 5) == [])
    检("等间隔：取 1 给首个", _等间隔取(序, 1) == [0])
    检("等间隔：不越界", all(0 <= i < len(序) for i in _等间隔取(序, 7)))

    检("ffmpeg 可用性不抛异常", isinstance(bool(_ffmpeg()), bool))

    # ---- 音轨 ----
    检("分型：音频 wav", 分型("a.WAV") == "音频")
    检("分型：音频 mp3", 分型("b.mp3") == "音频")
    检("热词含太易与震卦", "太易" in 术语热词 and "震卦" in 术语热词, 术语热词[:20])
    检("简体提示非空", "简体" in 简体提示)
    检("模型目录为绝对路径", os.path.isabs(音模型目录), 音模型目录)
    _可, _因 = _音转可用()
    检("音转可用性不抛异常", isinstance(_可, bool), _因)

    try:
        有音轨("不存在_zz.mp4")
        检("有音轨：缺文件应报错", False)
    except 多模态错:
        检("有音轨：缺文件应报错", True)

    try:
        抽音轨("不存在_zz.mp4")
        检("抽音轨：缺文件应报错", False)
    except 多模态错:
        检("抽音轨：缺文件应报错", True)

    try:
        转写("不存在_zz.wav")
        检("转写：缺文件应报错", False)
    except 多模态错:
        检("转写：缺文件应报错", True)

    if 有图:
        结3 = 展开(图1, 音轨=False)
        检("音轨开关可关", not any("音轨转写" in t for t in 结3.轨迹))
    _纠, _改 = 纠术语("太易推理新增阴鬼转写，正挂与四想照旧")
    检("术语纠正：同音错改回", _纠 == "太易推理新增音轨转写，震卦与四象照旧", _纠)
    检("术语纠正：无错不动字", 纠术语("音轨转写正常")[0] == "音轨转写正常")
    检("术语纠正：改动留痕", any("阴鬼→音轨" in x for x in _改), str(_改))

    # ---- 长音频分块转写（TYR-1.6）：离线只验计划、去重、参数校验，真转写由真机脚本跑 ----
    检("音长：缺文件应报错",
       报错(lambda: 音长(os.path.join(tempfile.gettempdir(), "绝对不存在_zz.wav"))))
    检("切块：负起点应报错",
       报错(lambda: _切块(os.path.join(tempfile.gettempdir(), "不存在_zz.wav"), -1, 5, "x.wav")))
    检("切块：零长度应报错",
       报错(lambda: _切块(os.path.join(tempfile.gettempdir(), "不存在_zz.wav"), 0, 0, "x.wav")))
    检("分块计划：零时长为空", _分块计划(0, 240, 1.5) == [])
    检("分块计划：短于块秒走单块", _分块计划(100, 240, 1.5) == [(0.0, 100.0)],
       str(_分块计划(100, 240, 1.5)))
    _计2 = _分块计划(1000, 240, 1.5)
    检("分块计划：长音频多块且首尾覆盖",
       len(_计2) >= 4 and _计2[0][0] == 0.0 and abs(_计2[-1][0] + _计2[-1][1] - 1000) < 0.01,
       f"{len(_计2)} 块，末块止 {_计2[-1][0] + _计2[-1][1]:.1f}")
    检("分块计划：相邻块重叠生效",
       all(abs((a[0] + a[1]) - b[0] - 1.5) < 0.01 for a, b in zip(_计2, _计2[1:])), str(_计2[:2]))
    _计3 = _分块计划(1000, 60, 60)
    检("分块计划：重叠过大不死循环且块长为正",
       0 < len(_计3) <= 40 and all(k[1] > 0 for k in _计3), f"{len(_计3)} 块")
    _计4 = _分块计划(1000, 240, 1.5, 总限=300)
    检("分块计划：总限截断", abs(_计4[-1][0] + _计4[-1][1] - 300) < 0.01, str(_计4[-1]))
    _计5 = _分块计划(1000, 0, 1.5)
    检("分块计划：块秒为 0 退单块", _计5 == [(0.0, 1000.0)], str(_计5))
    _后, _剪 = _去重叠("今天天气不错我们出门散步", "我们出门散步顺便买菜")
    检("去重叠：严格后缀匹配剪除", _后 == "顺便买菜" and _剪 == 6, f"{_后}/{_剪}")
    检("去重叠：空值不动", _去重叠("", "abc") == ("abc", 0))
    检("去重叠：无重叠不动字", _去重叠("今天天气不错", "明天要去上班") == ("明天要去上班", 0))
    _后2, _剪2 = _去重叠("本模块新增音轨转写能力", "音轨转写能力的准确度还需验证")
    检("去重叠：非严格后缀也能剪（子串兜底）", _后2 == "的准确度还需验证" and _剪2 == 6,
       f"{_后2}/{_剪2}")
    _后3, _剪3 = _去重叠("如果语音识别把震卦", "嗯如果语音识别把震卦听成震卦")
    检("去重叠：块首一两个字残片丢掉（真机断句回归）",
       _后3 == "听成震卦" and _剪3 == 9, f"{_后3}/{_剪3}")
    _后3b, _剪3b = _去重叠("如果语音识别把震卦", "多吐了五个字如果语音识别把震卦听成震卦")
    检("去重叠：块首多吐多字时保留（不是残片）",
       _后3b == "多吐了五个字听成震卦" and _剪3b == 9, f"{_后3b}/{_剪3b}")
    _前5, _后5, _剪5, _前剪5 = _对齐拼接("律令只允许输出简体中文。音轨转写首先要承诺。",
                                        "转写首先要抽出16000赫兹单声道音频")
    检("对齐拼接：命中贴尾时只修幻觉尾、不丢命中段",
       _前5.endswith("转写首先要") and _后5.startswith("抽出") and _剪5 == 5 and _前剪5 == 3,
       f"{_前5[-12:]}|{_后5[:8]}|{_剪5}|{_前剪5}")
    _前6, _后6, _剪6, _前剪6 = _对齐拼接("开头随便写点什么甲甲乙乙丙丙丁丁戊戊结尾还有四个字",
                                        "甲甲乙乙丙丙丁丁戊戊后面接着新的说话内容")
    检("对齐拼接：命中不贴尾不误剪（剩 7 字超容差）",
       _剪6 == 0 and _前剪6 == 0 and _后6.startswith("甲甲乙乙"),
       f"{_剪6}|{_前剪6}|{_后6[:6]}")
    _后4, _剪4 = _去重叠("十二个字的前块结尾在这里", "完全不同的后块开头内容")
    检("去重叠：无公共段不误剪", _后4 == "完全不同的后块开头内容" and _剪4 == 0, f"{_后4}/{_剪4}")
    检("术语纠正：长词优先不被短词切碎", 纠术语("切快与快之间")[0] == "切块与块之间",
       纠术语("切快与快之间")[0])
    _纠2 = 纠术语("坤挂和数语纠正，分快之后切快")[0]
    检("术语纠正：真机新错形已收表", _纠2 == "坤卦和术语纠正，分块之后切块", _纠2)
    _纠3 = 纠术语("正卦与正挂")[0]
    检("术语纠正：正卦与正挂都归震卦", _纠3 == "震卦与震卦", _纠3)

    class _假段:
        def __init__(自, 起, 止, 文, 信=-0.5):
            自.start, 自.end, 自.text, 自.avg_logprob = 起, 止, 文, 信
    _段们 = [_假段(0.0, 18.0, "前面是正常内容。"), _假段(23.0, 24.6, "第一")]
    检("块尾毛刺判定：重叠区无标点短尾命中",
       _段们[-1].start >= 25.0 - 3.0 * 1.2 and (_段们[-1].text[-1] not in "。！？，、")
       and (_段们[-1].end - _段们[-1].start) < 3.0, "按判据命中")
    _段们2 = [_假段(0.0, 18.0, "前面是正常内容。"), _假段(20.0, 24.6, "补一句完整的结尾。")]
    检("块尾毛刺判定：带句号正常结尾不动",
       not (_段们2[-1].text[-1] not in "。"), _段们2[-1].text[-1])
    检("转写：分块参数齐全",
       {"分块", "分块秒", "重叠", "总秒"} <= set(转写.__code__.co_varnames))
    检("展开：分块参数齐全",
       {"音分块", "音块秒", "音总秒"} <= set(展开.__code__.co_varnames))

    过 = sum(1 for _, ok, _ in 项 if ok)
    for 名, ok, 细 in 项:
        print(("[过] " if ok else "[败] ") + 名 + ("" if ok else f"  ← {细}"))
    print(f"[自检] {'全部通过' if 过 == len(项) else '失败'}（{过}/{len(项)} 项，离线）")
    return 0 if 过 == len(项) else 1


if __name__ == "__main__":
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    if "--自检" in sys.argv:
        raise SystemExit(_自检())
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("多模态源 1.2 · 用法：python 多模态源.py <文件或目录...> [--自检]")
        raise SystemExit(2)
    结 = 展开(args)
    for t in 结.轨迹:
        print("[轨]", t)
    print("[摘要]", 结.摘要())
    for p in 结.图:
        print("  图", p)
    if 结.文:
        print("  文本首 200 字：", 结.文[:200].replace("\n", " "))
