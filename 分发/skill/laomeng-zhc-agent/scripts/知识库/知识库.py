# -*- coding: utf-8 -*-
"""ZHC 工程知识库：只读扫描工程内文档，生成可检索索引。

用法（在工程根目录 D:\\DevEnv\\zhc 下）：
    python -X utf8 知识库\\知识库.py 重建          # 全量扫描并重建索引
    python -X utf8 知识库\\知识库.py 查 错误码      # 按关键词检索
    python -X utf8 知识库\\知识库.py 域 契约        # 列出某个域的全部文档
    python -X utf8 知识库\\知识库.py 统计           # 域分布与总量
    python -X utf8 知识库\\知识库.py 校验           # 索引与磁盘一致性自检

设计原则：
1) 只读：不改动任何被索引文档，不参与构建，不影响开发进度；
2) 幂等：重复「重建」结果一致，索引随磁盘变化自动增删；
3) 轻量：纯标准库，秒级完成，索引为单文件 JSON。
"""

import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB_DIR = os.path.join(ROOT, "知识库")
INDEX_JSON = os.path.join(KB_DIR, "知识库索引.json")
INDEX_MD = os.path.join(KB_DIR, "知识库.md")
KB_VERSION = "1.0"

# 扫描范围：相对工程根的根目录（递归）
SCAN_ROOTS = ["方案", "教程", "分发", "推理", "品牌"]
# 额外单文件（冻结清单是台账入口，冻结快照本身属版本档案不入索引）
SCAN_FILES = ["推理\\冻结\\清单.json"]
# 跳过目录：一次性证据、快照副本、构建中间物不属知识文档
SKIP_DIRS = {"__pycache__", ".git", "temp", "历史产物", ".zhc_tmp_superseded", "build",
             "门禁证据", "门禁数据", "基线数据", "冻结", "验证", "示例"}
# 构建/自检产生的运行日志不入索引
SKIP_NAMES = {"自检_out.txt", "自检_err.txt"}
EXTS = {".md", ".json", ".txt", ".log", ".patch"}

# 域判定：(域名, 匹配函数)。按顺序命中即停。
DOMAINS = [
    ("错误码", lambda rel, name: name.startswith("错误码") or rel.replace("\\", "/").startswith("方案/错误码库/")),
    ("契约", lambda rel, name: name.startswith("契约_") or "契约草案" in name or "协议面" in name),
    ("门禁", lambda rel, name: "门禁" in name),
    ("治理", lambda rel, name: any(k in name for k in ("架构宪章", "冻结", "台账", "命名映射", "分层清单", "命名_"))),
    ("评测基线", lambda rel, name: any(k in name for k in ("评测集", "基线", "实测报告", "验证证据"))),
    ("路线选型", lambda rel, name: any(k in name for k in ("可行性", "技术选型", "立项书", "路线图"))),
    ("壳与工具链", lambda rel, name: name.startswith("Tauri2_") or "工具链" in name),
    ("分发技能", lambda rel, name: rel.replace("\\", "/").startswith("分发/")),
    ("教程", lambda rel, name: rel.replace("\\", "/").startswith("教程/")),
    ("推理台账", lambda rel, name: rel.replace("\\", "/").startswith("推理/")),
]

VER_RE = re.compile(r"(ZHC-[A-Z]+-\d+\.\d+)|(\d+\.\d+\.\d+)|(\d+\.\d+)")
CODE_RE = re.compile(r"E\d{3}")
HEAD_RE = re.compile(r"^#\s+(.+)$", re.M)


def domain_of(rel, name):
    for d, f in DOMAINS:
        try:
            if f(rel, name):
                return d
        except Exception:
            pass
    return "其他"


def version_of(name, text):
    for m in VER_RE.finditer(name):
        return m.group(0)
    for m in VER_RE.finditer(text[:2000]):
        return m.group(0)
    return ""


def summary_of(path, text):
    """取首个非标题、非空行段落，压到 120 字内。"""
    if path.lower().endswith(".json"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                keys = list(obj.keys())[:8]
                return "JSON 顶层键：" + "、".join(map(str, keys))
        except Exception:
            return "JSON（解析失败或非对象，共 %d 字节）" % len(text.encode("utf-8"))
    buf = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("```") or s.startswith("|"):
            continue
        buf.append(s)
        if sum(len(x) for x in buf) > 120:
            break
    s = " ".join(buf).replace("**", "").replace("`", "")
    return (s[:118] + "…") if len(s) > 120 else s


def title_of(path, text):
    m = HEAD_RE.search(text[:4000])
    if m:
        return m.group(1).strip()
    return os.path.splitext(os.path.basename(path))[0]


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def iter_files():
    seen = set()
    for r in SCAN_ROOTS:
        base = os.path.join(ROOT, r)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                if os.path.splitext(fn)[1].lower() not in EXTS or fn in SKIP_NAMES:
                    continue
                full = os.path.join(dirpath, fn)
                if full in seen:
                    continue
                seen.add(full)
                yield full
    for fn in SCAN_FILES:
        full = os.path.join(ROOT, fn)
        if os.path.isfile(full) and full not in seen:
            seen.add(full)
            yield full


def build():
    items = []
    for full in iter_files():
        rel = os.path.relpath(full, ROOT)
        try:
            text = io.open(full, "r", encoding="utf-8", errors="replace").read()
        except Exception as e:
            text = ""
        name = os.path.basename(full)
        items.append({
            "路径": rel,
            "标题": title_of(full, text),
            "域": domain_of(rel, name),
            "版本": version_of(name, text),
            "摘要": summary_of(full, text),
            "码位": sorted(set(CODE_RE.findall(text)))[:20],
            "字节": os.path.getsize(full),
            "修改时间": __import__("datetime").datetime.fromtimestamp(os.path.getmtime(full)).strftime("%Y-%m-%d %H:%M"),
            "指纹": sha16(full),
        })
    items.sort(key=lambda x: (x["域"], x["路径"]))
    idx = {"库版本": KB_VERSION, "工程根": ROOT, "条目数": len(items), "条目": items}
    io.open(INDEX_JSON, "w", encoding="utf-8").write(json.dumps(idx, ensure_ascii=False, indent=1))
    render_md(idx)
    return idx


def render_md(idx):
    by = {}
    for it in idx["条目"]:
        by.setdefault(it["域"], []).append(it)
    lines = ["# ZHC 工程知识库", "",
             "> 自动生成，请勿手改。重建：`python -X utf8 知识库\\知识库.py 重建`", "",
             "| 项 | 值 |", "|---|---|",
             "| 库版本 | %s |" % idx["库版本"],
             "| 条目数 | %d |" % idx["条目数"],
             "| 生成来源 | `%s` |" % idx["工程根"], "",
             "## 检索方式", "",
             "```powershell",
             "cd D:\\DevEnv\\zhc",
             "$env:PYTHONIOENCODING='utf-8'",
             "python -X utf8 知识库\\知识库.py 查 门禁        # 关键词检索",
             "python -X utf8 知识库\\知识库.py 域 契约        # 按域浏览",
             "python -X utf8 知识库\\知识库.py 统计           # 域分布",
             "python -X utf8 知识库\\知识库.py 校验           # 索引与磁盘一致性",
             "```", "",
             "查错误码用另一套工具：`python -X utf8 方案\\错误码库\\错误码库.py 查 E303`", ""]
    for dom in sorted(by, key=lambda d: (-len(by[d]), d)):
        lines.append("## %s（%d）" % (dom, len(by[dom])))
        lines.append("")
        lines.append("| 文档 | 版本 | 大小 | 摘要 |")
        lines.append("|---|---|---|---|")
        for it in by[dom]:
            lines.append("| `%s` | %s | %d B | %s |" % (
                it["路径"].replace("\\", "/"), it["版本"] or "-", it["字节"],
                (it["摘要"] or "-").replace("|", "/")))
        lines.append("")
    io.open(INDEX_MD, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def load():
    if not os.path.isfile(INDEX_JSON):
        return None
    return json.loads(io.open(INDEX_JSON, encoding="utf-8").read())


def cmd_find(kw):
    idx = load() or build()
    kws = [k.lower() for k in kw.split()]
    hits = []
    for it in idx["条目"]:
        blob = (it["路径"] + " " + it["标题"] + " " + it["摘要"] + " " + " ".join(it["码位"])).lower()
        if all(k in blob for k in kws):
            hits.append(it)
    hits.sort(key=lambda x: (x["域"], x["路径"]))
    print("命中 %d 条（库内共 %d 条）" % (len(hits), idx["条目数"]))
    for it in hits[:30]:
        print("- [%s] %s（%s）%d B" % (it["域"], it["路径"], it["版本"] or "-", it["字节"]))
        if it["摘要"]:
            print("    %s" % it["摘要"][:110])
    if CODE_RE.search(kw):
        print("\n提示：查错误码成因与修法用 `python -X utf8 方案\\错误码库\\错误码库.py 查 %s`" % CODE_RE.search(kw).group(0))
    return 0 if hits else 1


def cmd_domain(d):
    idx = load() or build()
    items = [it for it in idx["条目"] if it["域"] == d]
    if not items:
        print("域「%s」不存在。现有域：" % d)
        print("  " + "、".join(sorted({it["域"] for it in idx["条目"]})))
        return 2
    print("域「%s」共 %d 条：" % (d, len(items)))
    for it in items:
        print("- %s（%s）%d B  %s" % (it["路径"], it["版本"] or "-", it["字节"], it["摘要"][:80]))
    return 0


def cmd_stat():
    idx = load() or build()
    by = {}
    for it in idx["条目"]:
        by.setdefault(it["域"], []).append(it)
    print("知识库 v%s｜条目 %d｜工程根 %s" % (idx["库版本"], idx["条目数"], idx["工程根"]))
    for dom in sorted(by, key=lambda d: -len(by[d])):
        total = sum(x["字节"] for x in by[dom])
        print("  %-8s %3d 条  %8d B" % (dom, len(by[dom]), total))
    big = max(idx["条目"], key=lambda x: x["字节"])
    print("最大文档：%s（%d B）" % (big["路径"], big["字节"]))
    return 0


def cmd_check():
    if not os.path.isfile(INDEX_JSON):
        print("[FAIL] 索引不存在，请先 重建")
        return 1
    idx = load()
    fails = 0
    paths = [it["路径"] for it in idx["条目"]]
    if len(paths) != len(set(paths)):
        print("[FAIL] 索引内存在重复路径")
        fails += 1
    missing = [it["路径"] for it in idx["条目"] if not os.path.isfile(os.path.join(ROOT, it["路径"]))]
    if missing:
        print("[FAIL] 索引指向 %d 个已不存在的文件，需 重建：%s" % (len(missing), missing[:3]))
        fails += 1
    disk = {os.path.relpath(p, ROOT) for p in iter_files()}
    extra = disk - set(paths)
    if extra:
        print("[WARN] 磁盘有 %d 个未入索引的文档，需 重建：%s" % (len(extra), sorted(extra)[:3]))
    if fails == 0:
        print("[PASS] 索引一致：%d 条，域 %d 个" % (len(paths), len({it["域"] for it in idx["条目"]})))
    return 0 if fails == 0 else 1


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd in ("重建", "build"):
        idx = build()
        print("已重建：条目 %d｜索引 %s｜导航 %s" % (idx["条目数"], INDEX_JSON, INDEX_MD))
        return 0
    if cmd == "查":
        if len(argv) < 3:
            print("用法：知识库.py 查 <关键词>")
            return 2
        return cmd_find(" ".join(argv[2:]))
    if cmd == "域":
        if len(argv) < 3:
            print("用法：知识库.py 域 <域名>")
            return 2
        return cmd_domain(argv[2])
    if cmd == "统计":
        return cmd_stat()
    if cmd == "校验":
        return cmd_check()
    print("未知子命令：%s" % cmd)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
