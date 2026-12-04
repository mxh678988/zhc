# -*- coding: utf-8 -*-
"""太易推理 · 接入适配层（ZHC 智能体 / 紫梅桌面 / 任意外部程序调用的唯一入口）。

设计原则
========
1. 外部只看到两个函数：生成() 与 问详情()。内部的路由、并行、律令、论衡不外泄；
2. 失败必须抛异常，绝不返回空串或占位文本（调用方据此走自愈或报错）；
3. 推理器单例复用，体质台账（主星/命宫）才能跨轮累积，这是越用越顺的前提。

两种接法
========
接法 A（推荐，最小改动）——把原模型的单次调用换成太易：

    import 接入_太易推理 as 太易
    文本 = 太易.生成(提示词, 域="乾")          # 代码类
    文本 = 太易.生成("解释一下死循环", 域="离")  # 解释类

接法 C（看图 / 看视频 / 读文档，走震卦多模态）——
    文本 = 太易.生成("这张图里的文字是什么", 图=["D:/截图/a.png"])
    文本 = 太易.生成("这个视频讲了什么", 源=["D:/视频/演示.mp4"])   # 自动抽帧入震卦
    文本 = 太易.生成("这份文档讲什么", 源=["D:/资料/说明.pdf"])     # 有文本层就取文本
    文本 = 太易.生成("这段录音说了什么", 源=["D:/录音/会议.wav"])   # 音频整条转写

接法 B（要拿置信与轨迹）——

    结果 = 太易.问详情(提示词, 域="乾")
    if 结果["需要人工"]:
        ...  # 走人工复核或换更强后端
    print(结果["答案"], 结果["论衡"]["置信"])
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional

_此目录 = os.path.dirname(os.path.abspath(__file__))
if _此目录 not in sys.path:
    sys.path.insert(0, _此目录)

from 太易推理 import 太易推理器, 推理结果, 版本  # noqa: E402


class 推理失败(RuntimeError):
    """推理未能产出可用答案。调用方应据此自愈或回报，不得吞掉。"""

    def __init__(self, 提示: str, 详情: Optional[Dict[str, Any]] = None):
        super().__init__(提示)
        self.提示 = 提示
        self.详情 = 详情 or {}


_单例: Optional[太易推理器] = None


def 取推理器(允许远程: Optional[bool] = None,
             玄机: Optional[bool] = None) -> 太易推理器:
    """单例：跨调用保留命宫与体质台账；显式改配置时才重建。"""
    global _单例
    if _单例 is None:
        _单例 = 太易推理器(允许远程=允许远程, 玄机=bool(玄机))
    return _单例


def 重置(允许远程: Optional[bool] = None, 玄机: Optional[bool] = None) -> 太易推理器:
    """重建单例（切换云端开关、清空命宫时用）。"""
    global _单例
    _单例 = 太易推理器(允许远程=允许远程, 玄机=bool(玄机))
    return _单例


def 生成(问: str, 域: Optional[str] = None, 预算: int = 8000, 已用: int = 0,
         温度: float = 0.3, 上限: int = 1200,
         图: Optional[List[str]] = None,
         源: Optional[List[str]] = None,
         帧数: int = 6, 页数: int = 3,
         音轨: bool = True, 音模型: str = "", 音轨秒: float = 0.0) -> str:
    """要一段答案（失败即抛 推理失败）。

    域留空则由八卦自动判定；给 图 则强制走震卦；
    给 源（视频/音频/PDF/图片混合）会先展开成帧、音轨文本与文档文本再推理：
    视频抽帧上限 帧数、PDF 取页上限 页数、音轨只转前 音轨秒 秒（0 用默认 600），
    音轨=False 时视频只抽帧不转写；缺语音模型只跳过音轨，画面与文本照常分析。
    """
    结果 = 取推理器().推理(问, 域=域, 预算=预算, 已用=已用,
                          温度=温度, 上限=上限, 图=图,
                          源=源, 帧数=帧数, 页数=页数,
                          音轨=音轨, 音模型=音模型, 音轨秒=音轨秒)
    if not 结果.成:
        raise 推理失败(结果.提示, 结果.to_dict())
    return 结果.答案


def 问详情(问: str, 域: Optional[str] = None, 预算: int = 8000, 已用: int = 0,
           温度: float = 0.3, 上限: int = 1200,
           图: Optional[List[str]] = None,
           源: Optional[List[str]] = None,
           帧数: int = 6, 页数: int = 3,
           音轨: bool = True, 音模型: str = "", 音轨秒: float = 0.0) -> Dict[str, Any]:
    """要完整判定（答案/卦/仪/水位/律令/论衡/轨迹），不抛异常。"""
    return 取推理器().推理(问, 域=域, 预算=预算, 已用=已用,
                          温度=温度, 上限=上限, 图=图,
                          源=源, 帧数=帧数, 页数=页数,
                          音轨=音轨, 音模型=音模型, 音轨秒=音轨秒).to_dict()


def 生成可运行(需求: str, 轮数: int = 3, 限时: int = 15,
               输出目录: Optional[str] = None,
               允许远程: Optional[bool] = None) -> Dict[str, Any]:
    """代码域端到端闭环：生成 → 语法预处理修补 → ZHC 编译 → 实跑 → 中文报错回灌。

    这是「编译器回灌闭环」对外唯一入口。成功才算成功：
    返回 {"成功": True, "代码": ..., "文件": ..., "输出": ..., "轮次": ..., "轨迹": [...]}；
    多轮仍不收敛则抛 推理失败，附终错与轨迹，绝不把跑不通的代码当结果返回。
    """
    if 允许远程 is not None:
        重置(允许远程=允许远程)
    try:
        import 收敛环 as 环  # 延迟导入：避免与收敛环的顶层导入互相套住
    except Exception as 错:  # noqa: BLE001
        raise 推理失败(f"收敛环不可用：{type(错).__name__}: {错}") from 错
    结果 = 环.收敛(需求, 轮数=轮数, 限时=限时, 输出目录=输出目录)
    if not 结果.get("成功"):
        raise 推理失败(
            f"ZHC 闭环 {结果.get('轮次')} 轮未收敛：{结果.get('终错', '')}".strip(),
            {"需求": 需求, "轨迹": 结果.get("轨迹"), "最后代码": 结果.get("代码")})
    return 结果


def 可生成(问: str, 域: Optional[str] = None) -> bool:
    """只问能不能跑（不实际调用）：用于开工前体检。"""
    推理器 = 取推理器()
    卦 = 域 or "乾"
    return any(b.就绪(推理器.允许远程)[0] and b.匹配(卦)
               for b in 推理器.后端表)


def 体检() -> Dict[str, Any]:
    return 取推理器().状态()


__all__ = ["生成", "问详情", "生成可运行", "可生成", "体检", "重置", "取推理器",
           "推理失败", "版本"]


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass

    print(f"太易推理 {版本} · 适配层自检")
    状态 = 体检()
    就绪 = [b["名"] for b in 状态["后端"] if b["就绪"]]
    print(f"就绪后端：{'、'.join(就绪) if 就绪 else '无（请先 ollama serve）'}")
    try:
        答案 = 生成("用一句话说明太易推理模块的定位", 域="离")
        print("生成成功：", 答案[:80])
    except 推理失败 as 错:
        print("生成失败（这是显性失败，不是空答案）：", 错.提示)
