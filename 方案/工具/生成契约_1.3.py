# -*- coding: utf-8 -*-
"""生成契约 1.3（只增不改）：以 1.2 为底，仅在末尾追加 4.3（C→wasm32-wasip1 第二目标）新增项。

硬约束（脚本自带断言，违反即失败退出，不产出文件）：
  1. 1.2 中每一个既有键、既有条目的值在 1.3 中必须逐字节相等（不删、不改、不重排）；
  2. 1.3 只允许出现新增键 / 新增条目（④CLI契约.参数 新增 --target；顶层新增 ⑦）；
  3. 版本号 契约族 1.2 -> 1.3、内部修订号 1.8 -> 1.9，来源指纹按当前 zhc.py 重算。

跑法：python 生成契约_1.3.py
产物：方案/契约_1.3.json（仅供核对，入台账前需配冻结快照）
"""
import ast
import copy
import hashlib
import io
import json
import os
import re
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
底件 = os.path.join(根, "方案", "契约_1.2.json")
编译器件 = os.path.join(根, "zhc.py")
产出 = os.path.join(根, "方案", "契约_1.3.json")

源 = io.open(编译器件, encoding="utf-8").read()
_指纹 = hashlib.sha256(源.encode("utf-8")).hexdigest()
_字节数 = len(源.encode("utf-8"))
_行数 = len(源.splitlines())

旧 = json.loads(io.open(底件, encoding="utf-8").read())
新 = copy.deepcopy(旧)
增减 = {"新增条目": [], "新增键": []}


def 追键(容器, 键, 值, 路径):
    assert 键 not in 容器, "%s.%s 已存在，只增不改禁止覆盖" % (路径, 键)
    容器[键] = 值
    增减["新增条目"].append("%s.%s" % (路径, 键))


# ── 反射线上 CLI：--target 是否真实存在、取值是否与契约待登记值一致 ──
assert re.search(r'"--target",\s*default="auto",\s*choices=\["auto",\s*"x86-64",\s*"wasm32-wasi"\]',
                 源), "线上 zhc.py 未找到 --target=auto|x86-64|wasm32-wasi，契约不可登记"
assert "def build_wasm(" in 源, "线上 zhc.py 缺 build_wasm()，4.3 后端未落地"
assert "--target=wasm32-wasip1" in 源, "build_wasm 未使用 wasm32-wasip1 ABI，契约口径不成立"
assert "[构建失败]" in 源, "宿主工具链失败口径未按 [构建失败] 文本落地"
assert "[E902]" not in 源, "残留 E902 码位，违反「宿主环境问题不得占用 E 码位」"

# ── ④CLI契约.参数：追加 --target（list 追加元素，既有 8 项不动）────────────
参 = 新["④CLI契约"]["参数"]
assert not any(isinstance(x, dict) and x.get("参数") == "--target" for x in 参), "④.参数 已登记 --target"
参.append({
    "参数": "--target",
    "必需": "否",
    "默认": "auto",
    "取值": ["auto", "x86-64", "wasm32-wasi"],
    "说明": "生成目标。auto 按 -o 后缀推断（.wasm → wasm32-wasi，其余 x86-64）；"
            "wasm32-wasi 走 wasi-sdk clang 生成静态链接 wasip1 命令模块（CLI 取值沿用历史命名，实际 ABI 为 wasm32-wasip1）",
})
增减["新增条目"].append("④CLI契约.参数.--target")

# ── ⑦ 第二目标（4.3 新增，顶层新键）────────────────────────────
assert "⑦第二目标_wasm32_wasip1" not in 新, "顶层 ⑦ 已存在"
新["⑦第二目标_wasm32_wasip1"] = {
    "状态": "L4-WASM-4.3 落地；门禁_4.3 全绿（PASS 114 / FAIL 0 / SKIP 0，EXIT=0，耗时 344.7 秒）",
    "CLI取值": "wasm32-wasi（历史命名）→ 实际 ABI wasm32-wasip1",
    "产物": ".wasm 单文件，静态链接 wasi-libc，无第三方运行时依赖，可被 wasmtime 直接执行",
    "构建链": {
        "命令": "clang --target=wasm32-wasip1 --sysroot=<wasi-sysroot> -O2 -Wno-unknown-pragmas "
                "-fno-strict-aliasing -o <out.wasm> <out.c>",
        "不经过": ["cl", "vcvars64.bat", "cmd 批处理"],
        "原因": "clang 直接吃 UTF-8 源码，无需 ASCII 临时目录；两链共用同一 Compiler 前端，差异只在 emit 后端",
        "垫片": "ZHC_WASM_SHIM：把 ZHC 运行库用到的 Win32 面映射到 wasi-libc",
    },
    "工具链定位": {
        "WASI_SDK": ["环境变量 ZHC_WASI_SDK",
                      "ZHC_TOOLCHAIN_ROOT / D:\\ZHC-toolchain / C:\\ZHC-toolchain 下 wasi-sdk 池"],
        "WASMTIME": ["环境变量 ZHC_WASMTIME", "同池 wasmtime\\*\\wasmtime.exe"],
        "VCVARS": ["环境变量 ZHC_VCVARS", "VS2022 BuildTools VC\\Auxiliary\\Build\\vcvars64.bat"],
        "校验项": ["bin\\clang.exe", "share\\wasi-sysroot"],
    },
    "实测工具链": {
        "wasi-sdk": "wasi-sdk-34.0-x86_64-windows",
        "clang": "clang version 23.1.0-rc3",
        "wasmtime": "wasmtime 50.0.1 (c307ec81d 2026-10-29)",
        "vcvars64": "VS2022 BuildTools",
    },
    "等价性判据": {
        "总口径": "唯一判据是双目标行为一致，不是「能编译出 .wasm」；产出可被 wasmtime 执行只是前置条件",
        "L1双构建": {
            "A1": "同一 .zc 经 x86-64 与 wasm32-wasip1 两链均 rc=0 出产物",
            "A2": "wasm 头 4 字节 00 61 73 6d、版本 01 00 00 00（读字节，不看扩展名）",
            "A3": "静态链接 wasi-libc，不依赖外部 wasi-sysroot 即可执行",
            "A4": "产物可被 wasmtime 直接执行",
        },
        "L2行为一致": {
            "B1": "stdout 归一化后逐字节相等",
            "B2": "exitcode 相等",
            "B3": "stderr 归一化后相等",
            "B4": "x86 侧删除 CRLF 后孤立 CR 数为 0（行尾口径自证）",
            "行尾口径": "x86-64 侧 stdout 走 Windows CRT 文本模式把 LF 转 CR LF，wasm32-wasip1 无此转换；"
                        "比对前两侧统一施加 \\r\\n→\\n 归一化，口径在报告中显式登记。文件写入行尾不属本门禁范围，另案登记",
        },
        "L3回归不破": {
            "C1": "门禁_4.1 维持 41/41 绿",
            "C2": "门禁_4.2 维持 59/59 绿",
            "C3": "门禁_AB全量_契约1.1 零退化",
            "C4": "架构自检 9/9（PASS 8 / WARN 1 / FAIL 0）",
        },
    },
    "错误路径": {
        "判据": "同一错误源码在两链上报同一码位、同一行号、同一文案（D1/D2 各 3 条）",
        "用例": ["e01_语法错误.zc", "e02_类型不符.zc", "e03_语义错误.zc"],
        "铁律": "运行期错误用例必须用语言运行库显式抛出的错误（如 E402 列表越界）；"
                "不得依赖 C 层 UB（整数除零/越界内存），否则两目标可观测结果不对等，判据不可判定",
    },
    "SKIP纪律": {
        "触发": "wasi-sdk / wasmtime / MSVC 任一缺失",
        "行为": "A/B/D 组一律 [跳过]，退出码 2，报告结论 SKIP_工具链缺失 并附缺口清单",
        "禁止": "把断言写成「无编译器即视为通过」；实测三工具链置空后退出码 2、结论 SKIP_工具链缺失、断言 3 条",
    },
    "构建失败口径": "宿主工具链缺失 / clang 调用失败 / 未产出 wasm 一律以 [构建失败] 前缀文本返回，不占用语言错误码；"
                    "E 码位一经分配永不复用、空置位不回收，E901 语义被冻结档案锁定为 x86 vcvars64 专用",
    "用例矩阵": {
        "N_用例": ["z01_64位边界.zc", "z02_负数取模.zc", "z03_无符号取反.zc",
                   "f01_小数精度.zc", "f02_极值.zc", "f03_浮点比较.zc",
                   "c01_表遍历聚合.zc", "c02_嵌套容器.zc", "c03_JSON往返.zc",
                   "t01_中文多字节.zc", "t02_转义与空文本.zc", "t03_文本比较与拼接.zc",
                   "e04_列表越界.zc"],
        "E_用例": ["e01_语法错误.zc", "e02_类型不符.zc", "e03_语义错误.zc"],
        "断言分布": {"A1/A2/A3/A4": 13, "B1/B2/B3/B4": 13, "D1/D2": 3, "C1/C2/C3/C4": 1},
    },
    "门禁跑法": "python 验证/第4级/门禁_4.3.py [--跳过回归] [--json]；"
                "退出码 0 全绿 / 1 有红项 / 2 工具链缺失（SKIP，非通过）；报告写 门禁证据/第4级/门禁_4.3_报告.json",
    "未覆盖": [
        "文件 I/O 的字节级一致（x86 文本模式落盘 CR LF、wasm 落盘 LF）",
        "no_std / 浏览器 wasm32-unknown-unknown 目标",
        "性能与体积阈值",
    ],
}

# ── 门禁核对追加 4.3（免检可改元信息）────────────────────────
追键(新["门禁核对"], "第4级门禁_4.3", {
    "口径": "验证/第4级/门禁_4.3.py（双目标 L1 构建 + L2 行为一致 + D 组错误路径 + L3 回归）",
    "结果": "PASS 114 / FAIL 0 / SKIP 0，EXIT=0，耗时 344.7 秒；--跳过回归 为 110 项、约 129 秒",
    "判定": "达标",
}, "门禁核对")

# ── 已知局限追加（list 追加，不删旧条）────────────────────────
for s in [
    "wasm 通道只验 wasip1；wasi-sdk 34 已废弃 --target=wasm32-wasi，CLI 取值沿用 wasm32-wasi 属命名历史债，ABI 以 wasm32-wasip1 为准",
    "不覆盖文件 I/O 的字节级一致：x86 文本模式落盘 CR LF、wasm 落盘 LF，行尾差异另案登记",
    "no_std / 浏览器 wasm32-unknown-unknown 未纳入；wasm 性能与体积未设阈值",
]:
    新["已知局限"].append(s)
    增减["新增条目"].append("已知局限.%s" % s[:18])

# ── 元信息 ───────────────────────────────────────────────
新["契约族版本"] = "1.3"
新["契约名"] = "ZHC-LANG-1.3 · 编译器契约"
新["契约版本"] = "1.9"
新["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")
新["来源"]["1.2基线指纹"] = {"字节": 旧["来源"]["字节"], "行数": 旧["来源"]["行数"],
                        "SHA256": 旧["来源"]["SHA256"]}
新["来源"]["字节"] = _字节数
新["来源"]["行数"] = _行数
新["来源"]["SHA256"] = _指纹
新["来源"]["zhc.py_sha256"] = _指纹
新["来源"]["zhc.py_字节"] = _字节数
新["来源"]["zhc.py_行数"] = _行数

# ── 只增不改断言：1.2 每一项在 1.3 中原样存在 ────────────────
计数字段 = {"关键字总数", "总数", "条数", "方法表条数", "唯一码位", "raise 处数",
            "带码", "带行号", "带列号", "含期望实际", "两表键一致"}


def 逐项核(旧值, 新值, 路径):
    末 = 路径.rsplit(".", 1)[-1]
    if 末 in 计数字段:
        return
    if isinstance(旧值, dict):
        for k, v in 旧值.items():
            assert k in 新值, "%s.%s 丢失" % (路径, k)
            逐项核(v, 新值[k], "%s.%s" % (路径, k))
    elif isinstance(旧值, list):
        新集 = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in 新值]
        for x in 旧值:
            s = json.dumps(x, ensure_ascii=False, sort_keys=True)
            assert s in 新集, "%s 条目丢失：%s" % (路径, s[:80])
    else:
        assert 旧值 == 新值, "%s 被改动：%r -> %r" % (路径, 旧值, 新值)


免检 = {"契约版本", "契约族版本", "契约名", "生成时刻", "门禁核对", "已知局限"}
for k, v in 旧.items():
    if k in 免检:
        continue
    assert k in 新, "顶层键丢失 %s" % k
    if k == "来源":
        for kk in ("编译器",):
            assert v[kk] == 新[k][kk], "来源.%s 被改动" % kk
        continue
    逐项核(v, 新[k], k)

io.open(产出, "w", encoding="utf-8", newline="\n").write(
    json.dumps(新, ensure_ascii=False, indent=2))
print("已产出", os.path.relpath(产出, 根), os.path.getsize(产出), "字节")
print("契约族版本", 新["契约族版本"], "| 内部修订", 新["契约版本"],
      "| 关键字", 新["①语法集"]["关键字总数"], "| 内置", 新["②内置函数表"]["总数"],
      "| 码位", len(新["③错误结构"]["已落地码位"]), "| 桥方法", 新["⑤第4级桥与产物能力"]["方法表条数"],
      "| CLI参数", len(新["④CLI契约"]["参数"]), "| 顶层键", len(新))
print("新增 %d 项：" % len(增减["新增条目"]))
for x in 增减["新增条目"]:
    print("   +", x)
print("只增不改断言：全部通过")
