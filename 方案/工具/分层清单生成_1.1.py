# -*- coding: utf-8 -*-
"""
ZHC 代码分层清单生成器 1.1
输入: zhc.py
输出: 方案\分层清单_K-R-G_1.0.json（含归类规则单一真源，供 分层校验 复用）
分层口径: K=核心算法 / R=底层架构 / G=边缘代码
行数口径: eff = 有效代码行（非空、非整行注释）
"""
import ast, json, os, hashlib

# 工程根由本文件位置反推（方案/工具/本文件 → 上溯三级），不写死盘符与工作区路径，
# 以免工程搬家后整个脚本失效。
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "zhc.py")
OUT_JSON = os.path.join(ROOT, "方案", "分层清单_K-R-G_1.0.json")

# ---- 归类规则（单一真源，按序匹配，先中先得；未被任何规则命中的单元视为「未归档」必须人工归层）----
RULES = [
    {"layer": "K", "sub": "K1-词法与字符集",     "names": ["Token", "Lexer", "is_word_char"]},
    {"layer": "K", "sub": "K4-编译诊断与定位",   "names": ["编译错误", "_锚", "_定位", "_列", "_码模式", "_行模式", "_定位锚", "_语句锚"]},
    {"layer": "K", "sub": "K2-语法解析与符号",   "names": ["FuncSig"]},
    {"layer": "K", "sub": "K0-编译器类(整类)",   "names": ["Compiler"]},
    {"layer": "R", "sub": "R1-C运行时文本",      "names": ["ZHC_RUNTIME"]},
    {"layer": "R", "sub": "R2-wasm目标垫片",     "names": ["ZHC_WASM_SHIM"]},
    {"layer": "R", "sub": "R3-工具链驱动",       "names": ["_c_str", "c_string", "find_vcvars", "build", "find_wasi_sdk", "find_wasmtime", "build_wasm"]},
    {"layer": "R", "sub": "R4-进程治理",         "names": ["_杀进程树", "_限时运行"]},
    {"layer": "G", "sub": "G3-文档与手册",       "names": ["api_manual", "_pad"]},
    {"layer": "G", "sub": "G2-注册表与元数据",   "names": ["BUILTINS", "BUILTIN_DOC"]},
    {"layer": "G", "sub": "G4-入口与语言数据表", "names": ["main", "_桥目录", "FULL2HALF", "KEYWORDS", "KEYWORDS_SORTED", "KW_SET",
                                                            "P4_NEW_WORDS", "TYPE_KW", "C_TYPE", "TYPE_CN", "TYPE_CN2",
                                                            "CONTAINER_TYPES", "OPERATORS", "_TYPEWORD_ARG"]},
    {"layer": "G", "sub": "G1-内置函数胶水",     "prefix": ["_bi_"], "names": ["_as_ptr", "_as_i64", "_wrap", "_need_container", "_text_arg"]},
]

def classify(nm):
    for r in RULES:
        if nm in r.get("names", []):
            return r["layer"], r["sub"]
        for p in r.get("prefix", []):
            if nm.startswith(p):
                return r["layer"], r["sub"]
    return "?", "未归档"

def compiler_sub(name):
    if name.startswith(("emit", "new_label", "assemble", "cast")):
        return "K3-代码生成与类型转换"
    return "K2-语法解析与符号"

raw = open(SRC, "rb").read()
sha = hashlib.sha256(raw).hexdigest().upper()
lines = raw.decode("utf-8").splitlines()
tree = ast.parse(raw.decode("utf-8"))

def eff(a, b):
    return sum(1 for i in range(a, b + 1) if lines[i - 1].strip() and not lines[i - 1].strip().startswith("#"))

code_lines = sum(1 for l in lines if l.strip() and not l.strip().startswith("#"))

units = []
for n in tree.body:
    if isinstance(n, ast.ClassDef):
        kind = "class"
    elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        kind = "func"
    else:
        continue
    methods = []
    if kind == "class":
        for m in n.body:
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.append({"name": m.name, "start": m.lineno, "end": m.end_lineno,
                                "eff": eff(m.lineno, m.end_lineno),
                                "sub": compiler_sub(m.name) if n.name == "Compiler" else None})
    lay, sub = classify(n.name)
    units.append({"kind": kind, "name": n.name, "start": n.lineno, "end": n.end_lineno,
                  "eff": eff(n.lineno, n.end_lineno), "layer": lay, "sub": sub, "methods": methods})

data_blocks = []
for n in tree.body:
    if isinstance(n, (ast.Assign, ast.AnnAssign)):
        tgt = ast.unparse(n.targets[0]) if isinstance(n, ast.Assign) else ast.unparse(n.target)
        end = getattr(n, "end_lineno", n.lineno)
        lay, sub = classify(tgt)
        data_blocks.append({"name": tgt, "start": n.lineno, "end": end,
                            "eff": eff(n.lineno, end), "layer": lay, "sub": sub})

sum_layer, sum_sub = {}, {}

for u in units:
    s = sum_layer.setdefault(u["layer"], {"units": 0, "eff": 0, "names": []})
    s["units"] += 1; s["eff"] += u["eff"]; s["names"].append(u["name"])
    t = sum_sub.setdefault(u["sub"], {"units": 0, "eff": 0, "names": []})
    t["units"] += 1; t["eff"] += u["eff"]; t["names"].append(u["name"])
    if u["name"] == "Compiler":
        for m in u["methods"]:
            t2 = sum_sub.setdefault(m["sub"], {"units": 0, "eff": 0, "names": []})
            t2["units"] += 1; t2["eff"] += m["eff"]; t2["names"].append("Compiler." + m["name"])
for d in data_blocks:
    s = sum_layer.setdefault(d["layer"], {"units": 0, "eff": 0, "names": []})
    s["units"] += 1; s["eff"] += d["eff"]; s["names"].append(d["name"])
    t = sum_sub.setdefault(d["sub"], {"units": 0, "eff": 0, "names": []})
    t["units"] += 1; t["eff"] += d["eff"]; t["names"].append(d["name"])

manifest = {
    "口径": "K-R-G 1.0（K=核心算法层 / R=底层架构层 / G=边缘代码层）",
    "口径说明": "行数均为有效代码行(eff)：非空且非整行注释；与源文件代码行数同口径。"
                "Compiler 整类计入 K2，其方法另按 K2/K3 明细计入子域，故子域合计略大于层合计。"
                "本口径与既有「门禁第 N 级」「消融 L0~L4」命名空间无关，不得混用。",
    "归类规则": RULES,
    "源文件": SRC,
    "源指纹SHA256": sha,
    "源字节数": len(raw),
    "物理行数": len(lines),
    "代码行数": code_lines,
    "顶层单元数": len(units),
    "分层汇总": sum_layer,
    "子域汇总": sum_sub,
    "单元清单": units,
    "模块级数据块": data_blocks,
}
os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)

print("SHA256: %s  字节: %d  物理行: %d  代码行: %d" % (sha, len(raw), len(lines), code_lines))
print("顶层单元: %d  模块级数据块: %d" % (len(units), len(data_blocks)))
print("%-4s %-8s %-8s %s" % ("层", "单元数", "有效行", "占代码行比"))
for L in ("K", "R", "G", "?"):
    if L in sum_layer:
        s = sum_layer[L]
        print("%-4s %-8d %-8d %.1f%%" % (L, s["units"], s["eff"], 100.0 * s["eff"] / code_lines))
print("子域:")
for sub in sorted(sum_sub, key=lambda x: -sum_sub[x]["eff"]):
    s = sum_sub[sub]
    print("  %-24s 单元 %-4d 有效行 %-6d %.1f%%" % (sub, s["units"], s["eff"], 100.0 * s["eff"] / code_lines))
bad = [u["name"] for u in units if u["layer"] == "?"] + [d["name"] for d in data_blocks if d["layer"] == "?"]
print("未归档: %s" % (bad if bad else "无"))
print("已写入: %s" % OUT_JSON)
