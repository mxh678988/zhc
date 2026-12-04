# -*- coding: utf-8 -*-
"""生成 契约_1.8.json —— 在 1.7 之上只加「第4级门禁_4.5」核对条目与一条已知局限澄清。

本版语言能力零变更（语法/内置函数/错误码/CLI 参数全等），属门禁体系扩展版。
自带断言：
  · 除白名单路径外，1.7 与 1.8 逐键逐值相等（违反即不产出文件）
  · 内核与冻结基线 2.2 同源（SHA256 比对）
  · 门禁 4.5 报告必须全绿（EXIT=0 且 FAIL=0）
"""
import hashlib
import io
import json
import os
import sys
import time

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OLD = os.path.join(ROOT, "方案", "契约_1.7.json")
NEW = os.path.join(ROOT, "方案", "契约_1.8.json")
GATE_45 = os.path.join(ROOT, "方案", "门禁数据", "门禁_4.5_文件IO.json")
ZHC = os.path.join(ROOT, "zhc.py")
BASE = os.path.join(ROOT, "推理", "冻结", "ZHC-LANG-1.8", "zhc_基线_2.2.py")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 展平(o, 前=""):
    """把 dict/list 展平成 {路径: 值}，用于逐键比对。"""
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
    for p in (OLD, GATE_45, ZHC, BASE):
        if not os.path.isfile(p):
            raise SystemExit("缺件：%s" % p)

    gate = json.load(io.open(GATE_45, encoding="utf-8"))
    if gate.get("EXIT") != 0 or gate.get("合计", {}).get("FAIL", 1) != 0:
        raise SystemExit("门禁 4.5 未全绿（EXIT=%s FAIL=%s），拒绝生成契约 1.8"
                         % (gate.get("EXIT"), gate.get("合计", {}).get("FAIL")))
    合 = gate["合计"]

    if sha(ZHC) != sha(BASE):
        raise SystemExit("内核与冻结基线 2.2 非同源，拒绝生成契约")

    old = json.load(io.open(OLD, encoding="utf-8"))
    new = json.loads(json.dumps(old))

    new["契约名"] = "ZHC-LANG-1.8 · 编译器契约"
    new["契约版本"] = "2.6"   # 与盘上件对齐；1.8 族内部修订线（2.5→2.6 由 刷新契约错误结构行号_1.0.py 推进）
    new["契约族版本"] = "1.8"
    new["生成时刻"] = time.strftime("%Y-%m-%d %H:%M:%S")

    new["门禁核对"]["第4级门禁_4.5"] = {
        "口径": "验证/第4级/门禁_4.5.py（A 落盘副作用 + B 输出一致 + C WASI 预开放口径 + D 已知差异 + E 回归）",
        "结果": "PASS %d / FAIL %d / SKIP %d，EXIT=%d，耗时 %.1f 秒；--跳过回归 为 %d 项、约 80 秒"
                % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"], gate.get("耗时秒", 0), 合["PASS"] - 5),
        "判定": "达标",
        "判据": "同一 .zc 源码在 x86-64 与 wasm32-wasip1 下，落盘文件集合 / 逐件字节数 / 逐件 SHA256 / CRLF 与 LF 计数全部相同，"
                "且 stdout（归一后）/ 退出码 / stderr 相同；wasm 侧一律以 wasmtime --dir=. 预开放工作目录执行，裸跑必须失败",
        "核心读数": "写行产物落盘为单字节 0A、CRLF 计数 0，证明内核全程二进制模式打开；"
                    "4.3 登记的『x86 文本模式落 CR LF』在现内核下不成立",
        "工具链": "wasi-sdk 34（clang 23.1.0-rc3）+ wasmtime 50.0.1",
    }

    new["已知局限"].append(
        "第 9 条（文件 I/O 行尾差异）已由门禁 4.5 覆盖：现内核文件 I/O 全程二进制模式打开（wb/ab/rb），"
        "8 例落盘 SHA256 与 CRLF/LF 计数在两目标上完全一致，原条目保留作沿革；"
        "盘符绝对路径在 wasm 侧不可用（WASI 无卷语义），属目标能力差异、非语言缺陷，门禁 4.5 D2 已固定登记方向"
    )

    # ---- 白名单比对 ----
    白 = ["/契约名", "/契约版本", "/契约族版本", "/生成时刻"]
    白前缀 = ["/门禁核对/第4级门禁_4.5", "/已知局限[%d]" % (len(old["已知局限"]))]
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
    print("契约 1.7 → 1.8 生成完成")
    print("白名单变更 %d 项路径 / 新增已知局限 1 条 / 门禁核对新增 1 键" % len(白))
    print("白名单外差异：0")
    print("关键字总数：%s（未变）" % new["①语法集"].get("关键字总数"))
    print("内置函数数：%s（未变）" % len(new["②内置函数表"]) if isinstance(new.get("②内置函数表"), list) else "")
    print("产出：%s（%d 字节，SHA256 %s）" % (NEW, os.path.getsize(NEW), sha(NEW)))
    print("门禁 4.5 读数：PASS %d / FAIL %d / SKIP %d / EXIT=%d / %.1fs"
          % (合["PASS"], 合["FAIL"], 合["SKIP"], gate["EXIT"], gate.get("耗时秒", 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
