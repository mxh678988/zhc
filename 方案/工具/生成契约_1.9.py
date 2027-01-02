# -*- coding: utf-8 -*-
"""生成 契约_1.9.json —— 在 1.8 之上新增 5 个内置函数（语言能力扩展版）。

本版语言能力实增：内置 39 -> 44，保留词 72 -> 77。
新增项：
  · 文件行数(路径)              整数
  · 读文件行(路径, 行号)        文本
  · 取字符(文本, 序号)          文本
  · 切分段数(文本, 分隔符)      整数
  · 切分段(文本, 分隔符, 序号)  文本

自带断言（任一不成立即不产出文件）：
  A. 白名单外 1.8 与 1.9 逐键逐值相等
  B. 5 个新条目与 zhc.py 的 BUILTIN_DOC / BUILTINS 同源（签名逐字相等、参数上下限相等）
  C. 计数自洽：保留词总数 = 纯关键字 + 同属保留词的内置函数名；
     且运行时 KEYWORDS 与关键字全表的差集恰为 10 个容器内置名
"""
import hashlib
import io
import json
import os
import sys
import time
import importlib.util

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = r"D:\DevEnv\zhc"
OLD = os.path.join(ROOT, "方案", "契约_1.8.json")
NEW = os.path.join(ROOT, "方案", "契约_1.9.json")
ZHC = os.path.join(ROOT, "zhc.py")

新增项 = ["文件行数", "读文件行", "取字符", "切分段数", "切分段"]
# 容器级内置名：刻意不进「关键字全表」的保留词计数（与 1.8 口径一致）
容器内置 = ["新建", "长度", "取元素", "置元素", "追加", "造列",
            "转JSON", "解JSON", "桥可用", "桥调用"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 展平(o, 前=""):
    if isinstance(o, dict):
        r = {}
        for k, v in o.items():
            r.update(展平(v, 前 + "/" + str(k)))
        return r or {前: {}}
    if isinstance(o, list):
        r = {}
        for i, v in enumerate(o):
            r.update(展平(v, 前 + "[%d]" % i))
        return r or {前: []}
    return {前: o}


def main():
    for p in (OLD, ZHC):
        if not os.path.isfile(p):
            raise SystemExit("缺件：%s" % p)

    # 载入内核，取内置函数的唯一来源
    spec = importlib.util.spec_from_file_location("zhcmod", ZHC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    old = json.load(io.open(OLD, encoding="utf-8"))
    new = json.loads(json.dumps(old))

    # ---- 断言 B：新条目与内核同源 ----
    条目 = new["②内置函数表"]["条目"]
    for n in 新增项:
        if n not in m.BUILTIN_DOC or n not in m.BUILTINS:
            raise SystemExit("内核缺内置：%s" % n)
        签名, 说明 = m.BUILTIN_DOC[n]
        少, 多, _ = m.BUILTINS[n]
        条目[n] = {"签名": 签名, "说明": 说明, "参数最少": 少, "参数最多": 多}
    if len(条目) != len(m.BUILTINS):
        raise SystemExit("条目数 %d 与内核内置数 %d 不等" % (len(条目), len(m.BUILTINS)))
    # 2.9 起：签名与说明一律从内核 BUILTIN_DOC 全量同源。
    # 1.8/1.9 只对新增项取内核值、其余沿用旧契约，导致容器 8 条说明与实现长期漂移
    # （「含列行的形状会还原成表」实为一厢情愿、造列失败返回值三档只写两档），此处收口。
    for n, (签名, 说明) in m.BUILTIN_DOC.items():
        if n not in 条目:
            raise SystemExit("契约缺内置条目：%s" % n)
        少, 多, _ = m.BUILTINS[n]
        条目[n] = {"签名": 签名, "说明": 说明, "参数最少": 少, "参数最多": 多}

    # ---- 断言 C：计数自洽 ----
    纯 = old["①语法集"]["纯关键字"]
    进表内置 = sorted(set(m.BUILTINS) - set(容器内置) - set(old["①语法集"]["关键字全表"]))
    全表 = list(old["①语法集"]["关键字全表"]) + [x for x in 新增项 if x not in old["①语法集"]["关键字全表"]]
    应保留词 = 纯 + (len(m.BUILTINS) - len(容器内置) - 1)   # 「输入」两表兼属，只计一次
    if len(全表) != 应保留词:
        raise SystemExit("关键字全表 %d 与自洽值 %d 不等" % (len(全表), 应保留词))
    运行时差集 = sorted(set(m.KEYWORDS) - set(全表))
    if 运行时差集 != sorted(容器内置):
        raise SystemExit("运行时 KEYWORDS 与全表的差集不是 10 个容器内置名：%r" % 运行时差集)

    new["契约名"] = "ZHC-LANG-1.9 · 编译器契约"
    new["契约版本"] = "2.7"
    new["契约族版本"] = "1.9"
    new["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")

    new["①语法集"]["关键字总数"] = len(全表)
    new["①语法集"]["保留词总数"] = len(全表)
    new["①语法集"]["关键字全表"] = 全表
    口 = new["①语法集"]["字段口径"]
    口["唯一正解"] = ("对外表述一律写『关键字 %d / 保留词 %d / 内置 %d / 类型 11 / 错误码 %s』"
                     % (纯, len(全表), len(条目), new["③错误结构"].get("已落地码位") and
                        len(new["③错误结构"]["已落地码位"]) or "39"))
    口["保留词总数"] = ("%d = 纯关键字 %d ＋ 同属保留词的内置函数名 %d；「输入」两表兼属，只计一次；"
                       "容器级内置名 10 个（新建/长度/取元素/置元素/追加/造列/转JSON/解JSON/桥可用/桥调用）"
                       "按 1.8 起的既有口径不入本表，另由 P4_NEW_WORDS 承担词法保护"
                       % (len(全表), 纯, len(m.BUILTINS) - len(容器内置) - 1))
    口["别名"]["关键字总数"] = "保留词总数的兼容别名，值 %d；读作纯关键字数即错（纯关键字为 %d）" % (len(全表), 纯)
    口["别名"]["关键字全表"] = ("保留词全表，共 %d 项：其中 %d 项为纯关键字（含组外「空」），"
                           "另 %d 项为同属保留词的内置函数名" % (len(全表), 纯, len(m.BUILTINS) - len(容器内置) - 1))

    new["②内置函数表"]["总数"] = len(条目)
    new["②内置函数表"]["两表键一致"] = True

    new["来源"]["字节"] = os.path.getsize(ZHC)
    new["来源"]["行数"] = io.open(ZHC, encoding="utf-8").read().count("\n") + 1
    new["来源"]["SHA256"] = sha(ZHC)
    new["来源"]["zhc.py_sha256"] = sha(ZHC)
    new["来源"]["zhc.py_字节"] = os.path.getsize(ZHC)
    new["来源"]["zhc.py_行数"] = io.open(ZHC, encoding="utf-8").read().count("\n") + 1
    new["来源"]["变更说明"] = (
        (old["来源"].get("变更说明", "") + " ‖ ") if old["来源"].get("变更说明") else "") + (
        "1.8 -> 1.9：语言能力实增 5 个内置函数——文件行数(路径)->整数、读文件行(路径,行号)->文本、"
        "取字符(文本,序号)->文本、切分段数(文本,分隔符)->整数、切分段(文本,分隔符,序号)->文本；"
        "内置函数表 %d -> %d、保留词总数 %d -> %d、关键字全表新增 5 项，纯关键字 44 / 类型 11 / 错误码 39 零变动。"
        "语法、语句形态、错误码分配、CLI 参数、桥方法表、协议面、wasm 目标声明全部零变更。"
        "立版动因：口语化闭环评测中题 18/42/45（逐行读文件）与题 49（逐字符拆解）反复失败，"
        "根因是语言层缺逐行读取与按位／按段取用能力，属能力缺口而非生成侧缺陷；"
        "补此 5 项后三类需求可在语言层闭环。新内置一律返回静态缓冲，文档已明示「不需 释放文本」，"
        "误用 释放文本 会触发裸 free 崩溃，故与 读文件 等堆分配返回值的释放约定严格区分。"
        % (len(old["②内置函数表"]["条目"]), len(条目),
           old["①语法集"]["保留词总数"], len(全表)))

    new["已知局限"].append(
        "新增的 取字符 / 切分段 返回内部静态缓冲（单槽，下次调用即被覆盖），"
        "与 读文件 / 连接 / 转文本 的堆分配返回值不同，不可对前者调用 释放文本；"
        "切分段 单段上限 16383 字节，超长段会被静默截断，超长文本建议先用 读文件行 或 切分段数 分段处理")

    new["来源"]["变更说明"] = new["来源"].get("变更说明", "") + (
        " ‖ ZHC-LANG-2.9：语言面计数零变更（纯关键字 44 / 保留词 77 / 内置 44 / 类型 11 / 错误码 39 均不变），"
        "内核行为修正两项——G1 解JSON 表形状双形态还原（列可为 {名,类型} 对象数组或列名文本数组，"
        "形态非法报 E405 并返回 空，不再静默降级成记录）、G2 释放文本 改为分配白名单（"
        "文本字面量与内部静态缓冲以外的未登记指针一律忽略，消除 0xC0000374 堆损坏）；"
        "契约相应补 造列 返回值三档、转JSON 释放归属、解JSON 双形态说明，并新增③错误结构.运行期失败语义_E401_E405")

    # ---- 2.9 新增：运行期失败语义（E401–E405 是警告、不中断程序，失败靠返回值哨兵表达）----
    new["③错误结构"]["运行期失败语义_E401_E405"] = {
        "口径": "E401–E405 一律由 zhc_rt_err 输出到 stderr，是警告，不中断程序；"
                "失败通过返回值哨兵表达，判定必须看返回值而不是只看 stderr",
        "不中断程序": True,
        "失败返回哨兵": {
            "长度": {"失败返回": "-1", "错误码": ["E401"]},
            "取元素": {"失败返回": "空", "错误码": ["E401", "E402"]},
            "置元素": {"失败返回": "0", "错误码": ["E401", "E402"]},
            "追加": {"失败返回": "-1", "错误码": ["E401", "E402", "E404"]},
            "造列": {"失败返回": "-1 / 0 / -2（依次对应 E401 / E403 / E404）",
                     "错误码": ["E401", "E403", "E404"]},
            "新建": {"失败返回": "空", "错误码": ["E401"]},
            "解JSON": {"失败返回": "空", "错误码": ["E405"]},
        },
        "落层": "ZHC-LANG-2.9",
    }

    # ---- 2.9：释放文本 改为分配白名单，误用不再触发堆损坏 ----
    for _i, _s in enumerate(new["已知局限"]):
        if "不可对前者调用 释放文本" in _s:
            new["已知局限"][_i] = _s.replace(
            "不可对前者调用 释放文本",
            "不可对前者调用 释放文本（2.9 起 释放文本 改为分配白名单，误用被忽略、"
            "不再触发 0xC0000374 堆损坏，但语义上仍属误用）")
            break

    # ---- 断言 A：白名单外零差异 ----
    白 = ["/契约名", "/契约版本", "/契约族版本", "/生成时刻",
          "/来源/变更说明", "/来源/字节", "/来源/行数", "/来源/SHA256",
          "/来源/zhc.py_sha256", "/来源/zhc.py_字节", "/来源/zhc.py_行数",
          "/①语法集/关键字总数", "/①语法集/保留词总数",
          "/①语法集/字段口径/唯一正解", "/①语法集/字段口径/保留词总数",
          "/①语法集/字段口径/别名/关键字总数", "/①语法集/字段口径/别名/关键字全表",
          "/②内置函数表/总数", "/②内置函数表/两表键一致"]
    白前缀 = ["/①语法集/关键字全表[%d]" % i for i in range(len(old["①语法集"]["关键字全表"]), len(全表))]
    白前缀 += ["/②内置函数表/条目/" + n for n in m.BUILTIN_DOC]
    白前缀 += ["/已知局限[%d]" % (len(old["已知局限"])), "/已知局限[11]"]
    白前缀 += ["/③错误结构/运行期失败语义_E401_E405"]

    a, b = 展平(old), 展平(new)
    差异 = []
    for k in set(a) | set(b):
        if k in 白 or any(k == p or k.startswith(p + "/") for p in 白前缀):
            continue
        if a.get(k, "<缺>") != b.get(k, "<缺>"):
            差异.append(k)
    if 差异:
        raise SystemExit("白名单外出现变更，拒绝产出：%s" % sorted(差异)[:10])

    io.open(NEW, "w", encoding="utf-8", newline="\n").write(
        json.dumps(new, ensure_ascii=False, indent=1))

    print("=" * 88)
    print("契约 1.8 -> 1.9 生成完成")
    print("白名单路径 %d 项 / 新增关键字 %d 项 / 新增内置条目 %d 项 / 新增已知局限 1 条"
          % (len(白), len(白前缀) - len(新增项), len(新增项)))
    print("白名单外差异：0")
    print("纯关键字 %d（未变） / 保留词 %d（%d -> %d） / 内置 %d（%d -> %d）"
          % (纯, len(全表), old["①语法集"]["保留词总数"], len(全表),
             len(条目), len(old["②内置函数表"]["条目"]), len(条目)))
    print("运行时 KEYWORDS %d，与全表差集 %d 个容器内置名（断言通过）"
          % (len(m.KEYWORDS), len(运行时差集)))
    print("产出：%s（%d 字节，SHA256 %s）" % (NEW, os.path.getsize(NEW), sha(NEW)))
    return 0


if __name__ == "__main__":
    sys.exit(main())