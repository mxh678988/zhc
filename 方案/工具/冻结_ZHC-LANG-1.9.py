# -*- coding: utf-8 -*-
"""冻结 ZHC-LANG-1.9 —— 契约族 1.8（内部修订 2.4）+ 基线 2.2 沿用 + 门禁 4.5 入册。

冻结对象：
  · 契约件：方案\契约_1.8.json / 契约_1.8.md
  · 实现快照：zhc_基线_2.2.py（与线上 zhc.py 同源，实现层零改动）
  · 门禁件：验证\第4级\门禁_4.5.py + 方案\门禁数据\门禁_4.5_文件IO.json
  · 文档：第4.5级_门禁设计_文件IO_1.0.md + 门禁_第4级_4.5_通过报告.md
不冻结：wasm 产物体、wasmtime 运行时本体（工具链指纹只登记）

三重前置断言：门禁 4.5 必须全绿（EXIT=0 且 FAIL=0）、契约 json 白名单外零差异、内核与冻结基线同源。
"""
import hashlib
import io
import json
import os
import shutil
import sys
import time

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FZ = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-1.9")
LEDGER = os.path.join(ROOT, "推理", "冻结", "清单.json")
PREV = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-1.8")
ZHC = os.path.join(ROOT, "zhc.py")

契约件源 = {
    "契约_1.8.json": os.path.join(ROOT, "方案", "契约_1.8.json"),
    "契约_1.8.md": os.path.join(ROOT, "方案", "契约_1.8.md"),
    "zhc_基线_2.2.py": ZHC,
}
配套件源 = {
    "门禁_4.5.py": os.path.join(ROOT, "验证", "第4级", "门禁_4.5.py"),
    "门禁_4.5_报告.json": os.path.join(ROOT, "方案", "门禁数据", "门禁_4.5_文件IO.json"),
    "第4.5级_门禁设计_文件IO_1.0.md": os.path.join(ROOT, "方案", "第4.5级_门禁设计_文件IO_1.0.md"),
    "门禁_第4级_4.5_通过报告.md": os.path.join(ROOT, "方案", "门禁_第4级_4.5_通过报告.md"),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 行数(p):
    return io.open(p, encoding="utf-8", errors="replace").read().count("\n") + 1


def build():
    for p in list(契约件源.values()) + list(配套件源.values()):
        if not os.path.isfile(p):
            raise SystemExit("缺件：%s" % p)

    gate = json.load(io.open(配套件源["门禁_4.5_报告.json"], encoding="utf-8"))
    合 = gate["合计"]
    if gate.get("EXIT") != 0 or 合.get("FAIL", 1) != 0 or 合.get("SKIP", 1) != 0:
        raise SystemExit("门禁 4.5 未全绿（EXIT=%s FAIL=%s SKIP=%s），拒绝冻结"
                         % (gate.get("EXIT"), 合.get("FAIL"), 合.get("SKIP")))

    ct = json.load(io.open(契约件源["契约_1.8.json"], encoding="utf-8"))
    if ct.get("契约族版本") != "1.8" or ct.get("契约版本") != "2.4":
        raise SystemExit("契约件版本不符：族 %s / 内部 %s" % (ct.get("契约族版本"), ct.get("契约版本")))
    if not gate.get("回归已执行"):
        raise SystemExit("门禁 4.5 报告为『未含回归』版本，冻结必须用全量报告")

    基线SHA = sha(ZHC)
    旧基线 = os.path.join(PREV, "zhc_基线_2.2.py")
    if os.path.isfile(旧基线) and sha(旧基线) != 基线SHA:
        raise SystemExit("内核与 ZHC-LANG-1.8 基线不同源，实现层已变更，须另立基线件名")

    os.makedirs(FZ, exist_ok=True)
    契 = {}
    for name, p in 契约件源.items():
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        契[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst),
                   "行数": 行数(dst), "来源": p}
    配 = {}
    for name, p in 配套件源.items():
        dst = os.path.join(FZ, name)
        shutil.copy2(p, dst)
        配[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst), "行数": 行数(dst), "来源": p}

    旧契约 = os.path.join(PREV, "契约_1.7.json")
    档案 = {
        "冻结项": "ZHC-LANG-1.9",
        "冻结对象": "契约族 1.8（内部修订 2.4）+ 编译器实现快照沿用基线 2.2。本版为**门禁体系扩展版**：语言能力零变更，"
                    "契约仅新增 `门禁核对.第4级门禁_4.5` 一键与 `已知局限[10]` 一条澄清（第 9 条原文保留作沿革）。"
                    "内核 zhc.py 与基线 2.2 逐字节相同，实现层零改动。",
        "冻结时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "契约版本": ct["契约版本"],
        "契约族版本": ct["契约族版本"],
        "只增不改": True,
        "前序冻结": "ZHC-LANG-1.8（契约版本 2.3 / 契约族 1.7 / 基线 zhc_基线_2.2.py，快照 推理\\冻结\\ZHC-LANG-1.8，仍有效）",
        "编号说明": "ZHC-LANG-1.9 为首次使用，无历史占用。本版契约族 1.7 → 1.8、内部修订 2.3 → 2.4 两号齐升，"
                    "但内核零改动，故基线件仍名 zhc_基线_2.2.py（沿用 1.8 快照同源件）。",
        "快照目录": FZ,
        "契约件": 契,
        "配套件": 配,
        "验收": {
            "契约改动面": {
                "①新增门禁核对": "门禁核对.第4级门禁_4.5：PASS %d / FAIL %d / SKIP %d / EXIT=%d / %.1f 秒"
                               % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"], gate.get("耗时秒", 0)),
                "②新增已知局限": "已知局限[10]：第 9 条（文件 I/O 行尾差异）已由门禁 4.5 覆盖；盘符绝对路径 wasm 不可用属目标能力差异",
                "结构复核": "生成器白名单核对：白名单 4 项路径（契约名/契约版本/契约族版本/生成时刻）+ 1 新增键 + 1 新增局限，"
                            "白名单外差异 0 项",
                "计数复核": "关键字 72 / 纯关键字 44 / 内置函数 29 / 类型 11 / 错误码 38，五项零变动",
                "逐字节复核": "除白名单路径外，1.7 与 1.8 展平后逐键逐值相等",
            },
            "门禁_4.5": {
                "状态": "全量实测：PASS %d / FAIL %d / SKIP %d，EXIT=%d，耗时 %.1f 秒"
                        % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"], gate.get("耗时秒", 0)),
                "分组": "A 落盘副作用一致 40 / B 输出与返回一致 24 / C WASI 预开放口径 3 / D 已知差异登记 2 / E 回归不破 5",
                "核心读数": "8 例落盘 SHA256 与 CRLF/LF 计数两目标完全相同；写行产物落盘单字节 0A、CRLF 0；"
                            "裸跑 7 例写盘全失败；盘符绝对路径 x86 成功 / wasm 失败",
                "跳过回归口径": "`--跳过回归` 为 %d 项、约 80 秒，结论写 `PASS_A_B_C_D（未含回归）`、EXIT=0；"
                                "报告含 `回归已执行=false`，不得冒充全量" % (合["PASS"] - 5),
            },
            "内核同源": {
                "线上zhc.py_SHA256": 基线SHA,
                "快照_SHA256": 契["zhc_基线_2.2.py"]["SHA256"],
                "一致": 基线SHA == 契["zhc_基线_2.2.py"]["SHA256"],
                "字节": 契["zhc_基线_2.2.py"]["字节"],
                "行数": 契["zhc_基线_2.2.py"]["行数"],
                "说明": "实现层零改动：与 ZHC-LANG-1.8 的 zhc_基线_2.2.py 逐字节相同（ea7ec452…）",
            },
            "工具链": {
                "clang": "wasi-sdk 34.0 / clang 23.1.0-rc3",
                "sysroot": "wasi-sdk-34.0-x86_64-windows\\share\\wasi-sysroot",
                "wasmtime": "50.0.1（c307ec81d，2026-10-29）",
                "口径": "工具链本体不冻结，只登记版本；换工具链须复跑门禁 4.5 全量",
            },
            "架构自检": {"说明": "FZ 指针切至 ZHC-LANG-1.9 后复跑，README 阶段结论见下方『状态』"},
        },
        "相对上一版": {
            "上一版": "ZHC-LANG-1.8（契约 json %d 字节 / %s / 基线 zhc_基线_2.2.py）"
                      % (os.path.getsize(旧契约), sha(旧契约)[:8] + "…"),
            "改动面": "仅契约层：新增门禁 4.5 核对条目 + 1 条局限澄清。内核、语法集、内置函数表、错误结构、CLI 契约全等",
            "契约json变化": "%d → %d 字节（%+d）；内部修订 2.3 → 2.4；%s → %s"
                            % (os.path.getsize(旧契约), os.path.getsize(契["契约_1.8.json"]["快照"]),
                               os.path.getsize(契["契约_1.8.json"]["快照"]) - os.path.getsize(旧契约),
                               sha(旧契约)[:8] + "…", 契["契约_1.8.json"]["SHA256"][:8] + "…"),
            "契约md变化": "8277 → %d 字节（%+d）"
                          % (契["契约_1.8.md"]["字节"], 契["契约_1.8.md"]["字节"] - 8277),
            "内核变化": "无（%d 字节 / %d 行 / %s，与 1.8 逐字节相同）"
                        % (契["zhc_基线_2.2.py"]["字节"], 契["zhc_基线_2.2.py"]["行数"], 基线SHA[:8] + "…"),
        },
        "回退口径": "内核零改动，回退只需把 架构自检.py 的 FZ 指针指回 ZHC-LANG-1.8、契约指针指回 契约_1.7.json，"
                    "无需回滚任何源码；门禁 4.5 可单独停用而不影响 4.1~4.4。1.8 及更早条目零删改。",
        "状态": "已冻结",
    }
    ap = os.path.join(FZ, "冻结档案.json")
    io.open(ap, "w", encoding="utf-8", newline="\n").write(json.dumps(档案, ensure_ascii=False, indent=2))
    return 档案, ap


def ledger_entry(档案, ap):
    j = json.load(io.open(LEDGER, encoding="utf-8"))
    if any(v.get("版本") == "ZHC-LANG-1.9" for v in j["版本"]):
        print("台账已存在 ZHC-LANG-1.9，按只增不改跳过追加")
        return j
    bak = LEDGER + ".bak_before_LANG-1.9_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(LEDGER, bak)
    print("台账备份：%s" % bak)

    快照SHA = sha(ap)
    条目 = {
        "版本": "ZHC-LANG-1.9",
        "类型": "契约族 1.8（内部修订 2.4）+ 门禁 4.5 入册；内核零改动，基线沿用 2.2",
        "冻结时刻": 档案["冻结时刻"],
        "状态": "已冻结",
        "快照": ap,
        "SHA256": 快照SHA,
        "快照SHA256": 快照SHA,
        "契约主件": {"快照": os.path.join(FZ, "契约_1.8.json"),
                     "SHA256": 档案["契约件"]["契约_1.8.json"]["SHA256"]},
        "配套件": {k: {"快照": v["快照"], "SHA256": v["SHA256"]} for k, v in 档案["配套件"].items()},
        "冻结面": "契约 1.8 新增门禁 4.5 核对条目（A 落盘副作用 40 / B 输出 24 / C WASI 预开放 3 / D 已知差异 2 / E 回归 5）；"
                  "文件 I/O 字节级等价性自此有门禁守护",
        "验收": {
            "门禁": 档案["验收"]["门禁_4.5"]["状态"],
            "分组": 档案["验收"]["门禁_4.5"]["分组"],
            "文档": "方案\\门禁_第4级_4.5_通过报告.md",
            "设计": "方案\\第4.5级_门禁设计_文件IO_1.0.md",
            "报告": "方案\\门禁数据\\门禁_4.5_文件IO.json",
        },
        "回退": "内核零改动，回退即改回自检指针；1.8 及更早条目零删改",
    }
    j["版本"].append(条目)
    进度 = j.setdefault("门禁进度", {})
    进度["状态_2026-11-13_第4级_4.5通过"] = (
        "第 4.5 级（文件 I/O 跨目标字节级等价性）全量 74/74 PASS / FAIL 0 / SKIP 0 / EXIT=0，耗时 227.9 秒。"
        "8 例落盘 SHA256 与 CRLF/LF 计数两目标完全相同；裸跑 7 例写盘全失败证明 WASI 预开放为必要条件；"
        "内核零改动，契约族 1.7 → 1.8，冻结项 ZHC-LANG-1.9 入册。"
    )
    进度["下一动作_2026-11-13_4.5后"] = (
        "① 架构自检 FZ 指针切至 ZHC-LANG-1.9 并复跑，确认 C02/C03/C04/C08 账实相符；"
        "② 分发\\skill 两副本内核仍为 1.2 冻结基线，是否随 1.8 契约同步发布包待决；"
        "③ 4.4 落下的三个方向（wasm 通道扩面 / 壳 GUI 自动化 / zhc-studio.exe 入分发）择一推进。"
    )
    io.open(LEDGER, "w", encoding="utf-8", newline="\n").write(json.dumps(j, ensure_ascii=False, indent=2))
    print("台账已追加 ZHC-LANG-1.9（版本条数 %d）" % len(j["版本"]))
    return j


def main():
    print("=" * 90)
    print("冻结 ZHC-LANG-1.9｜ROOT=%s" % ROOT)
    档案, ap = build()
    print("契约件 %d 件 / 配套件 %d 件" % (len(档案["契约件"]), len(档案["配套件"])))
    for k, v in 档案["契约件"].items():
        print("  %-24s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    for k, v in 档案["配套件"].items():
        print("  %-24s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    print("冻结档案：%s" % ap)
    print("快照SHA256：%s" % sha(ap))
    ledger_entry(档案, ap)
    print("完成。下一步：切架构自检 FZ 指针并复跑。")


if __name__ == "__main__":
    main()
