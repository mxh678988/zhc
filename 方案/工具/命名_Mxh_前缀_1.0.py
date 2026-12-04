# -*- coding: utf-8 -*-
"""
ZHC 命名规则实施工具 1.0 —— Mxh_ 前缀（仅 K 核心算法层 / R 底层架构层）
用法：
    python 方案\工具\命名_Mxh_前缀_1.0.py                    # dry-run，只出映射表与替换点报告
    python 方案\工具\命名_Mxh_前缀_1.0.py --src <副本.py> --apply --out <副本_new.py>   # 在副本上实做
规则：
    R1 前缀统一 Mxh_，单层不叠（不写 Mxh_ZHC_）
    R2 前导下划线剥离后再加前缀：_c_str -> Mxh_c_str
    R3 中文标识符同样加前缀：编译错误 -> Mxh_编译错误
    R4 类内方法 / 局部变量 / self 属性不加前缀
    R5 只改 Python 标识符，不改注释、字符串常量、契约与文档展示名
    R6 替换以 tokenize 为准：NAME 记号 + 前一记号非 '.'；字符串/注释天然不参与
"""
import argparse, ast, io, json, os, sys, tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEF_SRC = os.path.join(ROOT, "zhc.py")
DEF_MAP = os.path.join(ROOT, "方案", "命名映射_Mxh_1.0.json")

# K 层：核心算法引擎
K_SYMBOLS = ["Token", "Lexer", "编译错误", "FuncSig", "Compiler", "is_word_char",
             "_锚", "_定位", "_列", "_码模式", "_行模式", "_定位锚", "_语句锚"]
# R 层：底层架构
R_SYMBOLS = ["ZHC_RUNTIME", "ZHC_WASM_SHIM", "_c_str", "c_string", "find_vcvars",
             "build", "find_wasi_sdk", "find_wasmtime", "build_wasm", "_杀进程树", "_限时运行"]
# 特殊映射（不按通式）
OVERRIDE = {"ZHC_RUNTIME": "Mxh_RUNTIME", "ZHC_WASM_SHIM": "Mxh_WASM_SHIM"}


def new_name(old):
    if old in OVERRIDE:
        return OVERRIDE[old]
    base = old.lstrip("_")
    return "Mxh_" + base


def build_map(src_text):
    tree = ast.parse(src_text)
    top = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            try:
                tgt = ast.unparse(n.targets[0]) if isinstance(n, ast.Assign) else ast.unparse(n.target)
                top.add(tgt)
            except Exception:
                pass
    m = []
    for layer, syms in (("K", K_SYMBOLS), ("R", R_SYMBOLS)):
        for s in syms:
            m.append({"层": layer, "旧名": s, "新名": new_name(s), "在源中定义": s in top})
    # 冲突检测
    allnames = top | set(x["新名"] for x in m)
    for x in m:
        x["冲突"] = (x["新名"] in top) and (x["新名"] != x["旧名"])
    return m


def scan_replacements(src_text, mapping):
    """tokenize 扫描所有需替换的 NAME 记号位置"""
    old2new = {x["旧名"]: x["新名"] for x in mapping}
    toks = list(tokenize.generate_tokens(io.StringIO(src_text).readline))
    hits = []
    for i, t in enumerate(toks):
        if t.type != tokenize.NAME:
            continue
        if t.string not in old2new:
            continue
        prev = toks[i - 1] if i > 0 else None
        if prev is not None and prev.type == tokenize.OP and prev.string == ".":
            hits.append({"行": t.start[0], "列": t.start[1], "旧": t.string,
                         "新": old2new[t.string], "跳过": "属性访问(.name)"})
            continue
        hits.append({"行": t.start[0], "列": t.start[1], "旧": t.string,
                     "新": old2new[t.string], "跳过": ""})
    return hits


def detect_shadow(src_text, mapping):
    """检测是否有人把这批名字用作局部变量/形参（遮蔽风险）"""
    tree = ast.parse(src_text)
    names = set(x["旧名"] for x in mapping)
    risky = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = getattr(node, "args", None)
            if args:
                for a in list(args.args) + list(args.kwonlyargs) + list(args.posonlyargs):
                    if a.arg in names:
                        risky.append({"类型": "形参", "函数": getattr(node, "name", "<lambda>"), "名": a.arg, "行": a.lineno})
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id in names:
                    # 模块级赋值就是定义本身，跳过顶层
                    risky.append({"类型": "赋值目标", "名": tgt.id, "行": tgt.lineno})
    return risky


def apply_replace(src_text, hits, mapping):
    old2new = {x["旧名"]: x["新名"] for x in mapping}
    toks = list(tokenize.generate_tokens(io.StringIO(src_text).readline))
    out = []
    line_starts = [0]
    for ln in src_text.splitlines(keepends=True):
        line_starts.append(line_starts[-1] + len(ln))

    def off(pos):
        return line_starts[pos[0] - 1] + pos[1]

    edits = []
    for i, t in enumerate(toks):
        if t.type != tokenize.NAME or t.string not in old2new:
            continue
        prev = toks[i - 1] if i > 0 else None
        if prev is not None and prev.type == tokenize.OP and prev.string == ".":
            continue
        edits.append((off(t.start), off(t.end), old2new[t.string]))
    edits.sort()
    buf, last = [], 0
    for a, b, new in edits:
        buf.append(src_text[last:a])
        buf.append(new)
        last = b
    buf.append(src_text[last:])
    return "".join(buf)


def main():
    ap = argparse.ArgumentParser(description="ZHC 命名规则实施工具（Mxh_ 前缀，K/R 两层）")
    ap.add_argument("--src", default=DEF_SRC)
    ap.add_argument("--map", default=DEF_MAP)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    src_text = open(a.src, encoding="utf-8").read()
    mapping = build_map(src_text)
    hits = scan_replacements(src_text, mapping)
    risky = detect_shadow(src_text, mapping)
    real = [h for h in hits if not h["跳过"]]

    per = {}
    for h in real:
        per.setdefault(h["旧"], 0)
        per[h["旧"]] += 1

    if a.json:
        print(json.dumps({"映射": mapping, "替换点数": len(real), "逐符号": per,
                          "遮蔽风险": risky}, ensure_ascii=False, indent=2))
    else:
        print("=" * 74)
        print("ZHC 命名规则 Mxh_ 1.0 —— 映射表（仅 K 核心算法 / R 底层架构）")
        print("=" * 74)
        print("%-3s %-16s %-20s %-8s %s" % ("层", "旧名", "新名", "定义", "替换点数"))
        for x in mapping:
            print("%-3s %-16s %-20s %-8s %s%s" % (
                x["层"], x["旧名"], x["新名"],
                "是" if x["在源中定义"] else "否",
                per.get(x["旧名"], 0),
                "  [冲突]" if x["冲突"] else ""))
        print()
        print("合计：符号 %d 个，替换点 %d 处，跳过(属性访问) %d 处"
              % (len(mapping), len(real), len(hits) - len(real)))
        print()
        if risky:
            print("遮蔽风险（同名被用作局部变量/形参）:")
            for r in risky[:30]:
                print("  行%-6d %-10s %s" % (r["行"], r["类型"], r["名"]))
        else:
            print("遮蔽风险：无")
        defined_lack = [x["旧名"] for x in mapping if not x["在源中定义"]]
        if defined_lack:
            print("映射表内但在源中未找到的定义: %s" % defined_lack)

    if a.apply:
        out = a.out or (os.path.splitext(a.src)[0] + "_Mxh.py")
        new_text = apply_replace(src_text, hits, mapping)
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write(new_text)
        os.makedirs(os.path.dirname(a.map), exist_ok=True)
        with open(a.map, "w", encoding="utf-8") as f:
            json.dump({"规则": "Mxh_ 1.0", "源": a.src, "映射": mapping,
                       "替换点数": len(real), "逐符号": per}, f, ensure_ascii=False, indent=2)
        print()
        print("[已写出] %s（%d 字节）" % (out, len(new_text.encode("utf-8"))))
        print("[已写出] %s" % a.map)


if __name__ == "__main__":
    sys.exit(main())
