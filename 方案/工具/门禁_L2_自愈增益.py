# -*- coding: utf-8 -*-
"""ZHC 第 2 级门禁 · 自愈增益实测工具（正式资产）

路线图门禁原文（方案/冻结路线与门禁_ZHC-1.0.md 第 2 级）：
  「同一批 100 条需求，智能体端到端成功率 ≥ 单次通过率 + 15 个百分点」

本工具解决三件事：
  1) 判定口径统一：A 组与 B 组都用「编译 rc==0 且 实跑 rc==0」这一个判定器
     （直接调用 智能/zhc智能体.py 的 编译源码(path, run=True)），
     禁止一边用 --诊断、一边用实跑，口径不同比出来的增益没有意义。
  2) A 组零成本：A 组代码直接复用 BASELINE-L1-1.0 已落盘样本
     （方案/基线数据/样本_base/{i}_42.zc，生成口径 模型 qwen2.5:3b / 温度 0.2 /
      seed 42 / 提示词 SYNTAX_BRIEF），只换判定器重判，不重新生成，
      A 组代码来源因此与第 1 级基线完全同源。
  3) B 组走真实链路：智能体(自愈开) → 生成并编译，账本定向到本工具数据目录，
     不读写线上账，不覆盖任何线上源码件。

口径版本: L2-GAIN-1.3
  判定       = 编译通过 且 实跑退出码 0
  A组        = 单次生成、不自愈（复用基线样本）
  B组        = 智能体链路、自愈开、预算 3 轮、分段允许
  增益门禁   = B - A ≥ 15 个百分点

注意：口径与第 1 级基线（BASELINE-L1-1.0，判定为 --诊断 ok）不同，
      本工具算出的 A 组数值不得直接与 30.0% 相减，二者不是同一把尺子。

用法（任意目录执行均可，路径由脚本自身位置推导）:
  python 方案/工具/门禁_L2_自愈增益.py --重判A          只重判 A 组（不调模型，秒级）
  python 方案/工具/门禁_L2_自愈增益.py --跑B --limit 3   B 组冒烟 3 条
  python 方案/工具/门禁_L2_自愈增益.py --跑B             B 组全量 100 条，断点续跑
  python 方案/工具/门禁_L2_自愈增益.py --报告            打印当前 A/B/增益判读与门禁结论

同起点消融（1.1 起新增，用于量化单点改动的影响）:
  --臂 名            本次跑的臂名，B 结果/样本/日志/账本一律带该后缀，互不覆盖
  --择码 关          关闭编译驱动双路择码（=1.0 行为），用于同起点对照臂
  --起点账本 路径    首跑时把该账本复制为本次臂的账本，保证两臂从同一账本状态起跑
  --种子 N           固定模型采样种子（Ollama options.seed），使同一 prompt 可复现；
                     不传 = 沿用 1.0 行为（每次随机）。**两臂对比必须传同一 N**，否则差值混入采样噪声。
  --定点化 开|关     语法预处理是否启用定点化（序 16/62/69/75/78 三处越界改写加判据）。
                     默认 开；传 关 得到逐位同修3 的对照臂。
  例：
    python 方案/工具/门禁_L2_自愈增益.py --跑B --臂 关 --择码 关 --起点账本 方案/门禁数据/轮账_L2_起点.json
    python 方案/工具/门禁_L2_自愈增益.py --跑B --臂 开 --择码 开 --起点账本 方案/门禁数据/轮账_L2_起点.json
    python 方案/工具/门禁_L2_自愈增益.py --跑B --臂 修4 --起点账本 方案/门禁数据/轮账_L2_起点.json --种子 42
"""
import os
import sys
import json
import time
import io
import shutil
import contextlib


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ---------------- 臂（同起点消融；不带 --臂 时行为与 1.0 完全一致） ----------------
臂 = _arg("--臂", "") or ""
臂后缀 = ("_" + 臂) if 臂 else ""

# ---------------- 路径（自 __file__ 推导，禁止硬编码用户目录） ----------------
ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # .../output/zhc
智能目录 = os.path.join(ZHC, "智能")
集默认 = os.path.join(ZHC, "方案", "评测集_100条_1.0.json")
数据目录 = os.path.join(ZHC, "方案", "门禁数据")
A样本目录 = os.path.join(ZHC, "方案", "基线数据", "样本_base")
B样本目录 = os.path.join(数据目录, "样本_B" + 臂后缀)
日志目录 = os.path.join(数据目录, "日志" + 臂后缀)
A结果 = os.path.join(数据目录, "门禁_L2_A.json")
B结果 = os.path.join(数据目录, "门禁_L2_B%s.json" % 臂后缀)

口径 = {
    "口径版本": "L2-GAIN-1.3",
    "判定": "编译通过 且 实跑退出码 0",
    "A组": "单次生成、不自愈（复用 BASELINE-L1-1.0 落盘样本）",
    "B组": "智能体链路、自愈开、预算 3 轮、允许分段",
    "模型": "qwen2.5:3b",
    "评测集": "评测集_100条_1.0.json",
    "增益门禁": "B - A >= 15 个百分点",
    "不可比提示": "A 组不得与第 1 级 30.0% 直接相减（判定器不同）",
    "1.1相对1.0的变更": (
        "仅一处：智能体生成后的择码改为编译驱动双路（原样优先）——"
        "语法预处理不再无条件改写本来就能编译的模型输出，只有原样版编译不过时才退回预处理版。"
        "判定器、A 组样本、评测集、模型、预算轮数与 1.0 完全一致；"
        "1.0 结果留档于 门禁_L2_B_L2GAIN10.json / 样本_B_L2GAIN10 / 日志_L2GAIN10。"),
}

sys.path.insert(0, 智能目录)
import zhc智能体 as AG  # noqa: E402

# 把智能体的会话记录目录重定向到本工具数据目录，避免往线上 智能/会话记录 里堆文件
AG.记录目录 = os.path.join(数据目录, "会话记录")

# ---------------- 采样种子（None = 1.0 行为：每次随机） ----------------
种子 = _arg("--种子", None)
if 种子 is not None:
    AG.采样种子 = int(种子)

# ---------------- 预处理定点化（修4 引入，单点消融臂用） ----------------
# 关 = 修3 逐位行为；开 = 三处越界改写加判据（序 16/62/69/75/78 改坏面归零）。
# 只影响 语法预处理，判定器/A 组样本/评测集/模型/轮数一概不动。
_定点化 = _arg("--定点化", "开")
AG.定点化开关 = (_定点化 != "关")
口径["预处理定点化"] = ("关（逐位同修3，供对照）" if _定点化 == "关"
                        else "开（序16/62/69/75/78 三处越界改写加判据）")

# ---------------- 手册内联方式（修5 引入，单点消融臂用） ----------------
# 全文 = 1.0~修4 行为（把 api_manual() 整段塞进提示）；按需 = 只内联与需求相关的条目。
# 只影响提示词的手册段，判定器/A 组样本/评测集/模型/轮数/预处理一概不动。
_手册 = _arg("--手册", "全文")
AG.手册按需开关 = (_手册 == "按需")
口径["口径版本"] = "L2-GAIN-1.5"
口径["手册内联"] = ("按需检索（类型段 + 相关条目，上限 %d 条）" % getattr(AG, "手册条目上限", 10)
                  if AG.手册按需开关 else "全文内联（1.0 行为）")


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def 判定(路径):
    """统一判定器：编译 rc==0 且 实跑 rc==0。返回 (通过, 编译rc, 实跑rc, 消息)。"""
    rc, log = AG.编译源码(路径)
    if rc != 0:
        末 = [l for l in (log or "").splitlines() if l.strip()]
        return False, rc, None, (末[-1][:200] if 末 else "编译失败")
    rrc, rlog = AG.编译源码(路径, run=True)
    if rrc != 0:
        末 = [l for l in (rlog or "").splitlines() if l.strip()]
        return False, 0, rrc, ("实跑失败：" + 末[-1][:180]) if 末 else "实跑失败"
    return True, 0, 0, ""


def _载集():
    return {str(s["i"]): s for s in json.load(open(集默认, encoding="utf-8"))["样本"]}


def 重判A():
    os.makedirs(数据目录, exist_ok=True)
    if not os.path.isdir(A样本目录):
        print("缺 A 组样本目录：%s" % A样本目录)
        return
    集 = _载集()
    旧 = json.load(open(A结果, encoding="utf-8")) if os.path.exists(A结果) else {"口径": 口径, "结果": {}}
    结果 = 旧.get("结果", {})
    for 名 in sorted(os.listdir(A样本目录)):
        if not 名.endswith(".zc"):
            continue
        i = 名.split("_")[0]
        if i in 结果 and 结果[i].get("重判完成"):
            continue
        过, crc, rrc, 消 = 判定(os.path.join(A样本目录, 名))
        结果[i] = {"组": 集.get(i, {}).get("组"), "层级": 集.get(i, {}).get("层级"),
                   "ok": 过, "编译rc": crc, "实跑rc": rrc, "消息": 消, "重判完成": True}
        json.dump({"口径": 口径, "结果": 结果}, open(A结果, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("[A %s] %s" % (i, "通过" if 过 else 消[:80]), flush=True)
    n = len(结果)
    过 = sum(1 for v in 结果.values() if v.get("ok"))
    print("A 组重判完成 %d 条，通过 %d = %.1f%%" % (n, 过, 过 * 100.0 / max(n, 1)))


def 跑B(limit=0):
    os.makedirs(数据目录, exist_ok=True)
    os.makedirs(B样本目录, exist_ok=True)
    os.makedirs(日志目录, exist_ok=True)
    集 = json.load(open(集默认, encoding="utf-8"))["样本"]
    旧 = json.load(open(B结果, encoding="utf-8")) if os.path.exists(B结果) else {"口径": 口径, "结果": {}}
    结果 = 旧.get("结果", {})
    账路 = os.path.join(数据目录, "轮账_L2%s.json" % 臂后缀)
    起点账本 = _arg("--起点账本", "")
    if 起点账本 and not os.path.exists(账路):
        源 = 起点账本 if os.path.isabs(起点账本) else os.path.join(ZHC, 起点账本)
        if os.path.exists(源):
            shutil.copyfile(源, 账路)
            print("[臂 %s] 账本已从起点复制：%s" % (臂 or "默认", 源), flush=True)
        else:
            print("[臂 %s] 起点账本不存在，按冷启动起跑：%s" % (臂 or "默认", 源), flush=True)
    择码关 = (_arg("--择码", "开") == "关")
    if 择码关:
        AG.择码开关 = False
    print("[臂 %s] 择码=%s 定点化=%s 手册=%s 种子=%s 账本=%s" % (
        臂 or "默认", "开(原样优先)" if getattr(AG, "择码开关", False) else "关(=1.0行为)",
        "开" if getattr(AG, "定点化开关", False) else "关",
        "按需" if getattr(AG, "手册按需开关", False) else "全文",
        "未固定(随机)" if 种子 is None else 种子, 账路), flush=True)
    n, t0 = 0, time.time()
    for s in 集:
        i = str(s["i"])
        if i in 结果:
            continue
        if limit and n >= limit:
            break
        t1 = time.time()
        f = os.path.join(B样本目录, "%s_L2.zc" % i)
        日志 = os.path.join(日志目录, "%s.log" % i)
        缓冲 = io.StringIO()
        try:
            with contextlib.redirect_stdout(缓冲):
                ag = AG.智能体(model="qwen2.5:3b", rounds=3, run_after=False,
                               自愈=True, 轮账=账路)
                ag.当前文件 = f          # 定向落盘，绝不写线上示例目录
                过 = bool(ag.生成并编译(s["需求"], 允许分段=True))
        except Exception as e:
            过 = False
            缓冲.write("\n[异常] %s" % e)
        open(日志, "w", encoding="utf-8").write(缓冲.getvalue())
        # 判定器只认产物证据：编译 rc==0 且 实跑 rc==0。
        # 1.3 起 ok 不再与「智能体结论」做 AND：A 组本来就用同一判定器重判，
        # B 组再叠加自评，等于给两臂用了两把尺子（1.2 报告第五节已量化此偏差）。
        # 智能体结论 仅留档对照，不参与 ok。
        复核, crc, rrc, 消 = 判定(f) if os.path.exists(f) else (False, None, None, "未落盘")
        结果[i] = {"组": s.get("组"), "层级": s.get("层级"), "需求": s["需求"],
                   "智能体结论": 过, "复核结论": 复核, "ok": 复核,
                   "编译rc": crc, "实跑rc": rrc, "消息": "" if 复核 else 消[:200],
                   "耗时": round(time.time() - t1, 1)}
        json.dump({"口径": 口径, "结果": 结果}, open(B结果, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        n += 1
        print("[B %s] %s (%.1fs) 累计 %d/%d" %
              (i, "通过" if 结果[i]["ok"] else "失败", time.time() - t1, len(结果), len(集)), flush=True)
    print("B 组本轮 %d 条，用时 %.0f 分。%s" % (n, (time.time() - t0) / 60.0, B结果))


def 报告():
    def 率(路):
        if not os.path.exists(路):
            return None, 0, 0
        R = json.load(open(路, encoding="utf-8")).get("结果", {})
        n = len(R)
        过 = sum(1 for v in R.values() if v.get("ok"))
        return (过 * 100.0 / n if n else 0.0), 过, n
    a, ao, an = 率(A结果)
    b, bo, bn = 率(B结果)
    print("口径: %s" % 口径["口径版本"])
    print("A 组（单次不自愈）: %s  %s/%s" % ("—" if a is None else "%.1f%%" % a, ao, an))
    print("B 组（智能体自愈）: %s  %s/%s" % ("—" if b is None else "%.1f%%" % b, bo, bn))
    if a is not None and b is not None and an and bn:
        增 = b - a
        print("增益: %+.1f 个百分点（门禁 >= +15.0）" % 增)
        if an < 100 or bn < 100:
            print("判定: 样本未满 100 条，仅作趋势判读，不作为门禁结论")
        else:
            print("判定: %s" % ("通过" if 增 >= 15.0 else "未通过"))


if __name__ == "__main__":
    if "--重判A" in sys.argv:
        重判A()
    elif "--跑B" in sys.argv:
        跑B(int(_arg("--limit", 0)))
    elif "--报告" in sys.argv:
        报告()
    else:
        print(__doc__)
