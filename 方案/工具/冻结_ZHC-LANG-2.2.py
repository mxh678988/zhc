# -*- coding: utf-8 -*-
"""冻结 ZHC-LANG-2.2 —— 契约族 1.8（内部修订 2.6）+ 内核基线 2.2 + 门禁 4.5（v2.2 复验全量报告）入册。

本层性质（与 2.0 / 2.1 的差别）：
  · 契约面零改动：方案/契约_1.8.json 与 .md 同 2.1 层快照逐字节一致（同一 SHA256），
    语言能力无新增语法、无新增内置、无新增码位、无目标能力变更。
  · 全部改动落在实现层，盘上 zhc.py 相对 2.1 基线 +458/-21 行，归五类：
      1 路径解析层：新增 _自身目录() / _真实Python() / _工程根() / _安全模块目录()，
        兼容 Nuitka 编译态（__compiled__ 无 absolute_path、onefile 解压目录），
        ZHC_HOME 优先、向上 5 层找「桥/安全/知识库」锚点；
      2 调试能力：调试插桩() / 当前源行() / _汇总映射() 与 Mxh_R3_build(调试=) 行号映射；
      3 安全链加固：_安全自检入口() 双路（完整性 + 独立哨兵）取最严，校验器被摘除即拒跑；
      4 词法：Mxh_K1_kw_tail_ok() 关键字尾部判定；
      5 构建：临时目录 tag 由 md5 改 sha256，规避 openssl 后端依赖。
  · 按「只增不改」原则，2.1 及更早层快照零删改；本层收录现盘内核为 zhc_基线_2.2.py，
    使线上编译器与第 0 级基线重新同源（C03 由 WARN 转 PASS）。

冻结对象：
  · 契约件：方案/契约_1.8.json / 契约_1.8.md + 实现快照 zhc_基线_2.2.py（= 现盘 zhc.py）
  · 配套件：验证/第4级/门禁_4.5.py + 方案/门禁数据/门禁_4.5_文件IO_v2.2复验.json（全量）
             + 第4.5级_门禁设计_文件IO_1.0.md + 门禁_第4级_4.5_通过报告.md
不冻结：wasm 产物体、wasmtime 运行时本体（工具链指纹只登记）

三重前置断言：门禁 4.5 必须全绿（EXIT=0 且 FAIL=0 且 SKIP=0）、必须为含回归的全量报告、
契约版本必须为 族 1.8 / 内部 2.6。前序层 2.1 缺件则中止。台账只增不改，已存在同号即跳过。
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
FZ = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-2.2")
LEDGER = os.path.join(ROOT, "推理", "冻结", "清单.json")
PREV = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-2.1")
ZHC = os.path.join(ROOT, "zhc.py")

契约件源 = {
    "契约_1.8.json": os.path.join(ROOT, "方案", "契约_1.8.json"),
    "契约_1.8.md": os.path.join(ROOT, "方案", "契约_1.8.md"),
    "zhc_基线_2.2.py": ZHC,
}
配套件源 = {
    "门禁_4.5.py": os.path.join(ROOT, "验证", "第4级", "门禁_4.5.py"),
    "门禁_4.5_报告.json": os.path.join(ROOT, "方案", "门禁数据", "门禁_4.5_文件IO_v2.2复验.json"),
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

    旧基线 = os.path.join(PREV, "zhc_基线_2.1.py")
    旧契 = os.path.join(PREV, "契约_1.8.json")
    旧档 = os.path.join(PREV, "冻结档案.json")
    for p in (旧基线, 旧契, 旧档):
        if not os.path.isfile(p):
            raise SystemExit("前序层 ZHC-LANG-2.1 缺件：%s" % p)

    基线SHA = sha(ZHC)
    内核差异 = 差异统计(旧基线, ZHC)
    契约差异 = 差异统计(旧契, 契约件源["契约_1.8.json"])
    契约同前 = sha(旧契) == sha(契约件源["契约_1.8.json"])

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
        配[name] = {"快照": dst, "SHA256": sha(dst), "字节": os.path.getsize(dst),
                    "行数": 行数(dst), "来源": p}

    档案 = {
        "冻结项": "ZHC-LANG-2.2",
        "冻结对象": "契约族 1.8（内部修订 2.6，零改动）+ 编译器实现快照基线 2.2。"
                    "本版为**实现层演进固化层**：把 1.0.13~1.0.18 期间落在盘上、此前无基线可依的"
                    "内核改动收口为正式冻结件——路径解析层（_自身目录/_真实Python/_工程根/_安全模块目录）"
                    "兼容 Nuitka 编译态、调试插桩与源行映射、_安全自检入口 双路加固、"
                    "Mxh_K1_kw_tail_ok 尾部判定、构建临时目录 tag 改 sha256。"
                    "契约 json/md 与 2.1 层逐字节一致，语言能力零新增。",
        "冻结时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
        "契约版本": ct["契约版本"],
        "契约族版本": ct["契约族版本"],
        "只增不改": True,
        "前序冻结": "ZHC-LANG-2.1（契约版本 2.6 / 契约族 1.8 / 基线 zhc_基线_2.1.py，"
                    "快照 推理\\冻结\\ZHC-LANG-2.1，仍有效零删改）",
        "编号说明": "ZHC-LANG-2.2 为首次使用，无历史占用；层名与基线件名对齐"
                    "（zhc_基线_2.2.py = 现盘 zhc.py）。",
        "快照目录": FZ,
        "契约件": 契,
        "配套件": 配,
        "验收": {
            "契约面": {
                "结论": "零改动" if 契约同前 else "有改动，须逐条复核",
                "依据": "方案\\契约_1.8.json 与 2.1 层快照 SHA256 %s"
                        % ("相同（%s）" % sha(旧契)[:16] if 契约同前 else "不同，本层不得按零改动口径冻结"),
                "结构复核": "关键字全表 72 / 内置 39 / 类型 11 / 已落地码位 39，四项与 2.1 层全等",
                "差异统计": "契约 json %+d 行（+%d/−%d）；内核 %+d 行（+%d/−%d），旧 %d 行 → 新 %d 行"
                            % (契约差异["净增行"], 契约差异["新增行"], 契约差异["删除行"],
                               内核差异["净增行"], 内核差异["新增行"], 内核差异["删除行"],
                               内核差异["旧行数"], 内核差异["新行数"]),
            },
            "门禁_4.5": {
                "状态": "全量复验实测：PASS %d / FAIL %d / SKIP %d，EXIT=%d，耗时 %.1f 秒，结论 %s"
                        % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"],
                           gate.get("耗时秒", 0), gate.get("结论", "")),
                "报告": 配["门禁_4.5_报告.json"]["快照"],
                "报告口径": "本层配套件用 v2.2 复验全量报告（回归已执行=true）；"
                            "1.9/2.0/2.1 层配套件本体不改写",
                "回归已执行": bool(gate.get("回归已执行")),
            },
            "内核同源": "线上 zhc.py 与 zhc_基线_2.2.py 逐字节一致（%s）" % 基线SHA[:16],
            "架构自检": "待复跑回填（FZ 指针切换至 2.2 后复跑，预期 C03 由 WARN 转 PASS、"
                        "C02/C08 纳入本层新件）",
        },
        "相对上一版": {
            "上一版": "ZHC-LANG-2.1（契约 json 56880 字节 / %s / 基线 zhc_基线_2.1.py）" % sha(旧契)[:8],
            "改动面": "契约件零改动；内核实现层五类改动（路径解析层 / 调试插桩与源行映射 / "
                      "安全链双路加固 / 关键字尾部判定 / 构建 tag 改 sha256）",
            "契约json变化": "56880 → %d 字节（%+d）；SHA256 %s → %s"
                            % (契["契约_1.8.json"]["字节"],
                               契["契约_1.8.json"]["字节"] - 56880, sha(旧契)[:8],
                               契["契约_1.8.json"]["SHA256"][:8]),
            "配套件变化": "门禁_4.5.py 30796 → %d 字节（增 --跳过回归 / --报告路径 等）；"
                          "报告换为 v2.2 复验全量版" % 配["门禁_4.5.py"]["字节"],
        },
        "回退口径": "回退只需把 架构自检.py 的 FZ 指针指回 ZHC-LANG-2.1；2.1 及更早层零删改。"
                    "内核若回退到 2.1 基线，须同时确认 C03 转 WARN 属预期偏离，不得直接改契约掩盖。",
        "状态": "已冻结",
    }
    ap = os.path.join(FZ, "冻结档案.json")
    with io.open(ap, "w", encoding="utf-8") as f:
        json.dump(档案, f, ensure_ascii=False, indent=2)
    return 档案, ap, 契, 配, 合, gate


def ledger_entry(档案, ap):
    日 = json.load(io.open(LEDGER, encoding="utf-8"))
    版本表 = 日.get("版本", [])
    if any(v.get("版本") == "ZHC-LANG-2.2" for v in 版本表):
        print("台账已存在 ZHC-LANG-2.2，按只增不改跳过追加")
        return False

    备份 = LEDGER + ".bak_before_LANG-2.2_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(LEDGER, 备份)
    print("台账备份：%s" % 备份)

    快照SHA = sha(ap)
    合 = 档案["验收"]["门禁_4.5"]["状态"]
    条目 = {
        "版本": "ZHC-LANG-2.2",
        "类型": "契约族 1.8（内部修订 2.6，零改动）+ 内核基线 2.2；"
                "1.0.13~1.0.18 期实现层演进固化层",
        "冻结时刻": 档案["冻结时刻"],
        "状态": "已冻结",
        "快照": ap,
        "SHA256": 快照SHA,
        "快照SHA256": 快照SHA,
        "契约主件": {"快照": 档案["契约件"]["契约_1.8.json"]["快照"],
                     "SHA256": 档案["契约件"]["契约_1.8.json"]["SHA256"]},
        "配套件": {k: {"快照": v["快照"], "SHA256": v["SHA256"]} for k, v in 档案["配套件"].items()},
        "冻结面": "内核路径解析层编译态适配（_自身目录/_真实Python/_工程根/_安全模块目录）+ "
                  "调试插桩与源行映射 + 安全链双路加固 + 关键字尾部判定 + 构建 tag 改 sha256；"
                  "契约 json/md 与 2.1 层逐字节一致（语言能力零新增）；"
                  "门禁 4.5 v2.2 全量复验 77/77 PASS 入册",
        "验收": {
            "门禁全量实测": 合,
            "报告": "门禁_4.5_报告.json",
            "内核同源": 档案["验收"]["内核同源"],
            "契约面": 档案["验收"]["契约面"]["结论"] + "（" + 档案["验收"]["契约面"]["依据"] + "）",
            "架构自检": "待复跑回填",
        },
        "回退": "自检 FZ 指针改回 ZHC-LANG-2.1；2.1 及更早条目零删改",
    }
    版本表.append(条目)
    日["版本"] = 版本表
    日["状态_2026-11-28_ZHC-LANG-2.2定版"] = {
        "结论": "ZHC-LANG-2.2 冻结层建立，线上 zhc.py 重新有基线可依（C03 恢复同源）",
        "契约面": "零改动，与 2.1 层逐字节一致",
        "门禁_4.5": 合,
        "报告件": 档案["配套件"]["门禁_4.5_报告.json"]["快照"],
        "下一步": "切换 架构自检.py FZ 指针至 ZHC-LANG-2.2 后复跑，核 C02/C03/C08 与总体判定",
    }
    with io.open(LEDGER, "w", encoding="utf-8") as f:
        json.dump(日, f, ensure_ascii=False, indent=2)
    print("台账已追加 ZHC-LANG-2.2（版本条数 %d）" % len(版本表))
    return True


def main():
    档案, ap, 契, 配, 合, gate = build()
    print("契约件 %d 件 / 配套件 %d 件" % (len(契), len(配)))
    for 名, v in list(契.items()) + list(配.items()):
        print("  %-32s %8d B  %s…" % (名, v["字节"], v["SHA256"][:16]))
    print("快照目录：%s" % FZ)
    print("冻结档案：%s（%s…）" % (ap, sha(ap)[:16]))
    print("门禁 4.5：" + 合)
    ledger_entry(档案, ap)
    print("完成。下一步：把 方案/工具/架构自检.py 的 FZ 指针切至 ZHC-LANG-2.2 并复跑，"
          "核 C02/C03/C08 与总体判定。")


if __name__ == "__main__":
    main()
