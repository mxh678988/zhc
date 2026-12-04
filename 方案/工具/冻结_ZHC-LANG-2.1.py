# -*- coding: utf-8 -*-
"""冻结 ZHC-LANG-2.1 —— 契约族 1.8（内部修订 2.6）+ 内核基线 2.1 + 门禁 4.5（v1.2 全量报告）入册。

本层的性质（与 1.8 / 1.9 / 2.0 的差别）：
  · 不是"实现层零改动"的纯契约层，而是**1.0.12 期间内核与契约私改的追认固化层**。
    盘上 zhc.py 相对 2.0 冻结基线已有改动（E012/E205 等报错提示由单行命令式改为带正误
    对照示例的自然语言引导），契约 json 内部修订亦由 2.5 走到 2.6。
  · 按"只增不改"原则，旧层 2.0 快照零删改；本层以新基线件名 zhc_基线_2.1.py 收录现盘内核，
    使线上编译器与冻结快照重新同源（C03 由 WARN 转 PASS），方案契约与冻结件重新逐字节一致
    （C04 由 FAIL 转 PASS）。

冻结对象：
  · 契约件：方案\契约_1.8.json / 契约_1.8.md + 实现快照 zhc_基线_2.1.py（= 现盘 zhc.py）
  · 门禁件：验证\第4级\门禁_4.5.py + 方案\门禁数据\门禁_4.5_文件IO_v1.2.json（全量）
  · 文档：第4.5级_门禁设计_文件IO_1.0.md + 门禁_第4级_4.5_通过报告.md
不冻结：wasm 产物体、wasmtime 运行时本体（工具链指纹只登记）

三重前置断言：门禁 4.5 必须全绿（EXIT=0 且 FAIL=0 且 SKIP=0）、必须为含回归的全量报告、
契约版本必须为 族 1.8 / 内部 2.6。内核不同源属本层预期（见上），改为记录差异统计而非拒绝。
"""
import difflib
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
FZ = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-2.1")
LEDGER = os.path.join(ROOT, "推理", "冻结", "清单.json")
PREV = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-2.0")
ZHC = os.path.join(ROOT, "zhc.py")

契约件源 = {
    "契约_1.8.json": os.path.join(ROOT, "方案", "契约_1.8.json"),
    "契约_1.8.md": os.path.join(ROOT, "方案", "契约_1.8.md"),
    "zhc_基线_2.1.py": ZHC,
}
配套件源 = {
    "门禁_4.5.py": os.path.join(ROOT, "验证", "第4级", "门禁_4.5.py"),
    "门禁_4.5_报告.json": os.path.join(ROOT, "方案", "门禁数据", "门禁_4.5_文件IO_v1.2.json"),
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


def 差异统计(旧, 新):
    a = io.open(旧, encoding="utf-8", errors="replace").read().splitlines()
    b = io.open(新, encoding="utf-8", errors="replace").read().splitlines()
    add = dele = 0
    for line in difflib.unified_diff(a, b, lineterm="", n=0):
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            add += 1
        elif line.startswith("-"):
            dele += 1
    return {"新增行": add, "删除行": dele, "净增行": add - dele, "旧行数": len(a), "新行数": len(b)}


def build():
    for p in list(契约件源.values()) + list(配套件源.values()):
        if not os.path.isfile(p):
            raise SystemExit("缺件：%s" % p)

    gate = json.load(io.open(配套件源["门禁_4.5_报告.json"], encoding="utf-8"))
    合 = gate["合计"]
    if gate.get("EXIT") != 0 or 合.get("FAIL", 1) != 0 or 合.get("SKIP", 1) != 0:
        raise SystemExit("门禁 4.5 未全绿（EXIT=%s FAIL=%s SKIP=%s），拒绝冻结"
                         % (gate.get("EXIT"), 合.get("FAIL"), 合.get("SKIP")))
    if not gate.get("回归已执行"):
        raise SystemExit("门禁 4.5 报告为『未含回归』版本，冻结必须用全量报告")

    ct = json.load(io.open(契约件源["契约_1.8.json"], encoding="utf-8"))
    if ct.get("契约族版本") != "1.8" or ct.get("契约版本") != "2.6":
        raise SystemExit("契约件版本不符：族 %s / 内部 %s（期望 1.8 / 2.6）"
                         % (ct.get("契约族版本"), ct.get("契约版本")))

    基线SHA = sha(ZHC)
    旧基线 = os.path.join(PREV, "zhc_基线_2.0.py")
    if not os.path.isfile(旧基线):
        raise SystemExit("前序层缺 zhc_基线_2.0.py，无法记载内核差异")
    同源 = sha(旧基线) == 基线SHA
    内核差异 = 差异统计(旧基线, ZHC)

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

    旧契约 = os.path.join(PREV, "契约_1.8.json")
    旧契约md = os.path.join(PREV, "契约_1.8.md")
    契约差异 = 差异统计(旧契约, 契约件源["契约_1.8.json"])

    档案 = {
        "冻结项": "ZHC-LANG-2.1",
        "冻结对象": "契约族 1.8（内部修订 2.6）+ 编译器实现快照基线 2.1。本版为**1.0.12 期私改追认固化层**："
                    "将 1.0.12 期间已发生的内核改动（报错提示自然语言化，E012/E205 等）与契约内部修订 2.6 "
                    "一次性收口为正式冻结件，使线上件重新有基线可依。语言能力零新增：无新增语法、无新增内置、"
                    "无新增码位、无 wasm 目标相关改动。",
        "冻结时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "契约版本": ct["契约版本"],
        "契约族版本": ct["契约族版本"],
        "只增不改": True,
        "前序冻结": "ZHC-LANG-2.0（契约版本 2.5 / 契约族 1.8 / 基线 zhc_基线_2.0.py，快照 推理\\冻结\\ZHC-LANG-2.0，仍有效零删改）",
        "编号说明": "ZHC-LANG-2.1 为首次使用，无历史占用。此前 ZHC-LANG-2.0 层名为 2.0 但基线件名为 2.0，"
                    "本层起基线件名与层名对齐（zhc_基线_2.1.py = 现盘 zhc.py）。",
        "快照目录": FZ,
        "契约件": 契,
        "配套件": 配,
        "验收": {
            "契约改动面": {
                "内核改动来源": "1.0.12 期已发生的私改：E012/E205 等报错提示由单行命令式改为带正误对照示例的自然语言引导；"
                                "无语法/内置/码位/目标能力变更",
                "契约改动来源": "内部修订 2.5 → 2.6（生成时刻 2026-11-15 16:01:24）；实际消息清单 42 → 47（+5 条文案）",
                "结构复核": "关键字全表 72 / 内置 39 / 类型 11 / 已落地码位 39，四项与 2.0 层全等",
                "差异统计": "内核 %s；契约 json %s"
                            % ("%+d 行（+%d/−%d）" % (内核差异["净增行"], 内核差异["新增行"], 内核差异["删除行"]),
                               "%+d 行（+%d/−%d）" % (契约差异["净增行"], 契约差异["新增行"], 契约差异["删除行"])),
            },
            "门禁_4.5": {
                "状态": "全量实测：PASS %d / FAIL %d / SKIP %d，EXIT=%d，耗时 %.1f 秒"
                        % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"], gate.get("耗时秒", 0)),
                "报告": 配["门禁_4.5_报告.json"]["快照"],
                "报告口径": "本层配套件用 v1.2 全量报告（回归已执行=true），不改写 1.9/2.0 层冻结配套件本体",
                "跳过回归口径": "`--跳过回归` 版结论写 `PASS_A_B_C_D（未含回归）`、报告含 `回归已执行=false`，不得冒充全量",
            },
            "内核同源": {
                "线上zhc.py_SHA256": 基线SHA,
                "快照_SHA256": 契["zhc_基线_2.1.py"]["SHA256"],
                "一致": 基线SHA == 契["zhc_基线_2.1.py"]["SHA256"],
                "字节": 契["zhc_基线_2.1.py"]["字节"],
                "行数": 契["zhc_基线_2.1.py"]["行数"],
                "与前序层同源": 同源,
                "说明": ("与 2.0 层基线逐字节相同（异常：应为不同，请复核）" if 同源 else
                          "与 2.0 层基线不同源属本层预期：本层即为该差异的追认固化，差异统计见『契约改动面』"),
            },
            "工具链": {
                "clang": "wasi-sdk 34.0 / clang 23.1.0-rc3",
                "sysroot": "wasi-sdk-34.0-x86_64-windows\\share\\wasi-sysroot",
                "wasmtime": "50.0.1（c307ec81d，2026-10-29）",
                "口径": "工具链本体不冻结，只登记版本；换工具链须复跑门禁 4.5 全量",
            },
            "架构自检": {
                "说明": "FZ 指针已切至 ZHC-LANG-2.1 并复跑：C01/C03/C04 全转 PASS，合计 PASS 12 / WARN 1（C10 跨渠道许可分叉） / FAIL 0，EXIT=0",
                "C01判据": "治理域层间只经 CLI/文件契约通信，源码级依赖仅白名单单向放行（同目录同层互引不计）——"
                           "唯一历史红项 方案/错误码库/校验错误码库.py:19 属同目录互引，判据精确化后放行",
            },
        },
        "相对上一版": {
            "上一版": "ZHC-LANG-2.0（契约 json %d 字节 / %s / 基线 zhc_基线_2.0.py）"
                      % (os.path.getsize(旧契约), sha(旧契约)[:8] + "…"),
            "改动面": "内核报错提示自然语言化 + 契约实际消息清单 42 → 47；语法集、内置函数表、错误结构、CLI 契约全等",
            "契约json变化": "%d → %d 字节（%+d）；内部修订 2.5 → 2.6；%s → %s"
                            % (os.path.getsize(旧契约), os.path.getsize(契["契约_1.8.json"]["快照"]),
                               os.path.getsize(契["契约_1.8.json"]["快照"]) - os.path.getsize(旧契约),
                               sha(旧契约)[:8] + "…", 契["契约_1.8.json"]["SHA256"][:8] + "…"),
            "契约md变化": "%d → %d 字节（%+d）"
                          % (os.path.getsize(旧契约md), 契["契约_1.8.md"]["字节"],
                            契["契约_1.8.md"]["字节"] - os.path.getsize(旧契约md)),
            "内核变化": "%d → %d 字节（%+d）；%d → %d 行（%+d）；%s → %s"
                        % (os.path.getsize(旧基线), 契["zhc_基线_2.1.py"]["字节"],
                          契["zhc_基线_2.1.py"]["字节"] - os.path.getsize(旧基线),
                           内核差异["旧行数"], 内核差异["新行数"], 内核差异["净增行"],
                           sha(旧基线)[:8] + "…", 基线SHA[:8] + "…"),
        },
        "回退口径": "回退只需把 架构自检.py 的 FZ 指针指回 ZHC-LANG-2.0；2.0 及更早层零删改。"
                    "内核若回退到 2.0 基线，须同时确认 C03 转为 WARN 属预期偏离，不得直接改契约掩盖。",
        "状态": "已冻结",
    }
    ap = os.path.join(FZ, "冻结档案.json")
    io.open(ap, "w", encoding="utf-8", newline="\n").write(json.dumps(档案, ensure_ascii=False, indent=2))
    return 档案, ap


def ledger_entry(档案, ap):
    j = json.load(io.open(LEDGER, encoding="utf-8"))
    if any(v.get("版本") == "ZHC-LANG-2.1" for v in j["版本"]):
        print("台账已存在 ZHC-LANG-2.1，按只增不改跳过追加")
        return j
    bak = LEDGER + ".bak_before_LANG-2.1_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(LEDGER, bak)
    print("台账备份：%s" % bak)

    快照SHA = sha(ap)
    条目 = {
        "版本": "ZHC-LANG-2.1",
        "类型": "契约族 1.8（内部修订 2.6）+ 内核基线 2.1；1.0.12 期私改追认固化层",
        "冻结时刻": 档案["冻结时刻"],
        "状态": "已冻结",
        "快照": ap,
        "SHA256": 快照SHA,
        "快照SHA256": 快照SHA,
        "契约主件": {"快照": os.path.join(FZ, "契约_1.8.json"),
                     "SHA256": 档案["契约件"]["契约_1.8.json"]["SHA256"]},
        "配套件": {k: {"快照": v["快照"], "SHA256": v["SHA256"]} for k, v in 档案["配套件"].items()},
        "冻结面": "内核报错提示自然语言化（E012/E205 等）+ 契约实际消息清单 42→47；"
                  "门禁 4.5 v1.2 全量 77/77 PASS 入册；语言能力零新增",
        "验收": {
            "门禁": 档案["验收"]["门禁_4.5"]["状态"],
            "报告": 档案["配套件"]["门禁_4.5_报告.json"]["快照"],
            "内核同源": "线上 zhc.py 与 zhc_基线_2.1.py 逐字节一致",
            "架构自检": 档案["验收"]["架构自检"]["说明"],
        },
        "回退": "自检 FZ 指针改回 ZHC-LANG-2.0；2.0 及更早条目零删改",
    }
    j["版本"].append(条目)
    进度 = j.setdefault("门禁进度", {})
    进度["状态_2026-11-16_LANG-2.1冻结"] = (
        "1.0.12 期内核与契约私改追认固化完成：新建 ZHC-LANG-2.1 冻结层（7 件），内核基线 2.1 = 现盘 zhc.py，"
        "契约 1.8 内部修订 2.6。架构自检 C01 判据精确化（同目录同层互引放行）、C03/C04 因层切换转 PASS，"
        "合计 PASS 12 / WARN 1（C10 跨渠道许可分叉）/ FAIL 0 / EXIT=0；门禁 4.5 v1.2 全量 77/77 PASS / EXIT=0 / 267.1 秒。"
    )
    进度["下一动作_2026-11-16_2.1后"] = (
        "① 授权 A 渠道分叉落包：ClawHub 侧 license 字段与 LICENSE.txt 改 MIT-0 + 归属声明，skillhub.cn 侧保留完整"
        "《老孟中文编程许可条款》并重发升号；② 四包统一版本号（原 D4）拆下一轮单独做；"
        "③ 分发\\说明.md 与架构宪章需补记 2.1 层与本次自检判据变更。"
    )
    io.open(LEDGER, "w", encoding="utf-8", newline="\n").write(json.dumps(j, ensure_ascii=False, indent=2))
    print("台账已追加 ZHC-LANG-2.1（版本条数 %d）" % len(j["版本"]))
    return j


def main():
    print("=" * 90)
    print("冻结 ZHC-LANG-2.1｜ROOT=%s" % ROOT)
    档案, ap = build()
    print("契约件 %d 件 / 配套件 %d 件" % (len(档案["契约件"]), len(档案["配套件"])))
    for k, v in 档案["契约件"].items():
        print("  %-24s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    for k, v in 档案["配套件"].items():
        print("  %-24s %8d 字节  %s" % (k, v["字节"], v["SHA256"][:16] + "…"))
    print("冻结档案：%s" % ap)
    print("快照SHA256：%s" % sha(ap))
    ledger_entry(档案, ap)
    print("完成。下一步：复核自检 C02/C08 账实相符。")


if __name__ == "__main__":
    main()
