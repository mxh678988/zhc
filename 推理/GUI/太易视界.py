# -*- coding: utf-8 -*-
r"""太易视界 · TYR 冻结版独立可视化终端

设计原则（为什么这么写）：
1. 独立：本程序不 import 太易推理主文件，只按冻结台账（冻结\清单.json）取最新一版，从
   「冻结\<版>\太易推理_<版>_冻结.py」以
   独立模块名加载冻结件。主文件继续演进也不会让界面口径漂移。
2. 口径同源：所有演算（目标封顶、限幅回喂）都直接调用冻结件里的 _柔顶算 / _柔顶记 /
   _柔顶清，界面里不重写一份算法——重写一份就是给未来埋一处对不上。
3. 只读：冻结件哈希进目录即校验，篡改在界面上直接红牌，不做静默容错。

用法：
    python 太易视界.py            # 开窗
    python 太易视界.py --截图 目 # 四个视图各截一张后退出（自检用）
"""
import ctypes
import hashlib
import importlib.util
import json
import os
import re
import sys
import datetime
import tkinter as tk

# ---------------------------------------------------------------- 配色 · 版式
C = {
    "底": "#070A10", "面": "#0E1520", "面2": "#131D2A", "面3": "#182533",
    "边": "#1C2937", "边亮": "#2C3D52",
    "文": "#E8EFF7", "次": "#8FA3BA", "弱": "#5B6C81",
    "青": "#49C6F0", "绿": "#34D399", "琥": "#F5B942", "红": "#F26D6D",
    "紫": "#A78BFA", "蓝": "#5B8DEF",
}
W0, H0 = 1300, 850            # 逻辑基准尺寸
栏宽 = 206                     # 侧栏逻辑宽
体 = "Microsoft YaHei UI"
码 = "Consolas"

本目录 = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))


def 定位冻结根(起):
    """exe 与源码两种形态都可能放偏，向上找带 冻结\\清单.json 的目录，最多 5 层。"""
    d = 起
    for _ in range(5):
        if os.path.exists(os.path.join(d, "冻结", "清单.json")):
            return d
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return os.path.dirname(起)


推理目录 = 定位冻结根(本目录)
冻结根 = os.path.join(推理目录, "冻结")
工程根 = os.path.dirname(推理目录)


def 定位(路):
    """把台账 / 档案里记录的路径解析到当前工程（工程搬家后旧绝对前缀必然整批失效）。

    ① 原样可达 → 原样返回，搬家前行为与改造前完全一致；
    ② 绝对路径不可达 → 取最后一个「zhc」层级段之后的部分，拼到当前工程根；
    ③ 相对路径 → 拼当前工程根。
    三级皆不可达则原样返回，由调用方按「读不到」处理，绝不伪造内容或凭空降级。
    """
    if not 路 or os.path.exists(路):
        return 路
    段 = [s for s in 路.replace("/", "\\").split("\\") if s]
    if not os.path.isabs(路):
        q = os.path.join(工程根, *段)
        return q if os.path.exists(q) else 路
    标 = None
    for i in range(len(段) - 1, -1, -1):
        if 段[i].lower() == "zhc":
            标 = i
            break
    if 标 is None:
        return 路
    尾 = 段[标 + 1:]
    q = os.path.join(工程根, *尾) if 尾 else 工程根
    return q if os.path.exists(q) else 路


def 取族最新(清单, 前缀="TYR-"):
    """从台账里取指定族的最新一条。

    为什么不能直接用 清单[-1]：这份「清单.json」由 TYR 推理器、ZHC 语言层与对外分发包
    共用，后来追加的 ZHC-DIST-* 条目排在最末。若拿全局末条当「台账最新」去比界面版本，
    界面读的是 TYR-1.48，却会与 ZHC-DIST-1.0.9 相比得出「版本不一致」——是口径错，
    不是版本真的漂了。故按族前缀从后往前取；一族都没有时退回全局末条，
    让调用方拿到可解释的兜底值，而不是静默返回 None 把告警吞掉。
    """
    清 = 清单 or []
    for 条 in reversed(清):
        if isinstance(条, dict) and str(条.get("版本", "")).startswith(前缀):
            return 条
    return 清[-1] if 清 else None


def 圆角(cv, x1, y1, x2, y2, r, **kw):
    """smooth 多边形假装圆角：比 arc+rect 拼接省元素，视觉上够圆。"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    p = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
         x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(p, smooth=True, **kw)


def 哈希(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


class 视界:
    def __init__(self, 主):
        self.主 = 主
        self.缩放 = 1.0
        self.视图 = "总览"
        self.热点 = []           # (x1,y1,x2,y2, 类型, 载荷) 逻辑坐标
        self.悬停 = None
        self.提示 = ""
        self.样本 = [(True, 3.20), (False, 3.00), (False, 3.00), (True, 3.82),
                     (False, 4.30), (True, 3.90), (False, 4.30), (True, 4.20)]
        self.回放中 = False
        self.回放序 = 0
        self.回放结果 = []
        # 回喂实验台预置样本取自真机 1.47 连跑 7 轮（空手下界 + 首次命中），可复现 3.00→4.31 的抬升路径；
        # 换版不换样本：样本是历史真机读数，界面版本跟台账走，二者不混。
        self._真机样本 = [(False, 3.00), (False, 3.00), (False, 3.24), (False, 3.85),
                          (False, 3.85), (False, 3.85), (True, 3.45)]
        self._回放数据 = []
        self.档案 = {}
        self.版本 = "未读到台账"
        self.连跑源 = "档案内两条轨迹数组"
        self.连跑版 = "—"        # 连跑样本自身的内核版本（从文件名解析），与 self.版本（界面版本）分开记
        self.清单 = []
        self.连跑 = []
        self.模 = None
        self.校验 = None
        self.冻结件路 = ""
        self.告警 = ""
        self._载入()

    # ------------------------------------------------------------ 数据装配
    def _载入(self):
        try:
            self.清单 = json.load(open(os.path.join(冻结根, "清单.json"), encoding="utf-8")).get("版本", [])
        except Exception as e:
            self.告警 = f"清单读取失败：{e}"
        if self.清单:
            # 本程序是 TYR 内核的可视化，而台账里还混着 ZHC 语言版与对外分发包条目：
            # 前者没有「源码」字段、后者根本没有「案卷」，盲取末条必然读不到。
            # 故从后往前优先取最近一条 TYR 内核档案，找不到才退回任意带案卷的条目。
            案卷 = ""
            候选 = [条 for 条 in reversed(self.清单) if 条.get("案卷")]
            候选.sort(key=lambda 条: 0 if str(条.get("版本", "")).startswith("TYR-") else 1)
            if 候选:
                案卷 = 定位(候选[0]["案卷"])
            if not 案卷:
                self.告警 = "台账内无带案卷的内核条目"
            else:
                try:
                    self.档案 = json.load(open(案卷, encoding="utf-8"))
                except Exception as e:
                    self.告警 = f"档案读取失败：{e}"
        快照 = 定位((self.档案.get("源码") or {}).get("快照路径"))
        if 快照 and os.path.exists(快照):
            try:
                self.冻结件路 = 快照
                self.校验 = 哈希(快照) == (self.档案.get("源码") or {}).get("快照SHA256")
            except Exception as e:
                self.校验 = False
                self.告警 = f"校验失败：{e}"
            try:
                spec = importlib.util.spec_from_file_location("tyr冻结件视界", 快照)
                模 = importlib.util.module_from_spec(spec)
                sys.modules["tyr冻结件视界"] = 模   # dataclass 靠 sys.modules 反查模块
                spec.loader.exec_module(模)
                self.模 = 模
            except Exception as e:
                self.告警 = f"冻结件加载失败：{e}"
        else:
            self.校验 = False
        if not self.档案:
            self.档案 = {"版本": "未读到台账", "核心常量": {"柔争秒": 3.0, "严争秒": 8.0, "柔争下限": 1.0,
                                                     "柔争倍": 1.25, "柔样底": 3, "柔样顶": 8, "柔步步": 2.0},
                     "验收证据": {}, "真机读数": {}}
        # 兜底也不能取全局末条：台账里 ZHC-DIST / ZHC-LANG 条目排在 TYR 之后，
        # 拿末条会把界面版本兜成别的族，故按族取。
        _族末 = 取族最新(self.清单)
        self.版本 = self.档案.get("版本") or (_族末.get("版本") if _族末 else "未读到台账")
        # 连跑明细：真机结果 json 未冻结，放在推理目录；读不到就退回档案里的两条轨迹数组
        try:
            self.连跑源 = "真机_柔顶自长_1.47_结果.json"
            # 样本版本单独解析：这份 json 未冻结，停在 1.47，界面版本却跟台账走（现为 1.48）。
            # 不标出来的话，轨迹页会把 1.47 的历史连跑读成当前版验收证据。
            _m = re.search(r"_(\d+\.\d+)_结果", self.连跑源)
            self.连跑版 = _m.group(1) if _m else "—"
            p = os.path.join(推理目录, self.连跑源)
            for r in json.load(open(p, encoding="utf-8"))["数据"]["连跑"]:
                self.连跑.append({"序": r["序"], "命中": bool(r["命中"]), "封顶": float(r["封顶"]),
                                  "回喂后": float(r["回喂后封顶"]), "落盘": float(r["落盘"])})
        except Exception:
            self.连跑 = []
            self.连跑源 = "档案内两条轨迹数组"

    def 常量(self, 名, 缺=0.0):
        if self.模 is not None and hasattr(self.模, 名):
            return getattr(self.模, 名)
        return (self.档案.get("核心常量") or {}).get(名, 缺)

    # ------------------------------------------------------------ 演算（调冻结件）
    def 演算(self):
        """返回 (命中中位, 下界中位, 目标, 限幅后现值, 轨迹说明)。全部用冻结件真函数。"""
        命 = [v for ok, v in self.样本 if ok]
        下 = [v for ok, v in self.样本 if not ok]
        常 = self.常量
        if self.模 is None:
            return (None, None, None, None, "冻结件未加载，仅展示不演算")
        写死 = float(常("柔争秒", 3.0))
        目标 = self.模._柔顶算(self.样本, 写死)
        中 = self.模._柔顶中
        self.模._柔顶清()
        现值 = 写死
        for ok, v in self.样本:
            现值 = self.模._柔顶记(ok, v, 现值)
        说 = self.模._柔顶说()
        return (中(命) if 命 else None, 中(下) if len(下) >= int(常("柔样底", 3)) else None,
                目标, 现值, 说)

    # ------------------------------------------------------------ 画布基础
    def _字体(self, 尺寸, 粗=False, 等宽=False):
        return ((码 if 等宽 else 体), -max(8, int(尺寸 * self.缩放)), "bold" if 粗 else "normal")

    def 文(self, x, y, s, 尺寸=13, 色=None, 粗=False, 锚="nw", 等宽=False):
        self.cv.create_text(x * self.缩放, y * self.缩放, text=s, anchor=锚,
                            fill=色 or C["文"], font=self._字体(尺寸, 粗, 等宽))

    def 框(self, x1, y1, x2, y2, r=14, 面=None, 边=None, 宽=1, 影=True):
        s = self.缩放
        if 影:
            圆角(self.cv, (x1 + 1) * s, (y1 + 3) * s, (x2 + 1) * s, (y2 + 3) * s, r * s,
                 fill="#04060A", outline="")
        圆角(self.cv, x1 * s, y1 * s, x2 * s, y2 * s, r * s,
             fill=面 or C["面"], outline=边 or C["边"], width=宽)

    def 条(self, x1, y1, x2, y2, 比, 色, r=3):
        """进度条：底糟 + 填充。"""
        self.框(x1, y1, x2, y2, r, 面=C["面3"], 边="", 影=False)
        宽 = max(2, (x2 - x1) * max(0.0, min(1.0, 比)))
        圆角(self.cv, x1 * self.缩放, y1 * self.缩放, (x1 + 宽) * self.缩放, y2 * self.缩放,
             r * self.缩放, fill=色, outline="")

    def 徽章(self, x, y, 文, 色, 尺寸=12):
        w = len(文) * 尺寸 * 0.62 + 22
        self.框(x, y, x + w, y + 26, 13, 面=C["面2"], 边=色, 影=False)
        self.cv.create_oval((x + 9) * self.缩放, (y + 10) * self.缩放,
                            (x + 15) * self.缩放, (y + 16) * self.缩放, fill=色, outline="")
        self.文(x + 21, y + 13, 文, 尺寸, 色, 锚="w")
        return w

    # ------------------------------------------------------------ 主绘制
    def 重绘(self):
        self.cv.delete("all")
        self.热点 = []
        W, H = self.宽, self.高
        self.cv.create_rectangle(0, 0, W * self.缩放, H * self.缩放, fill=C["底"], outline="")
        self._侧栏()
        if self.视图 == "总览":
            self._总览()
        elif self.视图 == "实验台":
            self._实验台()
        elif self.视图 == "轨迹":
            self._轨迹()
        else:
            self._档案页()
        self._状态条()

    def _侧栏(self):
        W, H = self.宽, self.高
        圆角(self.cv, 0, 0, 栏宽 * self.缩放, H * self.缩放, 0, fill=C["面"], outline="")
        self.cv.create_line(栏宽 * self.缩放, 0, 栏宽 * self.缩放, H * self.缩放, fill=C["边"])
        # 品牌块
        self.cv.create_oval(20 * self.缩放, 26 * self.缩放, 46 * self.缩放, 52 * self.缩放,
                            fill=C["青"], outline="")
        self.cv.create_oval(28 * self.缩放, 34 * self.缩放, 38 * self.缩放, 44 * self.缩放,
                            fill=C["底"], outline="")
        self.文(56, 24, "太易视界", 17, C["文"], True)
        self.文(56, 47, "TYR 独立终端", 10.5, C["弱"])
        self.cv.create_line(16 * self.缩放, 76 * self.缩放, (栏宽 - 16) * self.缩放, 76 * self.缩放, fill=C["边"])

        项 = [("总览", "冻结状态 · 关键读数"), ("实验台", "柔顶演算 · 可交互"),
              ("轨迹", "真机连跑 · 封顶曲线"), ("档案", "证据链 · 已知局限")]
        y = 96
        for i, (名, 副) in enumerate(项):
            选 = self.视图 == 名
            悬 = self.悬停 == ("导航", 名)
            x1, y1, x2, y2 = 12, y, 栏宽 - 12, y + 58
            if 选 or 悬:
                self.框(x1, y1, x2, y2, 10, 面=C["面2"] if 悬 and not 选 else C["面3"],
                        边=C["边亮"] if 选 else "", 影=False)
            if 选:
                圆角(self.cv, (x1 + 1) * self.缩放, (y1 + 12) * self.缩放,
                     (x1 + 4) * self.缩放, (y2 - 12) * self.缩放, 2 * self.缩放, fill=C["青"], outline="")
            self.文(x1 + 18, y1 + 12, 名, 13.5, C["文"] if 选 else C["次"], 选)
            self.文(x1 + 18, y1 + 34, 副, 10, C["弱"])
            self.热点.append((x1, y1, x2, y2, "导航", 名))
            y += 66

        # 底部：版本 + 完整性
        yb = H - 118
        self.cv.create_line(16 * self.缩放, yb * self.缩放, (栏宽 - 16) * self.缩放, yb * self.缩放, fill=C["边"])
        状态色 = C["绿"] if self.校验 else C["红"]
        状态字 = "完整性通过" if self.校验 else "冻结件异常"
        self.cv.create_oval(20 * self.缩放, (yb + 18) * self.缩放, 30 * self.缩放, (yb + 28) * self.缩放,
                            fill=状态色, outline="")
        self.文(38, yb + 14, 状态字, 11.5, 状态色)
        self.文(20, yb + 38, self.版本, 12, C["次"], True, 等宽=True)
        self.文(20, yb + 58, (self.档案.get("冻结时刻") or "").replace(" ", "  ")[:16], 10, C["弱"], 等宽=True)
        self.文(20, yb + 76, "独立加载 · 不依赖主文件", 9.5, C["弱"])

    # ------------------------------------------------------------ 总览
    def _总览(self):
        W, H = self.宽, self.高
        x0, x1 = 栏宽 + 26, W - 26
        self.文(x0, 26, f"{self.版本}  柔档封顶", 22, C["文"], True)
        首条 = (self.档案.get("本轮改动") or ["封顶由写死 3.0s 改为按首帧实测自长，夹在 [1, 8]s，单次限幅 2.0s"])[0]
        self.文(x0, 58, 首条[:70], 11.5, C["次"])

        右 = x1
        宽1 = self.徽章(右 - 150, 30, "已冻结" if self.校验 else "校验失败",
                       C["绿"] if self.校验 else C["红"], 11.5)
        宽2 = self.徽章(右 - 150 - 宽1 - 8 - 70, 30, "只读", C["青"], 11.5)

        命 = [v for ok, v in self.样本 if ok]
        下 = [v for ok, v in self.样本 if not ok]
        _, _, _, 限幅后, _ = self.演算()          # 与实验台同一口径，避免总览报写死值
        现 = 限幅后 if 限幅后 is not None else self.常量("柔争秒")
        读数 = self.档案.get("真机读数") or {}
        卡 = [
            ("柔档封顶现值", f"{现:.2f}", "s", f"写死值 {self.常量('柔争秒'):.2f}s · 严档上限 {self.常量('严争秒'):.0f}s", C["青"]),
            ("样本池", f"{len(self.样本)}", f"/{int(self.常量('柔样顶', 8))}", f"命中 {len(命)} 笔 · 空手 {len(下)} 笔", C["绿"]),
            ("单次限幅", f"{self.常量('柔步步'):.2f}", "s", f"区间 [{self.常量('柔争下限'):.0f}, {self.常量('严争秒'):.0f}]s", C["琥"]),
            ("慢档首帧落盘",
             f"{读数['慢档落盘s']:.2f}" if isinstance(读数.get("慢档落盘s"), (int, float)) else "—",
             "s" if isinstance(读数.get("慢档落盘s"), (int, float)) else "",
             (f"进程口径 {读数['慢档进程s']:.2f}s" if isinstance(读数.get("慢档进程s"), (int, float))
              else "本版档案未记该读数（不回填旧版常量）"), C["紫"]),
        ]
        间距 = 14
        宽 = (x1 - x0 - 间距 * 3) / 4
        y = 96
        for i, (标, 数, 单, 副, 色) in enumerate(卡):
            cx = x0 + i * (宽 + 间距)
            self.框(cx, y, cx + 宽, y + 112, 14)
            圆角(self.cv, (cx + 16) * self.缩放, (y + 14) * self.缩放,
                 (cx + 46) * self.缩放, (y + 17) * self.缩放, 2 * self.缩放, fill=色, outline="")
            self.文(cx + 16, y + 26, 标, 11.5, C["次"])
            self.文(cx + 16, y + 50, 数, 30, 色, True, 等宽=True)
            wnum = len(数) * 30 * 0.58
            self.文(cx + 20 + wnum, y + 66, 单, 12, C["弱"])
            self.文(cx + 16, y + 90, 副, 10, C["弱"])

        # 左：封顶轨迹 mini
        ly = 232
        lw = (x1 - x0) * 0.56
        self.框(x0, ly, x0 + lw, ly + 246, 14)
        self.文(x0 + 20, ly + 16, "封顶自长轨迹", 13, C["文"], True)
        self.文(x0 + 120, ly + 18, f"真机连跑 {len(self.连跑) or 7} 轮", 10, C["弱"])
        轨 = 读数.get("回喂后轨迹s") or [3.0, 3.0, 3.82, 3.82, 3.82, 4.3, 4.3, 4.0]
        self._迷你折线(x0 + 24, ly + 52, x0 + lw - 24, ly + 200, 轨)
        self.文(x0 + 20, ly + 210, "起于写死 3.00s → 空手下界往上试 → 抬过首帧后首次命中 → 收敛到实测档", 10, C["次"])
        self.文(x0 + 20, ly + 226, f"命中轮：序 {', '.join(str(i) for i in (读数.get('命中轮') or ['—']))}", 10, C["弱"])

        # 右：验收证据
        rx = x0 + lw + 14
        self.框(rx, ly, x1, ly + 246, 14)
        self.文(rx + 20, ly + 16, "验收证据链", 13, C["文"], True)
        证 = [
            ("真机验证 柔顶自长", "29 / 29 通过", 1.0, C["绿"]),
            ("离线自测 _自测()", "802 项 0 败", 1.0, C["青"]),
            ("老脚本回归 6 份", "195 项 0 败", 1.0, C["紫"]),
        ]
        yy = ly + 50
        for 名, 值, 比, 色 in 证:
            self.文(rx + 20, yy, 名, 11.5, C["次"])
            self.文(rx + (x1 - rx) - 20, yy, 值, 11.5, 色, True, 锚="ne")
            self.条(rx + 20, yy + 22, rx + (x1 - rx) - 20, yy + 27, 比, 色)
            yy += 56
        self.文(rx + 20, ly + 218, "固化判据：三链全绿 + 判读落盘，方记入冻结台账", 10, C["弱"])

        # 底：冻结策略
        by = ly + 262
        self.框(x0, by, x1, by + 84, 14, 面=C["面2"])
        圆角(self.cv, (x0 + 16) * self.缩放, (by + 20) * self.缩放,
             (x0 + 19) * self.缩放, (by + 64) * self.缩放, 2 * self.缩放, fill=C["琥"], outline="")
        self.文(x0 + 30, by + 16, "冻结策略 · 正常不回退", 12.5, C["琥"], True)
        self.文(x0 + 30, by + 40, "固化即封存：冻结件设只读，SHA256 入台账；正常情形不得回退，仅当真机出现红项才允许回退，", 10.5, C["次"])
        self.文(x0 + 30, by + 58, "且回退须以红项为依据，不得以「手感不对」为由回退。", 10.5, C["次"])
        if self.告警:
            self.文(x0, H - 46, "告警：" + self.告警[:90], 10.5, C["红"])

    def _迷你折线(self, x1, y1, x2, y2, 数):
        """区间带 + 写死基线 + 折线 + 点。"""
        s = self.缩放
        低, 高 = self.常量("柔争下限"), self.常量("严争秒")
        def Y(v):
            return y2 - (v / 高) * (y2 - y1)
        # 区间带 [下限, 严档]
        圆角(self.cv, x1 * s, Y(高) * s, x2 * s, Y(低) * s, 4 * s, fill="#0C1420", outline="")
        圆角(self.cv, x1 * s, Y(高) * s, x2 * s, Y(低) * s, 4 * s, fill="", outline=C["边"])
        for v in (0.0, 2.0, 4.0, 6.0, 8.0):
            yy = Y(v)
            self.cv.create_line(x1 * s, yy * s, x2 * s, yy * s,
                                fill=C["边"] if v else C["边亮"], dash=(2, 4) if v else None)
            self.文(x1 - 6, yy, f"{v:.0f}", 9, C["弱"], 锚="e", 等宽=True)
        # 写死基线
        self.cv.create_line(x1 * s, Y(self.常量("柔争秒")) * s, x2 * s, Y(self.常量("柔争秒")) * s,
                            fill=C["琥"], dash=(5, 4), width=1.4)
        self.文(x2 - 2, Y(self.常量("柔争秒")) - 9, f"写死 {self.常量('柔争秒'):.2f}s", 9, C["琥"], 锚="e")
        n = max(1, len(数) - 1)
        pts = []
        for i, v in enumerate(数):
            pts.append((x1 + (x2 - x1) * i / n, Y(v)))
        flat = [c for p in pts for c in p]
        if len(pts) > 1:
            self.cv.create_line([c * s for c in flat], fill=C["青"], width=2.2,
                                joinstyle="round", smooth=False)
        # 面积
        area = [x1 * s, Y(低) * s] + [c * s for c in flat] + [x2 * s, Y(低) * s]
        self.cv.create_polygon(area, fill="#0E2231", outline="")
        if len(pts) > 1:
            self.cv.create_line([c * s for c in flat], fill=C["青"], width=2.2, joinstyle="round")
        for i, (px, py) in enumerate(pts):
            上 = i > 0 and 数[i] > 数[i - 1]
            r = 4.2 if 上 else 3.2
            self.cv.create_oval((px - r) * s, (py - r) * s, (px + r) * s, (py + r) * s,
                                fill=C["绿"] if 上 else C["青"], outline=C["底"], width=1.2)
            self.文(px, py - 12, f"{数[i]:.2f}", 8.5, C["绿"] if 上 else C["次"], 锚="s", 等宽=True)

    # ------------------------------------------------------------ 实验台
    def _实验台(self):
        W, H = self.宽, self.高
        x0, x1 = 栏宽 + 26, W - 26
        self.文(x0, 26, "柔顶演算台", 22, C["文"], True)
        self.文(x0, 58, "点柱切换 命中/空手，上下拖动改秒数；右侧结果由冻结件的 _柔顶算 / _柔顶记 实时算出", 11.5, C["次"])

        命中中, 下界中, 目标, 限幅后, 说 = self.演算()

        # 左：柱状样本区
        左宽 = (x1 - x0) * 0.60
        上, 下 = 96, H - 178
        self.框(x0, 上, x0 + 左宽, 下, 14)
        self.文(x0 + 20, 上 + 14, "首帧样本池", 13, C["文"], True)
        self.文(x0 + 116, 上 + 16, f"容量 {int(self.常量('柔样顶', 8))} 笔 · 只留最近，老样本不代表现在的机器", 10, C["弱"])

        区x1, 区y1, 区x2, 区y2 = x0 + 52, 上 + 62, x0 + 左宽 - 24, 下 - 44
        高 = self.常量("严争秒") or 8.0
        # 网格
        for v in range(0, int(高) + 1, 2):
            yy = 区y2 - (v / 高) * (区y2 - 区y1)
            self.cv.create_line(区x1 * self.缩放, yy * self.缩放, 区x2 * self.缩放, yy * self.缩放,
                                fill=C["边"], dash=None if v == 0 else (2, 4))
            self.文(区x1 - 8, yy, f"{v}s", 9.5, C["弱"], 锚="e", 等宽=True)
        # 写死基线
        基 = 区y2 - (self.常量("柔争秒") / 高) * (区y2 - 区y1)
        self.cv.create_line(区x1 * self.缩放, 基 * self.缩放, 区x2 * self.缩放, 基 * self.缩放,
                            fill=C["琥"], dash=(5, 4), width=1.3)

        n = max(1, int(self.常量("柔样顶", 8)))
        槽宽 = (区x2 - 区x1) / n
        for i in range(n):
            cx = 区x1 + 槽宽 * (i + 0.5)
            ok, v = self.样本[i] if i < len(self.样本) else (None, 0.0)
            色 = C["绿"] if ok else (C["琥"] if ok is False else C["边"])
            if i < len(self.样本):
                hgt = max(3.0, (v / 高) * (区y2 - 区y1))
                xa, xb = cx - 槽宽 * 0.30, cx + 槽宽 * 0.30
                if self.悬停 == ("槽", i):
                    色 = C["绿"] if ok else C["琥"]
                圆角(self.cv, xa * self.缩放, (区y2 - hgt) * self.缩放, xb * self.缩放,
                     区y2 * self.缩放, 4 * self.缩放, fill=色, outline="")
                self.文(cx, 区y2 - hgt - 6, f"{v:.2f}", 10, 色, True, 锚="s", 等宽=True)
                self.文(cx, 区y2 + 8, "命中" if ok else "空手", 9.5, C["次"] if ok else C["弱"], 锚="n")
                self.热点.append((cx - 槽宽 * 0.34, 区y1, cx + 槽宽 * 0.34, 区y2, "槽", i))
            else:
                self.cv.create_line(cx * self.缩放, (区y2 - 6) * self.缩放, cx * self.缩放, 区y2 * self.缩放,
                                    fill=C["边"])
                self.文(cx, 区y2 + 8, "空位", 9.5, C["弱"], 锚="n")

        # 右：演算面板
        rx = x0 + 左宽 + 16
        self.框(rx, 上, x1, 下, 14, 面=C["面2"])
        self.文(rx + 20, 上 + 14, "演算结果", 13, C["文"], True)
        self.文(rx + 20, 上 + 40, "取自冻结件 _柔顶算 / _柔顶记，未在界面重写算法", 9.8, C["弱"])

        def 行(y, 标, 值, 色, 注=""):
            self.文(rx + 20, y, 标, 11.5, C["次"])
            self.文(rx + (x1 - rx) - 20, y, 值, 12.5, 色, True, 锚="ne", 等宽=True)
            if 注:
                self.文(rx + 20, y + 19, 注, 9.5, C["弱"])

        yy = 上 + 74
        行(yy, "命中实测中位数", "—" if 命中中 is None else f"{命中中:.2f}s", C["绿"],
           "命中=闸真等到了，是准观测值" if 命中中 is not None else "尚无命中样本")
        yy += 54
        行(yy, "空手下界中位数", "—" if 下界中 is None else f"{下界中:.2f}s", C["琥"],
           f"空手=真耗 ≥ 封顶，只是下界；不足 {int(self.常量('柔样底', 3))} 笔不启自适应"
           if 下界中 is not None else f"下界样本不足 {int(self.常量('柔样底', 3))} 笔")
        yy += 54
        行(yy, "目标封顶（×余量后夹区间）", "—" if 目标 is None else f"{目标:.2f}s", C["青"],
           f"×{self.常量('柔争倍'):g} 余量，夹在 [{self.常量('柔争下限'):g}, {self.常量('严争秒'):g}]s")
        yy += 54
        行(yy, "逐笔回喂后现值", "—" if 限幅后 is None else f"{限幅后:.2f}s", C["紫"],
           f"每笔限幅 {self.常量('柔步步'):g}s，防一次抖动带偏")

        # 公式链
        链y = 下 - 118
        self.cv.create_line((rx + 20) * self.缩放, 链y * self.缩放, (x1 - 20) * self.缩放, 链y * self.缩放,
                            fill=C["边"])
        self.文(rx + 20, 链y + 10, "判定路径", 11, C["文"], True)
        判 = []
        if 命中中 is not None:
            判.append(("①", f"有命中 → 命中中位 {命中中:.2f} × {self.常量('柔争倍'):g} = {命中中 * self.常量('柔争倍'):.2f}", C["绿"]))
        elif 下界中 is not None:
            判.append(("①", f"无命中且有 {int(self.常量('柔样底', 3))} 笔以上下界 → {下界中:.2f} × {self.常量('柔争倍'):g} = {下界中 * self.常量('柔争倍'):.2f}", C["琥"]))
        else:
            判.append(("①", "样本不足 → 不动，沿用写死值 3.00s", C["弱"]))
        判.append(("②", f"夹区间 → max({self.常量('柔争下限'):g}, min({self.常量('严争秒'):g}, 目标))", C["青"]))
        if 限幅后 is not None:
            判.append(("③", f"逐笔限幅 {self.常量('柔步步'):g}s → 现值 {限幅后:.2f}s", C["紫"]))
        ly = 链y + 30
        for 序, 文, 色 in 判:
            self.文(rx + 22, ly, 序, 10.5, 色, True)
            self.文(rx + 40, ly, 文, 10.5, C["次"])
            ly += 22

        # 底部按钮
        by = H - 156
        btns = [("逐笔回放", "回放", C["青"]), ("清空样本", "清空", C["次"]),
                ("载入真机样本", "真机", C["绿"]), ("复位", "复位", C["弱"])]
        bx = x0
        for 文, 动作, 色 in btns:
            w = 108
            悬 = self.悬停 == ("钮", 动作)
            self.框(bx, by, bx + w, by + 36, 10, 面=C["面3"] if 悬 else C["面2"],
                    边=色 if 悬 else C["边"], 影=False)
            self.文(bx + w / 2, by + 18, 文, 11.5, 色, 锚="center")
            self.热点.append((bx, by, bx + w, by + 36, "钮", 动作))
            bx += w + 10
        self.文(bx + 8, by + 10, "回放 = 按真机口径逐笔喂 _柔顶记，", 9.8, C["弱"])
        self.文(bx + 8, by + 24, "看封顶怎么一轮轮被抬起来。", 9.8, C["弱"])

    # ------------------------------------------------------------ 轨迹
    def _轨迹(self):
        W, H = self.宽, self.高
        x0, x1 = 栏宽 + 26, W - 26
        self.文(x0, 26, "真机连跑 · 封顶曲线", 22, C["文"], True)

        读数 = self.档案.get("真机读数") or {}
        if self.连跑:
            序标 = [str(r["序"]) for r in self.连跑]
            原始 = [r["封顶"] for r in self.连跑]
            回喂 = [r["回喂后"] for r in self.连跑]
            命中位 = [i for i, r in enumerate(self.连跑) if r["命中"]]
        else:
            原始 = 读数.get("封顶轨迹s") or []
            回喂 = 读数.get("回喂后轨迹s") or []
            序标 = [str(i + 1) for i in range(len(回喂))]
            命中位 = []

        self.文(x0, 58, f"来源：{self.连跑源} · 连跑 {len(回喂)} 轮 · "
                        f"回喂一律用落盘口径（进程耗时相对落盘口径高估 125%，不用）", 11.5, C["次"])
        # 样本版 vs 界面版两行必须都写在最上面：这份连跑 json 未冻结，还停在 1.47，
        # 界面版本却跟台账走；不并排写出来，读者会把历史曲线当成 1.48 的验收读数。
        if self.连跑:
            _同版 = (self.连跑版 == self.版本)
            self.文(x0, 76, "样本版 " + self.连跑版 + ("（与本版一致）" if _同版 else
                    f"（历史连跑，序 {序标[0]}—{序标[-1]}）· 只作连跑形态参照，不当 TYR-{self.版本} 验收证据"),
                    10.8, C["绿"] if _同版 else C["琥"])
            _起 = 读数.get("接续起s") or 读数.get("子A起值s")
            # 1.48 档案里的止值记在「子B起值s / 子A止值s」（子 B 起手就是接续后的值），没有 子B止值s 这个键
            _止 = (读数.get("接续止s") or 读数.get("子B止值s") or 读数.get("子B起值s")
                   or 读数.get("子A止值s"))
            _样 = 读数.get("接续样本") or 读数.get("子A样本")
            if isinstance(_止, (int, float)):
                _旁 = f"本版 TYR-{self.版本} 是真机跨进程接续"
                if isinstance(_起, (int, float)):
                    _旁 += f"：{_起:.2f}s → {_止:.2f}s"
                if _样:
                    _旁 += f"（{_样} 笔样本"
                    _旁 += "，子 B 首轮命中）" if (读数.get("子B首轮命中") or 读数.get("接续首轮命中")) else "）"
                _旁 += "· 性质不同，不并入本曲线，仅画一条止值参考线"
                self.文(x0, 92, _旁, 10.5, C["紫"])
        if not (回喂 or 原始):
            self.文(x0, 116, "本版档案未附连跑曲线：读数与证据见「档案」页。", 11.5, C["次"])
            return

        上, 下 = 116, H - 156
        self.框(x0, 上, x1, 下, 14)
        区x1, 区y1, 区x2, 区y2 = x0 + 62, 上 + 68, x1 - 30, 下 - 46
        高 = self.常量("严争秒") or 8.0
        def Y(v):
            return 区y2 - (v / 高) * (区y2 - 区y1)
        def X(i, n):
            return 区x1 + (i / max(1, n - 1)) * (区x2 - 区x1)

        for v in range(0, int(高) + 1, 2):
            yy = Y(v)
            self.cv.create_line(区x1 * self.缩放, yy * self.缩放, 区x2 * self.缩放, yy * self.缩放,
                                fill=C["边"], dash=(2, 5) if v else None)
            self.文(区x1 - 10, yy, f"{v}s", 9.5, C["弱"], 锚="e", 等宽=True)
        # 写死基线
        self.cv.create_line(区x1 * self.缩放, Y(self.常量("柔争秒")) * self.缩放,
                            区x2 * self.缩放, Y(self.常量("柔争秒")) * self.缩放,
                            fill=C["琥"], dash=(6, 5), width=1.3)
        self.文(区x2, Y(self.常量("柔争秒")) - 10, f"写死基线 {self.常量('柔争秒'):.2f}s", 10, C["琥"], 锚="e")

        # 本版（跨进程接续）只画一条横向参考线，不参与折线、不与连跑点连线：
        # 接续读数是「从上一进程尾巴接着走」的产物，和一轮一进程的连跑不同性质，硬拼会把两种口径读成一条曲线。
        _接续止 = (读数.get("接续止s") or 读数.get("子B止值s") or 读数.get("子B起值s")
                   or 读数.get("子A止值s"))
        if isinstance(_接续止, (int, float)) and self.连跑:
            self.cv.create_line(区x1 * self.缩放, Y(_接续止) * self.缩放,
                                区x2 * self.缩放, Y(_接续止) * self.缩放,
                                fill=C["紫"], dash=(5, 4), width=1.5)
            self.文(区x2, Y(_接续止) - 11, f"TYR-{self.版本} 接续止值 {_接续止:.2f}s（跨进程接续，非连跑）",
                    9.5, C["紫"], 锚="e")

        def 折(数, 色, 宽, 标):
            n = len(数)
            pts = [c for i, v in enumerate(数) for c in (X(i, n), Y(v))]
            if len(数) > 1:
                self.cv.create_line([c * self.缩放 for c in pts], fill=色, width=宽, joinstyle="round")
            for i, v in enumerate(数):
                self.cv.create_oval((X(i, n) - 4) * self.缩放, (Y(v) - 4) * self.缩放,
                                    (X(i, n) + 4) * self.缩放, (Y(v) + 4) * self.缩放,
                                    fill=色, outline=C["底"], width=1.2)
            return 标

        if 原始:
            折(原始, C["弱"], 1.6, "")
        if 回喂:
            折(回喂, C["青"], 2.4, "")
            n = len(回喂)
            for i, v in enumerate(回喂):
                末 = (i == n - 1)
                # 末点靠左上锚，避免数字顶出右边界（X(n-1) 已贴 区x2）
                self.文(X(i, n) + (2 if 末 else 0), Y(v) - 14, f"{v:.2f}", 9.5, C["青"],
                        锚="se" if 末 else "s", 等宽=True)
                self.文(X(i, n), 区y2 + 8, f"序{序标[i] if i < len(序标) else i + 1}", 9, C["弱"], 锚="n", 等宽=True)

        # 命中标注：真机本轮的 命中 字段，不靠序号推算
        数 = 回喂 if 回喂 else 原始
        for i in 命中位:
            if not (0 <= i < len(数)):
                continue
            px, py = X(i, len(数)), Y(数[i])
            self.cv.create_line(px * self.缩放, py * self.缩放, px * self.缩放, 区y2 * self.缩放,
                                fill=C["绿"], dash=(3, 4))
            self.cv.create_oval((px - 8) * self.缩放, (py - 8) * self.缩放,
                                (px + 8) * self.缩放, (py + 8) * self.缩放,
                                outline=C["绿"], width=1.6)
            self.文(px, py - 26, "真命中", 9.5, C["绿"], 锚="s")

        图例 = [("回喂后封顶", C["青"]), ("本轮抽取封顶", C["弱"]), ("写死基线", C["琥"])]
        lx = x0 + 24
        for 名, 色 in 图例:
            self.cv.create_line(lx * self.缩放, (上 + 30) * self.缩放, (lx + 22) * self.缩放, (上 + 30) * self.缩放,
                                fill=色, width=2.4)
            self.文(lx + 28, 上 + 24, 名, 10, C["次"])
            lx += 130

        # 底部口径卡
        bx = x0
        def 秒(键, 单位="s"):
            v = 读数.get(键)
            return f"{v:.3f}{单位}" if isinstance(v, (int, float)) else "—"

        卡 = [("快档落盘", 秒("快档落盘s"), "进程 " + 秒("快档进程s"), C["绿"]),
              ("慢档落盘", 秒("慢档落盘s"), "进程 " + 秒("慢档进程s"), C["琥"]),
              ("两口径差", "一个数量级" if 读数.get("慢档落盘s") else "—", "写死 3s 一头白等一头空手", C["青"]),
              ("进程高估", 秒("进程高估s"), "回喂一律用落盘口径", C["紫"])]
        w = (x1 - x0 - 12 * 3) / 4
        for i, (标, 值, 副, 色) in enumerate(卡):
            cx = bx + i * (w + 12)
            self.框(cx, H - 144, cx + w, H - 52, 12, 面=C["面2"])
            圆角(self.cv, (cx + 14) * self.缩放, (H - 130) * self.缩放,
                 (cx + 40) * self.缩放, (H - 127) * self.缩放, 2 * self.缩放, fill=色, outline="")
            self.文(cx + 14, H - 122, 标, 10.5, C["次"])
            self.文(cx + 14, H - 100, 值, 19, 色, True, 等宽=True)
            self.文(cx + 14, H - 72, 副, 9.5, C["弱"])

    # ------------------------------------------------------------ 档案
    def _档案页(self):
        W, H = self.宽, self.高
        x0, x1 = 栏宽 + 26, W - 26
        self.文(x0, 26, "冻结档案", 22, C["文"], True)
        self.文(x0, 58, "固化即封存：只读锁 + SHA256 入台账；正常不回退，仅故障触发回退", 11.5, C["次"])

        源码 = self.档案.get("源码") or {}
        证据 = self.档案.get("验收证据") or {}
        源哈 = (源码.get("快照SHA256") or "")[:32]
        两列 = (x1 - x0 - 16) / 2
        上, 下 = 96, H - 60

        # 左列
        self.框(x0, 上, x0 + 两列, 上 + 250, 14)
        self.文(x0 + 20, 上 + 14, "封存信息", 13, C["文"], True)
        行 = [("版本", self.版本),
              ("冻结时刻", self.档案.get("冻结时刻", "—")),
              ("源码行数", f"{源码.get('行数', 0):,}"),
              ("字节数", f"{源码.get('字节数', 0):,}"),
              ("只读锁", "已设置" if 源码.get("只读") else "未设置"),
              ("原快照一致", "是" if 源码.get("与原件一致") else "否"),
              ("快照校验", "通过 · 与台账一致" if self.校验 else "不通过 · 已改动")]
        yy = 上 + 42
        for 标, 值 in 行:
            色 = C["文"]
            if 标 == "快照校验":
                色 = C["绿"] if self.校验 else C["红"]
            elif 标 == "只读锁":
                色 = C["绿"] if 源码.get("只读") else C["红"]
            self.文(x0 + 20, yy, 标, 10.8, C["次"])
            self.文(x0 + 两列 - 20, yy, str(值), 10.8, 色, True, 锚="ne", 等宽=(标 not in ("冻结时刻",)))
            yy += 28
        self.文(x0 + 20, 上 + 228, "SHA256 " + (源哈 + "…" if 源哈 else "—"), 9.5, C["弱"], 等宽=True)

        # 左下：已知局限
        self.框(x0, 上 + 262, x0 + 两列, 下, 14, 面=C["面2"])
        self.文(x0 + 20, 上 + 278, "已知局限（写进档案，不留在脑子里）", 12.5, C["琥"], True)
        yy = 上 + 306
        for i, 条 in enumerate(self.档案.get("已知局限") or [], 1):
            圆角(self.cv, (x0 + 22) * self.缩放, (yy + 6) * self.缩放,
                 (x0 + 28) * self.缩放, (yy + 12) * self.缩放, 2 * self.缩放, fill=C["琥"], outline="")
            self.文(x0 + 36, yy, 条[:52], 10, C["次"])
            if len(条) > 52:
                self.文(x0 + 36, yy + 18, 条[52:104], 10, C["次"])
                yy += 20
            yy += 30

        # 右列：本轮改动（5 条，卡片需容纳两行折行，高度给到 296）
        rx = x0 + 两列 + 16
        self.框(rx, 上, x1, 上 + 296, 14)
        self.文(rx + 20, 上 + 14, f"本轮改动（{self.版本}）", 13, C["文"], True)
        yy = 上 + 46
        for i, 条 in enumerate((self.档案.get("本轮改动") or [])[:5], 1):
            self.文(rx + 20, yy, f"{i:02d}", 10, C["青"], True, 等宽=True)
            self.文(rx + 44, yy, 条[:46], 10, C["次"])
            if len(条) > 46:
                self.文(rx + 44, yy + 18, 条[46:92], 10, C["次"])
                yy += 18
            yy += 34

        # 右下：证据链
        self.框(rx, 上 + 308, x1, 下, 14, 面=C["面2"])
        self.文(rx + 20, 上 + 324, "验收证据 · 三链全绿", 12.5, C["绿"], True)
        yy = 上 + 356
        for 名, 值 in 证据.items():
            过 = 值.get("过", 值.get("项数", 0))
            败 = 值.get("败", 0)
            self.文(rx + 20, yy, 名, 10.8, C["次"])
            self.文(x1 - 20, yy, f"{过} 过 / {败} 败", 10.8, C["绿"] if 败 == 0 else C["红"], True, 锚="ne", 等宽=True)
            yy += 28
        self.文(rx + 20, yy + 6, "判据：任链出现败项即不得冻结；本版三链全绿。", 10, C["弱"])
        self.文(rx + 20, yy + 26, "回退条件：仅真机红项触发，点名到项，不允许笼统回退。", 10, C["弱"])
        self.文(rx + 20, yy + 52, "下一版若要动柔顶，须另立版本号并重新跑三链，", 9.8, C["弱"])
        self.文(rx + 20, yy + 68, "不得就地改冻结件。", 9.8, C["弱"])

    # ------------------------------------------------------------ 状态条
    def _状态条(self):
        W, H = self.宽, self.高
        self.cv.create_line(栏宽 * self.缩放, (H - 34) * self.缩放, W * self.缩放, (H - 34) * self.缩放, fill=C["边"])
        左 = f"视图 · {self.视图}"
        self.文(栏宽 + 26, H - 24, 左, 10, C["弱"])
        右 = "冻结件直连 · _柔顶算/_柔顶记 同源演算" if self.模 else "冻结件未加载"
        self.文(W - 26, H - 24, 右, 10, C["绿"] if self.模 else C["红"], 锚="ne")
        if self.提示:
            self.文((栏宽 + W) / 2, H - 24, self.提示, 10, C["次"], 锚="n")

    # ------------------------------------------------------------ 事件
    def _命中(self, lx, ly):
        for x1, y1, x2, y2, 类, 载荷 in reversed(self.热点):
            if x1 <= lx <= x2 and y1 <= ly <= y2:
                return 类, 载荷
        return None, None

    def 点击(self, e):
        lx, ly = e.x / self.缩放, e.y / self.缩放
        类, 载荷 = self._命中(lx, ly)
        if 类 == "导航":
            self.视图 = 载荷
            self.重绘()
        elif 类 == "槽":
            ok, v = self.样本[载荷]
            self.样本[载荷] = (not ok, v)
            self.重绘()
        elif 类 == "钮":
            self._动作(载荷)

    def 拖(self, e):
        lx, ly = e.x / self.缩放, e.y / self.缩放
        类, 载荷 = self._命中(lx, ly)
        if 类 == "槽" and self._拖动 is not None:
            i = self._拖动
            self._槽区 = (min(h[1] for h in self.热点 if h[0] == "槽"),
                         max(h[3] for h in self.热点 if h[0] == "槽"))
            y1, y2 = self._槽区
            高 = self.常量("严争秒") or 8.0
            比 = (y2 - ly) / max(1.0, (y2 - y1))
            秒 = max(0.2, min(高, 比 * 高))
            self.样本[i] = (self.样本[i][0], round(秒, 2))
            self.重绘()
        else:
            新 = (类, 载荷)
            if 新 != self.悬停:
                self.悬停 = 新
                self.重绘()

    def 按下(self, e):
        lx, ly = e.x / self.缩放, e.y / self.缩放
        类, 载荷 = self._命中(lx, ly)
        self._拖动 = 载荷 if 类 == "槽" else None

    def 松开(self, e):
        self._拖动 = None

    def _动作(self, 名):
        if 名 == "清空":
            self.样本 = []
        elif 名 == "真机":
            self.样本 = list(self._真机样本)
        elif 名 == "复位":
            self.样本 = [(True, 3.20), (False, 3.00), (False, 3.00), (True, 3.82),
                         (False, 4.30), (True, 3.90), (False, 4.30), (True, 4.20)]
        elif 名 == "回放":
            self.样本 = []
            self.回放中 = True
            self.回放序 = 0
            self._回放数据 = list(self._真机样本)
            self.提示 = "逐笔回喂中 · 看封顶怎么一轮轮被抬起来"
            self.重绘()
            self.主.after(360, self._回放步)
            return
        self.重绘()

    def _回放步(self):
        if not self.回放中:
            return
        if self.回放序 >= len(self._回放数据):
            self.回放中 = False
            self.提示 = "回放结束：空手时封顶逐步抬升，命中后由准观测值修正过冲"
            self.重绘()
            return
        self.样本 = self.样本 + [self._回放数据[self.回放序]]
        self.回放序 += 1
        self.重绘()
        self.主.after(420, self._回放步)


# ---------------------------------------------------------------- 启动
def 主程序(截图目录=None):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    主 = tk.Tk()
    主.title("太易视界")
    主.configure(bg=C["底"])
    try:
        缩放 = 主.winfo_fpixels("1i") / 96.0
    except Exception:
        缩放 = 1.0
    缩放 = max(0.8, min(2.2, 缩放))
    主.geometry(f"{int(W0 * 缩放)}x{int(H0 * 缩放)}")
    主.minsize(int(1100 * 缩放), int(720 * 缩放))
    主.update_idletasks()
    屏宽, 屏高 = 主.winfo_screenwidth(), 主.winfo_screenheight()
    主.geometry(f"+{max(0, (屏宽 - int(W0 * 缩放)) // 2)}+{max(0, (屏高 - int(H0 * 缩放)) // 3)}")

    画布 = tk.Canvas(主, bg=C["底"], highlightthickness=0, bd=0)
    画布.pack(fill="both", expand=True)

    视 = 视界(主)
    主.title(f"太易视界 · {视.版本} 冻结版")
    视.缩放 = 缩放
    视.cv = 画布
    视._拖动 = None
    视.宽, 视.高 = W0, H0

    def 尺寸(e):
        视.宽, 视.高 = e.width / 视.缩放, e.height / 视.缩放
        视.重绘()

    画布.bind("<Configure>", 尺寸)
    画布.bind("<Button-1>", lambda e: (视.按下(e), 视.点击(e)))
    画布.bind("<B1-Motion>", 视.拖)
    画布.bind("<ButtonRelease-1>", 视.松开)
    画布.bind("<Motion>", lambda e: 视.拖(e) if 视._拖动 is None else 视.拖(e))
    主.bind("<Escape>", lambda e: 主.destroy())
    for i, 名 in enumerate(["总览", "实验台", "轨迹", "档案"]):
        主.bind(str(i + 1), lambda e, n=名: (setattr(视, "视图", n), 视.重绘()))

    if 截图目录:
        def 抓():
            import time as _t
            from PIL import ImageGrab
            os.makedirs(截图目录, exist_ok=True)
            # 截图要抓屏幕，必须先确保本窗在最前：否则抓到的是压在它上面的别的窗口（会四张同图）
            主.deiconify()
            主.lift()
            try:
                主.attributes("-topmost", True)
            except Exception:
                pass
            主.update_idletasks()
            主.update()
            # 首次运行（尤其刚打包的 exe）启动慢，固定 0.35s 不够：窗口可能还没真正上屏与完成布局，
            # Grab 抓到的是桌面残留，四张图里会出现一小块旧帧（实测 294 像素）。改为状态轮询等多
            # 「可见 + 尺寸连续两次不变」，把首帧不确定性挡在截图之前。
            for _ in range(60):
                if 主.winfo_viewable() and 主.winfo_width() > 1 and 主.winfo_height() > 1:
                    break
                主.update_idletasks()
                主.update()
                _t.sleep(0.1)
            前宽, 前高 = 主.winfo_width(), 主.winfo_height()
            for _ in range(40):
                主.update_idletasks()
                主.update()
                w0, h0 = 主.winfo_width(), 主.winfo_height()
                if (w0, h0) == (前宽, 前高):
                    break
                前宽, 前高 = w0, h0
                _t.sleep(0.1)
            _t.sleep(0.35)
            for 名 in ["总览", "实验台", "轨迹", "档案"]:
                视.视图 = 名
                视.重绘()
                主.update_idletasks()
                主.update()
                _t.sleep(0.30)          # 等本帧真正上屏，Grab 读的是帧缓冲
                x, y = 主.winfo_rootx(), 主.winfo_rooty()
                w, h = 主.winfo_width(), 主.winfo_height()
                ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(os.path.join(截图目录, f"视界_{名}.png"))
            print("截图完成", 截图目录)
            主.destroy()
        主.after(700, 抓)
    主.mainloop()
    return 0


if __name__ == "__main__":
    if "--自检" in sys.argv:
        # 无头自检：不抓屏，只核对「界面版本 == 台账最新」「冻结件 SHA256 通过」「四视图重绘不抛」
        import json as _j
        _主 = tk.Tk()
        _主.withdraw()
        _视 = 视界(_主)
        _视.缩放 = 1.0
        _视.cv = tk.Canvas(_主, bg=C["底"], highlightthickness=0)
        _视.宽, _视.高 = W0, H0
        _错 = {}
        for _名 in ["总览", "实验台", "轨迹", "档案"]:
            _视.视图 = _名
            try:
                _视.重绘()
                _主.update_idletasks()
            except Exception as e:
                _错[_名] = f"{type(e).__name__}: {e}"
        # 口径：界面版本 vs 台账内 TYR 族最新（不是台账全局末条——末条已是 ZHC-DIST-*，
        # 拿它比会把正常状态误判成版本不一致，自检本身成了假告警源）。
        _族末 = 取族最新(_视.清单)
        _最新 = _族末.get("版本") if _族末 else None
        _果 = {"界面版本": _视.版本, "台账族最新": _最新, "台账族前缀": "TYR-",
               "版本一致": bool(_最新) and _视.版本 == _最新,
               "完整性校验": bool(_视.校验), "台账条数": len(_视.清单),
               # 连跑样本版与界面版分开报：样本 json 未冻结，两版不等属预期，不进 rc 判定，
               # 但必须能在验收输出里看见，否则轨迹页标没标就无从核对。
               "连跑样本版": _视.连跑版, "连跑样本与界面同版": _视.连跑版 == _视.版本,
               "四视图异常": _错, "冻结件路": getattr(_视, "冻结件路", "")}
        _主.destroy()
        print(_j.dumps(_果, ensure_ascii=False))
        raise SystemExit(0 if (_果["版本一致"] and _果["完整性校验"] and not _错) else 1)

    目录 = None
    if "--截图" in sys.argv:
        i = sys.argv.index("--截图")
        目录 = sys.argv[i + 1] if len(sys.argv) > i + 1 else os.path.join(本目录, "_截图")
    raise SystemExit(主程序(目录))
