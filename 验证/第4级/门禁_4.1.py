# -*- coding: utf-8 -*-
"""BRIDGE-1.1 门禁：新增/升级方法全量自测。

跑法：python 门禁_4.1.py
退出码：0 全绿；1 存在红项。
产物：门禁证据/第4级/门禁_BRIDGE-1.1_报告.json
"""
import io
import json
import os
import subprocess
import sys

根 = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
桥脚本 = os.path.join(根, "桥", "zhc_bridge.py")
工作 = os.path.join(根, "temp", "p4_gate", "bridge11")
os.makedirs(工作, exist_ok=True)

结果 = []


def 记(名, 通过, 说明=""):
    结果.append({"项": 名, "通过": bool(通过), "说明": 说明})
    print(("[绿] " if 通过 else "[红] ") + 名 + ("  " + 说明 if 说明 else ""))


class 桥:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, 桥脚本], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def 调(self, 模块, 方法, 参数):
        报文 = json.dumps({"版本": "1.0", "模块": 模块, "方法": 方法, "参数": 参数},
                          ensure_ascii=False)
        self.p.stdin.write((报文 + "\n").encode("utf-8"))
        self.p.stdin.flush()
        行 = self.p.stdout.readline().decode("utf-8").strip()
        if not 行:
            return {"成功": False, "错误": {"码": "B999", "信息": "桥无响应"}}
        return json.loads(行)

    def 关(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def 造表():
    return {
        "类型": "表",
        "列": [{"名": "名称", "类型": "文本"}, {"名": "数量", "类型": "整数"},
               {"名": "单价", "类型": "浮点"}, {"名": "在售", "类型": "逻辑"}],
        "行": [["螺丝", 1200, 0.35, True], ["螺帽|带竖线", 0, 1.5, False], ["垫片", None, 2, True]],
    }


b = 桥()

# ---- G1 markdown ----
t = 造表()
r = b.调("表", "导出markdown", {"表": t})
md = (r.get("结果") or {}).get("markdown", "")
记("G1.1 markdown 回文本", r.get("成功") and "| 名称 | 数量 |" in md and "| --- |" in md,
   "行数=%s" % (r.get("结果") or {}).get("行数"))
记("G1.2 markdown 竖线转义", "螺帽\\|带竖线" in md, "")
r = b.调("表", "导出markdown", {"表": t, "路径": os.path.join(工作, "清单")})
md路径 = (r.get("结果") or {}).get("路径", "")
记("G1.3 markdown 落地补后缀", r.get("成功") and md路径.endswith("清单.md") and os.path.isfile(md路径), md路径)

# ---- G2 csv 往返 ----
csv路径 = os.path.join(工作, "库存.csv")
r1 = b.调("表", "导出csv", {"表": t, "路径": csv路径})
记("G2.1 csv 导出", r1.get("成功"), str(r1.get("错误") or ""))
r2 = b.调("表", "导入csv", {"路径": csv路径})
表2 = (r2.get("结果") or {}).get("表") or {}
型们 = [c["类型"] for c in 表2.get("列") or []]
记("G2.2 csv 导入列型推断", r2.get("成功") and 型们 == ["文本", "整数", "浮点", "逻辑"], 型们 and "、".join(型们))
行们2 = 表2.get("行") or []
记("G2.3 csv 导入空值回 空", bool(行们2) and len(行们2) > 2 and 行们2[2][1] is None, str(行们2[2] if len(行们2) > 2 else None))
csv2 = os.path.join(工作, "库存_回写.csv")
r3 = b.调("表", "导出csv", {"表": 表2, "路径": csv2})
a = io.open(csv路径, "rb").read()
c = io.open(csv2, "rb").read()
记("G2.4 导出→导入→导出 字节一致", r3.get("成功") and a == c, "%d 字节 vs %d 字节" % (len(a), len(c)))

# gbk 编码 csv
gbk路径 = os.path.join(工作, "gbk样例.csv")
io.open(gbk路径, "w", encoding="gbk", newline="").write("品类,销量,售价\n红茶,12,8.5\n绿茶,7,9\n")
r4 = b.调("表", "导入csv", {"路径": gbk路径})
记("G2.5 gbk csv 自动识别", r4.get("成功") and (r4.get("结果") or {}).get("编码") == "gbk"
   and (r4.get("结果") or {})["表"]["行"][0][0] == "红茶", str((r4.get("结果") or {}).get("编码")))

# markdown 当 csv 导入必须报错（否则静默得到单列表）
r19 = b.调("表", "导入csv", {"路径": md路径})
记("G2.6 markdown 误当 csv 必报错", "E405" in json.dumps(r19, ensure_ascii=False), str(r19.get("错误")))

# ---- G3 xlsx 往返 ----
xlsx路径 = os.path.join(工作, "库存.xlsx")
r5 = b.调("表", "导出xlsx", {"表": t, "路径": xlsx路径})
r6 = b.调("表", "导入xlsx", {"路径": xlsx路径})
表3 = (r6.get("结果") or {}).get("表") or {}
记("G3.1 xlsx 往返：行数一致", r5.get("成功") and r6.get("成功") and len(表3.get("行") or []) == 3,
   "行数=%s" % len(表3.get("行") or []))
行们3 = 表3.get("行") or []
记("G3.2 xlsx 往返：逻辑列还原", len(行们3) > 1 and 行们3[1][3] is False, str(行们3))
r7 = b.调("表", "导入xlsx", {"路径": os.path.join(工作, "不存在.xlsx")})
记("G3.3 xlsx 缺文件回 B005", (r7.get("错误") or {}).get("码") == "B005", str(r7.get("错误")))

# ---- G4 pdf ----
pdf参数 = {"标题": "库存月报（中文排版验证）",
           "段落": ["本 PDF 由 ZHC 桥后端以纯标准库直写，不嵌入字体文件；" * 3, "第二段：混排 ASCII abc 123 与中文。"],
           "表": t, "路径": os.path.join(工作, "库存.pdf")}
r8 = b.调("文档", "导出pdf", pdf参数)
pdf路径 = (r8.get("结果") or {}).get("路径", "")
pdf头 = io.open(pdf路径, "rb").read(8) if pdf路径 and os.path.isfile(pdf路径) else b""
内容 = io.open(pdf路径, "rb").read() if pdf路径 and os.path.isfile(pdf路径) else b""
记("G4.1 pdf 落地且魔数正确", r8.get("成功") and pdf头.startswith(b"%PDF-1.4"), pdf头.decode("latin-1", "ignore"))
记("G4.2 pdf 结构完整（末行 EOF + xref）", b"startxref" in 内容 and 内容.rstrip().endswith(b"%%EOF"), "")
记("G4.3 pdf 含 Type0 中文字体", b"/STSong-Light" in 内容 and b"/UniGB-UCS2-H" in 内容, "")
记("G4.4 pdf 中文以 UCS-2 十六进制编码", ("库存月报".encode("utf-16-be").hex().upper()).encode() in 内容, "")
横 = dict(pdf参数)
横.update({"路径": os.path.join(工作, "库存_横.pdf"), "预设": "A4横"})
r9 = b.调("文档", "导出pdf", 横)
横内容 = io.open(横["路径"], "rb").read()
记("G4.5 pdf 横屏 MediaBox 生效", r9.get("成功") and b"/MediaBox [0 0 841.89 595.28]" in 横内容, "")
多 = dict(pdf参数)
多.update({"路径": os.path.join(工作, "库存_多页.pdf"), "段落": ["测试分页。" * 900]})
r10 = b.调("文档", "导出pdf", 多)
记("G4.6 pdf 自动分页", r10.get("成功") and (r10.get("结果") or {}).get("页数", 0) >= 2,
   "页数=%s" % (r10.get("结果") or {}).get("页数"))

# ---- G5 页面 IR ----
IR = {
    "标题": "竖屏展示页",
    "预设": "竖屏720x1280",
    "设计令牌": {"字号": [0.9, 2.2, 1.05], "标题字号": [1.6, 4.2, 2.3], "间距": "1.5rem"},
    "组件": [
        {"类型": "标题", "级别": 1, "文本": "库存一览"},
        {"类型": "文本", "文本": "含 <script> 字样的文本必须被转义。"},
        {"类型": "网格", "最小列宽": "16rem", "列间距": "1rem", "子": [
            {"类型": "区块", "类": "卡片", "子": [{"类型": "标题", "级别": 3, "文本": "区块甲"},
                                                {"类型": "文本", "文本": "内容甲"}]},
            {"类型": "区块", "子": [{"类型": "列表", "项": ["一", "二"], "有序": True}]},
        ]},
        {"类型": "表格", "表": t, "标题": "明细"},
        {"类型": "图片", "地址": "cover.png", "替代": "封面", "宽高比": "16/9"},
        {"类型": "按钮", "文本": "去看看", "链接": "https://example.com", "样式": "主"},
        {"类型": "分隔"},
    ],
}
r11 = b.调("页面", "导出html", {"页面": IR, "路径": os.path.join(工作, "竖屏.html")})
html路径 = (r11.get("结果") or {}).get("路径", "")
html = io.open(html路径, encoding="utf-8").read() if html路径 and os.path.isfile(html路径) else ""
记("G5.1 页面IR 渲染成功", r11.get("成功") and (r11.get("结果") or {}).get("模式") == "页面IR",
   str((r11.get("结果") or {}).get("组件数")))
记("G5.2 三原语齐全", "container-type:inline-size" in html and "clamp(" in html
   and "repeat(auto-fit,minmax(" in html, "")
记("G5.3 禁像素断点（无 @media 宽度）", "@media" not in html, "")
记("G5.4 产物不含 script", "<script" not in html and "</script" not in html, "")
记("G5.5 文本注入被转义", "&lt;script&gt;" in html, "")
记("G5.6 竖屏预设锁 720 视口", "width=720" in html and "--vp:720px" in html, "")
记("G5.7 无外部资源依赖（无 link/@import）", "<link" not in html and "@import" not in html, "")
fsopt = html.split("--fs-opt:")[1].split(";")[0] if "--fs-opt:" in html else "缺失"
记("G5.8 弹性字号中间项用 cqi（真随容器插值）", "cqi" in fsopt, "--fs-opt:" + fsopt)
记("G5.9 CSS 无 %% 转义残留（百分号须为单 %）", "%%" not in html, "")
记("G5.10 标题字号同样弹性", "--h-opt:" in html and "cqi" in html.split("--h-opt:")[1].split(";")[0],
   html.split("--h-opt:")[1].split(";")[0] if "--h-opt:" in html else "缺失")

# ---- G6 E405 ----
r12 = b.调("页面", "导出html", {"页面": {"组件": [{"类型": "轮播", "文本": "x"}]},
                            "路径": os.path.join(工作, "越界.html")})
记("G6.1 未知组件回 E405", "E405" in json.dumps(r12, ensure_ascii=False), str(r12.get("错误")))
r13 = b.调("页面", "导出html", {"页面": {"组件": [{"类型": "文本", "文本": "x", "动画": "fade"}]},
                            "路径": os.path.join(工作, "越界2.html")})
记("G6.2 属性越界回 E405", "E405" in json.dumps(r13, ensure_ascii=False), str(r13.get("错误")))
r14 = b.调("页面", "导出html", {"页面": {"组件": [{"类型": "标题", "级别": 7, "文本": "x"}]},
                            "路径": os.path.join(工作, "越界3.html")})
记("G6.3 标题级别越界回 E405", "E405" in json.dumps(r14, ensure_ascii=False), str(r14.get("错误")))
记("G6.4 越界时不出产物", not os.path.isfile(os.path.join(工作, "越界.html")), "")

# ---- G7 兼容模式 ----
r15 = b.调("页面", "导出html", {"表": t, "标题": "库存一览", "路径": os.path.join(工作, "兼容.html")})
兼容 = io.open(r15["结果"]["路径"], encoding="utf-8").read() if r15.get("成功") else ""
记("G7.1 表兼容模式仍可用", r15.get("成功") and (r15.get("结果") or {}).get("模式") == "表兼容", "")
记("G7.2 兼容模式含全部数据行", 兼容.count("<tr>") == 4, "tr=%d" % 兼容.count("<tr>"))
r16 = b.调("页面", "导出html", {"路径": os.path.join(工作, "空.html")})
记("G7.3 既无页面也无表回 B004", (r16.get("错误") or {}).get("码") == "B004", str(r16.get("错误")))

# ---- G8 版本 ----
r17 = b.调("桥", "版本", {})
方法 = (r17.get("结果") or {}).get("产物格式") or []
# 只增不删：4.1 基线 9 项必须原样在册；后续版本可增（4.2 增 页面.导出astro/导出astro站），
# 故此处断言「基线全集 ⊆ 现役」而非「恰等于 9」，否则每次上层加能力都会误报回退。
基线41 = {"文档.导出docx", "文档.导出pdf", "桥.版本", "表.导入csv", "表.导入xlsx",
          "表.导出csv", "表.导出markdown", "表.导出xlsx", "页面.导出html"}
记("G8.1 4.1 基线 9 方法全部在册（只增不删）",
  set(方法) >= 基线41, "现役 %d 项：%s" % (len(方法), "、".join(方法)))
记("G8.2 三角色依赖仍为 0", (r17.get("结果") or {}).get("第三方依赖") == 0, "")

# ---- G10 pdf 可被真实阅读器渲染的必备项 ----
记("G10.1 pdf 带 ToUnicode（可复制/搜索中文）", b"/ToUnicode" in 内容 and b"begincmap" in 内容, "")
记("G10.2 ToUnicode 为恒等 BMP 区间", b"<0000> <FFFF> <0000>" in 内容, "")
def _xref偏移对(b):
    """startxref 给的字节偏移必须真的落在 'xref' 关键字上——偏移错一位阅读器就打不开。"""
    if b"startxref" not in b:
        return False, -1
    尾 = b.split(b"startxref")[-1].strip()
    数 = 尾.split(b"\n")[0].strip()
    try:
        偏 = int(数)
    except ValueError:
        return False, -1
    return b[偏:偏 + 4] == b"xref", 偏


xref对, xref偏 = _xref偏移对(内容)
记("G10.3 startxref 偏移指向真实 xref", xref对, "偏移=%d" % xref偏)

# ---- G9 未知方法 ----
r18 = b.调("表", "导出pdf", {})
记("G9.1 跨模块误用回错码", r18.get("成功") is False, str(r18.get("错误")))

b.关()

总 = len(结果)
绿 = sum(1 for x in 结果 if x["通过"])
报告 = {"门禁": "BRIDGE-1.1", "总计": 总, "通过": 绿, "失败": 总 - 绿,
        "结论": "全绿" if 绿 == 总 else "存在红项", "明细": 结果}
证据目录 = os.path.join(根, "门禁证据", "第4级")
os.makedirs(证据目录, exist_ok=True)
io.open(os.path.join(证据目录, "门禁_BRIDGE-1.1_报告.json"), "w", encoding="utf-8").write(
    json.dumps(报告, ensure_ascii=False, indent=2))
print("\n=== %d/%d 通过，结论：%s ===" % (绿, 总, 报告["结论"]))
sys.exit(0 if 绿 == 总 else 1)
