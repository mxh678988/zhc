# -*- coding: utf-8 -*-
"""P3k → v12 训练集（口径 P3-SFT-1.9）

依据 方案\\v12_训练集处方_1.0.md 三段式：
  基础段   corpus_P3i_病灶清零收敛.jsonl          305 条，全量保留
  复合段   corpus_P3j_零亏损收敛.jsonl    420 → 152（八族等比分层抽样 152/420，seed=42）
  补强段   corpus_P3k_L1基础补强.jsonl            120 条，四子族各 30，成对呈现错误写法→正确代码

输出：sft_train_P3k.jsonl / sft_val_P3k.jsonl / sft_train_short_P3k.jsonl / sft_val_short_P3k.jsonl
VAL_RATE=0.10，SEED=42，分层口径与 语料转SFT_P3i/P3j.py 逐字一致。

纪律：不改 zhc.py / SYNTAX_BRIEF / BRIEF_SHORT / 评测集；输入只读，不删留档产物。
"""
from __future__ import annotations

import collections
import io
import json
import os
import random
import re
import sys

ZHC = r"D:\DevEnv\zhc"
CORPUS = os.path.join(ZHC, "方案", "语料")
AGENT = os.path.join(ZHC, "智能", "zhc智能体.py")
VAL_RATE = 0.10
SEED = 42
复合目标 = 152
口径 = "P3-SFT-1.9"


def 取brief():
    s = io.open(AGENT, encoding="utf-8").read()
    m = re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S)
    assert m, "SYNTAX_BRIEF 未找到"
    return m.group(2)


def 取short():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "语料短提示_P3c.py")
    src = io.open(p, encoding="utf-8").read()
    m = re.search(r'BRIEF_SHORT\s*=\s*(?:r?)(""")(.*?)\1', src, re.S)
    assert m, "BRIEF_SHORT 未找到"
    return m.group(2)


def 读(path):
    p = os.path.join(CORPUS, path)
    if not os.path.exists(p):
        raise SystemExit("缺少输入语料：%s" % p)
    with io.open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def 分层划(rows, seed):
    """与 语料转SFT_P3c/P3d/P3e/P3g/P3h/P3i/P3j.py 完全一致的分层抽样。"""
    rnd = random.Random(seed)
    by_g = collections.defaultdict(list)
    for r in rows:
        by_g[r["分组"]].append(r)
    train, val = [], []
    for g in sorted(by_g):
        lst = sorted(by_g[g], key=lambda x: x["id"])
        rnd.shuffle(lst)
        k = max(1, int(round(len(lst) * VAL_RATE)))
        val.extend(lst[:k])
        train.extend(lst[k:])
    return train, val


def 等比抽(rows, 目标, seed):
    """八族等比分层抽样（最大余数法补足），组内按 id 排序后 seed 洗牌取前 k。"""
    rnd = random.Random(seed)
    by_g = collections.defaultdict(list)
    for r in rows:
        by_g[r["分组"]].append(r)
    总 = len(rows)
    额 = {}
    余 = []
    for g, lst in by_g.items():
        精 = 目标 * len(lst) / float(总)
        额[g] = int(精)
        余.append((精 - int(精), g))
    while sum(额.values()) < 目标:
        余.sort(key=lambda x: (-x[0], x[1]))
        额[余[0][1]] += 1
        余[0] = (余[0][0] - 1.0, 余[0][1])
    out = []
    for g in sorted(by_g):
        lst = sorted(by_g[g], key=lambda x: x["id"])
        rnd.shuffle(lst)
        out.extend(lst[:额[g]])
    return out, 额


def 组user(r):
    """补强段（k-*）按处方「成对呈现（错误形态→正确形态）」渲染；
    基础段/复合段沿用 P3-SFT-1.7/1.8 的单轮形态，逐字不动。"""
    需 = r["需求"]
    if str(r.get("分组", "")).startswith("k-") and r.get("错误写法"):
        return ("需求：" + 需 +
                "\n\n下面这段写法编译报错：\n" + r["错误写法"].rstrip() +
                "\n\n请给出能编译通过的完整代码，只输出代码。")
    return "需求：" + 需 + "\n\n只输出代码。"


def dump(rows, path, brief):
    with io.open(os.path.join(CORPUS, path), "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            rec = {"messages": [
                {"role": "system", "content": brief},
                {"role": "user", "content": 组user(r)},
                {"role": "assistant", "content": r["代码"].rstrip() + "\n"},
            ], "id": r["id"], "分组": r["分组"], "层级": r["层级"]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("%-36s %d 条" % (path, len(rows)))


def main():
    brief = 取brief()
    short = 取short()

    i_rows = 读("corpus_P3i_病灶清零收敛.jsonl")
    j_rows = 读("corpus_P3j_零亏损收敛.jsonl")
    k_rows = 读("corpus_P3k_L1基础补强.jsonl")

    # P3k 补 分组字段（子族）
    for r in k_rows:
        r.setdefault("分组", r.get("子族", "k"))
        r.setdefault("层级", "L1")

    # id 唯一性
    ids = set()
    for seg in (i_rows, j_rows, k_rows):
        for r in seg:
            assert r["id"] not in ids, "id 冲突: %s" % r["id"]
            ids.add(r["id"])

    # 需求互不重复
    有 = set(" ".join(r["需求"].split()) for r in i_rows) | \
         set(" ".join(r["需求"].split()) for r in j_rows)
    撞 = [r["id"] for r in k_rows if " ".join(r["需求"].split()) in 有]
    assert not 撞, "P3k 与基础/复合段需求重复: %s" % 撞[:5]
    seen = set()
    dup = [r["id"] for r in k_rows
           if (" ".join(r["需求"].split()) in seen) or seen.add(" ".join(r["需求"].split()))]
    assert not dup, "P3k 内部需求重复: %s" % dup[:5]

    # 三段切分
    i_tr, i_va = 分层划(i_rows, SEED)
    j_sel, j额 = 等比抽(j_rows, 复合目标, SEED)
    j_tr, j_va = 分层划(j_sel, SEED)
    k_tr, k_va = 分层划(k_rows, SEED)

    tr = i_tr + j_tr + k_tr
    va = i_va + j_va + k_va

    print("=" * 68)
    print("口径 %s | seed=%d | val_rate=%.2f" % (口径, SEED, VAL_RATE))
    print("基础段 P3i  %3d 条（全量保留） → train %d / val %d" % (len(i_rows), len(i_tr), len(i_va)))
    print("复合段 P3j  %3d → %d 条（等比 %.1f%%） → train %d / val %d"
          % (len(j_rows), len(j_sel), 100.0 * len(j_sel) / len(j_rows), len(j_tr), len(j_va)))
    print("补强段 P3k  %3d 条（四子族各 30） → train %d / val %d" % (len(k_rows), len(k_tr), len(k_va)))
    print("合计 %d 条 → train %d / val %d" % (len(tr) + len(va), len(tr), len(va)))
    print("基础侧占比（基础+补强）/总量 = %d/%d = %.1f%%"
          % (len(i_rows) + len(k_rows), len(tr) + len(va),
             100.0 * (len(i_rows) + len(k_rows)) / (len(tr) + len(va))))
    print("复合段等比配额", j额)

    for 名, seg in (("baseline", tr + va),):
        层 = collections.Counter(r["层级"] for r in seg)
        组 = collections.Counter(r["分组"] for r in seg)
        print("%s 层级 %s" % (名, dict(层)))
        print("%s 分组 %s" % (名, dict(组)))
    长 = sorted(len(r["代码"]) for r in tr + va)
    print("代码长度 中位 %d / P95 %d / 最大 %d"
          % (长[len(长) // 2], 长[int(len(长) * 0.95)], 长[-1]))
    print("SYNTAX_BRIEF %d 字 | BRIEF_SHORT %d 字" % (len(brief), len(short)))

    # 断言处方规模
    assert len(i_rows) == 305, "基础段应为 305 条，实为 %d" % len(i_rows)
    assert len(k_rows) == 120, "补强段应为 120 条，实为 %d" % len(k_rows)
    assert len(j_sel) == 复合目标, "复合段应为 %d 条，实为 %d" % (复合目标, len(j_sel))
    assert collections.Counter(r["子族"] for r in k_rows) == \
        collections.Counter({"k-A": 30, "k-B": 30, "k-C": 30, "k-D": 30}), "四子族份额不符"

    dump(tr, "sft_train_P3k.jsonl", brief)
    dump(va, "sft_val_P3k.jsonl", brief)
    dump(tr, "sft_train_short_P3k.jsonl", short)
    dump(va, "sft_val_short_P3k.jsonl", short)
    print("完成。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
    main()
