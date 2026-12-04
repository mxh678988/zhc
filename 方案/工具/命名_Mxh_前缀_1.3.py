# -*- coding: utf-8 -*-
"""
ZHC 命名规则实施工具 1.3 —— Mxh_ 前缀（K 核心算法引擎 / R 底层架构前置）
相对 1.2 的变更（补全局部名保护，建议用 1.3）：
    追加 local_scopes：凡「函数作用域内存在同名 Store（赋值/参数/嵌套 def）」的名字，
    在该作用域内一律不改名。修掉 1.2 仍存的最后一处越界——Compiler.cast 内
    局部变量 `_列 = _a.col`（本是个整数）会被连带改成 Mxh_K4_列 的语义污染。
相对 1.1 的变更（缺陷修复，1.2 起）：
    修「类内成员定义被误改名」：Lexer 类内 def _列(self,pos) 与模块级 def _列(line=0) 同名，
    1.1 只跳过 self._列 这类属性访问，却把类内方法定义一并改名，导致定义与引用不一致
    （AttributeError）。1.2 引入 skip_def：凡非模块级 def/class 的名字定义点一律不改，
    因此类内方法在定义与 self. 引用两侧都保持原名，成对一致。
相对 1.0 的变更：
    1) 新增 --mode sub|plain，默认 sub：Mxh_<子域>_<原名>，如 Mxh_K4_编译错误 / Mxh_R3_build
       plain 为 1.0 旧行为：Mxh_<原名>，如 Mxh_编译错误 / Mxh_build
    2) 子域归属直接取自 方案\\分层清单_K-R-G_1.0.json 的归类规则，避免两处真源漂移
    3) 输出增加子域列、按层/子域汇总、冲突与遮蔽分级
用法：
    python 方案\\工具\\命名_Mxh_前缀_1.3.py                       # dry-run 出映射表
    python 方案\\工具\\命名_Mxh_前缀_1.3.py --json --out <文件>     # 出映射 JSON
    python 方案\\工具\\命名_Mxh_前缀_1.3.py --src <副本.py> --apply --out <新副本.py>
规则（R1~R9）与例外（E1~E6）见 方案\\命名规则_Mxh_1.0.md
"""
import argparse, ast, io, json, os, sys, tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEF_SRC = os.path.join(ROOT, "zhc.py")
DEF_BASE = os.path.join(ROOT, "方案", "分层清单_K-R-G_1.0.json")
DEF_MAP = os.path.join(ROOT, "方案", "命名映射_Mxh_1.0.json")

# 模块级数据块的原名保留了 ZHC_ 前缀，按 R2 剥离规则去掉，避免 Mxh_ZHC_ 双前缀叠挂
STRIP_ZHC = ("ZHC_RUNTIME", "ZHC_WASM_SHIM")


def load_rules(base_path):
    """从分层清单读取 K/R 两层的 归类规则（names + prefix），保持单一真源"""
    d = json.load(open(base_path, encoding="utf-8"))
    rules = []
    for r in d.get("归类规则", []):
        if r.get("layer") not in ("K", "R"):
            continue
        short = r["sub"].split("-")[0]
        rules.append({"layer": r["layer"], "sub": r["sub"], "code": short,
                      "names": list(r.get("names", [])), "prefix": list(r.get("prefix", []))})
    return rules, d


def short_key(old):
    base = old.lstrip("_")
    for z in STRIP_ZHC:
        if base == z:
            return base[len("ZHC_"):]
    return base


def new_name(old, code, mode):
    if mode == "plain":
        return "Mxh_" + short_key(old)
    return "Mxh_%s_%s" % (code, short_key(old))


def collect_targets(src_text, rules):
    """按规则展开出 (旧名, layer, sub, code)；prefix 规则只认清单里已声明的单元，避免误伤

    同时给出 skip_def：非模块级 def/class 的名字定义点，这些位置上即使名字命中规则也禁止改名。
    历史缺陷（1.1）：Lexer 类内方法 def _列(self,pos) 被当成模块级同名函数一并改名，
    而引用处 self._列(...) 因前一记号是 '.' 被跳过，造成定义与引用不一致 → AttributeError。
    """
    tree = ast.parse(src_text)
    defined = set()
    top_nodes = set(id(n) for n in tree.body)
    skip_def = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and id(n) not in top_nodes:
            skip_def.add((n.lineno, n.col_offset))
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            try:
                tg = n.targets[0] if isinstance(n, ast.Assign) else n.target
                defined.add(ast.unparse(tg))
            except Exception:
                pass
    out = []
    for r in rules:
        for nm in r["names"]:
            out.append({"层": r["layer"], "子域": r["sub"], "码": r["code"],
                        "旧名": nm, "在源中定义": nm in defined})
        for px in r["prefix"]:
            for nm in sorted(defined):
                if nm.startswith(px):
                    out.append({"层": r["layer"], "子域": r["sub"], "码": r["code"],
                                "旧名": nm, "在源中定义": True, "由前缀规则": px})
    return out, defined, skip_def


def build_map(src_text, rules, mode):
    items, defined, skip_def = collect_targets(src_text, rules)
    seen, uniq = set(), []
    for it in items:
        if it["旧名"] in seen:
            continue
        seen.add(it["旧名"])
        it["新名"] = new_name(it["旧名"], it["码"], mode)
        it["冲突"] = (it["新名"] in defined) and it["新名"] != it["旧名"]
        uniq.append(it)
    return uniq, skip_def


def local_scopes(src_text):
    """[(起始行, 结束行, 该函数作用域内的局部名集合)]
    用途：保护「函数内与模块级符号同名的局部变量/参数/嵌套函数」，它们不属于 K/R 公共面，
    改名只会污染语义（如 Compiler.cast 内 `_列 = _a.col` 本是一个整数）。

    两条必须守住的边界：
    1) 只取本层名字：进入嵌套 def/class/lambda 时只记它的名字，不深入其 body，
       否则内层的局部名会被误算进外层作用域。
    2) 扣除 global / nonlocal 声明：被 global 声明的名字在该函数内仍是模块级变量
       （如 Lexer.__init__ 的 `global _定位锚, _语句锚`），必须照常改名，
       否则模块级已改名而函数内 global 语句与赋值仍用旧名 → NameError。
    """
    tree = ast.parse(src_text)
    out = []

    def own_nodes(fn):
        for a in ast.walk(fn.args):
            yield a
        stack = list(fn.body)
        while stack:
            n = stack.pop()
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield n                      # 名字本身是本层局部名，但不深入其 body
                stack.extend(n.decorator_list)
                continue
            if isinstance(n, ast.Lambda):
                yield n
                continue
            yield n
            stack.extend(ast.iter_child_nodes(n))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = set()
            declared = set()
            for sub in own_nodes(node):
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    names.add(sub.id)
                elif isinstance(sub, ast.arg):
                    names.add(sub.arg)
                elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(sub.name)
                elif isinstance(sub, ast.Global):
                    declared.update(sub.names)
                elif isinstance(sub, ast.Nonlocal):
                    declared.update(sub.names)
            out.append((node.lineno, node.end_lineno or node.lineno, names - declared))
    return out


def _in_local(lineno, name, scopes):
    for s, e, names in scopes:
        if s <= lineno <= e and name in names:
            return True
    return False


def _skipped(t, prev, skip_def):
    """定义点判定：prev 为 def/class 关键字且该 def/class 不是模块级 → 类内成员，禁止改名"""
    if prev is None:
        return False
    if prev.type == tokenize.NAME and prev.string in ("def", "class"):
        return tuple(prev.start) in skip_def
    return False


def scan_replacements(src_text, mapping, skip_def=frozenset(), scopes=()):
    old2new = {x["旧名"]: x["新名"] for x in mapping}
    toks = list(tokenize.generate_tokens(io.StringIO(src_text).readline))
    hits = []
    for i, t in enumerate(toks):
        if t.type != tokenize.NAME or t.string not in old2new:
            continue
        prev = toks[i - 1] if i > 0 else None
        attr = prev is not None and prev.type == tokenize.OP and prev.string == "."
        skipwhy = ""
        if attr:
            skipwhy = "属性访问(.name)"
        elif _skipped(t, prev, skip_def):
            skipwhy = "类内成员定义(非模块级)"
        elif _in_local(t.start[0], t.string, scopes):
            skipwhy = "函数内同名局部/参数/嵌套函数"
        hits.append({"行": t.start[0], "列": t.start[1], "旧": t.string, "新": old2new[t.string],
                     "跳过": skipwhy})
    return hits


def detect_shadow(src_text, mapping):
    """同名被用作局部变量/形参/global 写入 → 需人工知情（不阻断替换）"""
    tree = ast.parse(src_text)
    names = set(x["旧名"] for x in mapping)
    risky = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = getattr(node, "args", None)
            if args:
                for a in list(args.args) + list(args.kwonlyargs) + getattr(args, "posonlyargs", []):
                    if a.arg in names:
                        risky.append({"级别": "高", "类型": "形参", "名": a.arg, "行": a.lineno,
                                      "函数": getattr(node, "name", "<lambda>")})
            for sub in ast.walk(node):
                if isinstance(sub, ast.Global) and any(g in names for g in sub.names):
                    risky.append({"级别": "低", "类型": "global声明(即模块级同名全局)",
                                  "名": ",".join([g for g in sub.names if g in names]), "行": sub.lineno,
                                  "函数": getattr(node, "name", "?")})
                if isinstance(sub, ast.Assign):
                    for tg in sub.targets:
                        if isinstance(tg, ast.Name) and tg.id in names and tg.lineno != node.lineno:
                            risky.append({"级别": "中", "类型": "函数内赋值同名(疑似局部变量)",
                                          "名": tg.id, "行": tg.lineno,
                                          "函数": getattr(node, "name", "?")})
    return risky


def apply_replace(src_text, mapping, skip_def=frozenset(), scopes=()):
    old2new = {x["旧名"]: x["新名"] for x in mapping}
    toks = list(tokenize.generate_tokens(io.StringIO(src_text).readline))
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
        if _skipped(t, prev, skip_def):
            continue
        if _in_local(t.start[0], t.string, scopes):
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
    ap.add_argument("--base", default=DEF_BASE, help="分层清单 JSON（子域归属真源）")
    ap.add_argument("--mode", default="sub", choices=["sub", "plain"])
    ap.add_argument("--map", default=DEF_MAP)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    src_text = open(a.src, encoding="utf-8").read()
    rules, base = load_rules(a.base)
    mapping, skip_def = build_map(src_text, rules, a.mode)
    scopes = local_scopes(src_text)
    hits = scan_replacements(src_text, mapping, skip_def, scopes)
    risky = detect_shadow(src_text, mapping)
    real = [h for h in hits if not h["跳过"]]

    per = {}
    for h in real:
        per[h["旧"]] = per.get(h["旧"], 0) + 1
    by_sub = {}
    for x in mapping:
        d = by_sub.setdefault(x["码"], {"层": x["层"], "子域": x["子域"], "符号": 0, "替换点": 0})
        d["符号"] += 1
        d["替换点"] += per.get(x["旧名"], 0)

    if a.json:
        print(json.dumps({"规则": "Mxh_ 1.0", "模式": a.mode, "源": a.src,
                          "源指纹SHA256": base.get("源指纹SHA256"),
                          "映射": mapping, "替换点数": len(real),
                          "跳过属性访问": len(hits) - len(real),
                          "逐符号": per, "按子域": by_sub, "遮蔽风险": risky},
                         ensure_ascii=False, indent=2))
    else:
        print("=" * 96)
        print("ZHC 命名规则 Mxh_ 1.0（模式 %s）—— 映射表：仅 K 核心算法引擎 / R 底层架构前置" % a.mode)
        print("=" * 96)
        print("%-4s %-4s %-20s %-22s %-24s %-6s %s" % ("层", "码", "子域", "旧名", "新名", "定义", "替换点"))
        for x in mapping:
            print("%-4s %-4s %-20s %-22s %-24s %-6s %s%s" % (
                x["层"], x["码"], x["子域"], x["旧名"], x["新名"],
                "是" if x["在源中定义"] else "否", per.get(x["旧名"], 0),
                "  [冲突]" if x["冲突"] else ""))
        print("-" * 96)
        print("合计：符号 %d 个，替换点 %d 处，跳过(属性访问) %d 处"
              % (len(mapping), len(real), len(hits) - len(real)))
        print()
        print("按子域：")
        for k in sorted(by_sub):
            d = by_sub[k]
            print("  %-4s %-20s 符号 %2d  替换点 %3d" % (d["层"], d["子域"], d["符号"], d["替换点"]))
        print()
        if risky:
            print("需人工知情的同名场合 %d 处：" % len(risky))
            for r in risky[:40]:
                print("  [%s] 行%-6d %-22s %-12s %s"
                      % (r["级别"], r["行"], r["类型"], r["名"], r.get("函数", "")))
        else:
            print("需人工知情的同名场合：无")
        lack = [x["旧名"] for x in mapping if not x["在源中定义"]]
        if lack:
            print("映射表内但在源中未找到的定义: %s" % lack)

    if a.apply:
        out = a.out or (os.path.splitext(a.src)[0] + "_Mxh.py")
        new_text = apply_replace(src_text, mapping, skip_def, scopes)
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write(new_text)
        os.makedirs(os.path.dirname(a.map), exist_ok=True)
        with open(a.map, "w", encoding="utf-8") as f:
            json.dump({"规则": "Mxh_ 1.0", "模式": a.mode, "源": a.src,
                       "源指纹SHA256": base.get("源指纹SHA256"),
                       "映射": mapping, "替换点数": len(real), "逐符号": per,
                       "按子域": by_sub}, f, ensure_ascii=False, indent=2)
        print()
        print("[已写出] %s（%d 字节）" % (out, len(new_text.encode("utf-8"))))
        print("[已写出] %s" % a.map)


if __name__ == "__main__":
    sys.exit(main())
