# -*- coding: utf-8 -*-
"""P3c + P3d + P3e + P3f + P3g + P3h + P3i → v9 训练集（口径 P3-SFT-1.7）

输入: corpus_P3c.jsonl / corpus_P3d_H组.jsonl / corpus_P3e_亏损项.jsonl
      corpus_P3f_病灶收敛.jsonl / corpus_P3g_处方收敛.jsonl
      corpus_P3h_重名与幻觉收敛.jsonl / corpus_P3i_病灶清零收敛.jsonl
输出: sft_train_P3i.jsonl / sft_val_P3i.jsonl
      sft_train_short_P3i.jsonl / sft_val_short_P3i.jsonl

纪律（保证 v9 与 v8 唯一差异就是 P3i 新增语料，增益/退化可归因）：
1. 存量段归属逐条不动：P3c/P3d/P3e 用既有 seed=42 分层抽样复现；
   P3f/P3g/P3h 从 sft_train_P3f/P3g/P3h.jsonl 读回实际归属。
2. P3i（305 条，按 v8 归因处方逐族收敛）单独按 10% 划入验证集。
3. 不修改 zhc.py / SYNTAX_BRIEF / 评测集_100条_1.0.json。
4. BRIEF_SHORT 逐字复用 语料短提示_P3c.py 常量。
"""
import os
import io
import re
import json
import random
import collections

CORPUS = r"D:\DevEnv\zhc\方案\语料"
AGENT = r"D:\DevEnv\zhc\智能\zhc智能体.py"
VAL_RATE = 0.10
SEED = 42


def 取brief():
    s = io.open(AGENT, encoding="utf-8").read()
    return re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S).group(2)


def 取short():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "语料短提示_P3c.py")
    src = io.open(p, encoding="utf-8").read()
    return re.search(r'BRIEF_SHORT\s*=\s*(?:r?)(""")(.*?)\1', src, re.S).group(2)


def 读(path):
    with io.open(os.path.join(CORPUS, path), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def 分层划(rows, seed):
    """与 语料转SFT_P3c/P3d/P3e/P3g/P3h.py 完全一致的分层抽样，保证存量归属不变"""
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


def dump(rows, path, brief):
    with io.open(os.path.join(CORPUS, path), "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            rec = {"messages": [
                {"role": "system", "content": brief},
                {"role": "user", "content": "需求：" + r["需求"] + "\n\n只输出代码。"},
                {"role": "assistant", "content": r["代码"].rstrip() + "\n"},
            ], "id": r["id"], "分组": r["分组"], "层级": r["层级"]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("%-34s %d 条" % (path, len(rows)))


def main():
    brief = 取brief()
    short = 取short()

    c = 读("corpus_P3c.jsonl")
    d = 读("corpus_P3d_H组.jsonl")
    e = 读("corpus_P3e_亏损项.jsonl")
    f = 读("corpus_P3f_病灶收敛.jsonl")
    g = 读("corpus_P3g_处方收敛.jsonl")
    h = 读("corpus_P3h_重名与幻觉收敛.jsonl")
    i = 读("corpus_P3i_病灶清零收敛.jsonl")

    ids = set()
    for seg in (c, d, e, f, g, h, i):
        for r in seg:
            assert r["id"] not in ids, "id 冲突: %s" % r["id"]
            ids.add(r["id"])

    有 = set()
    for seg in (c, d, e, f, g, h):
        有 |= set(" ".join(r["需求"].split()) for r in seg)
    撞 = [r["id"] for r in i if " ".join(r["需求"].split()) in 有]
    assert not 撞, "P3i 与存量需求重复: %s" % 撞[:5]

    seen = set()
    dup = [r["id"] for r in i if (" ".join(r["需求"].split()) in seen) or seen.add(" ".join(r["需求"].split()))]
    assert not dup, "P3i 内部需求重复: %s" % dup[:5]

    c_tr, c_va = 分层划(c, SEED)
    d_tr, d_va = 分层划(d, SEED)
    e_tr, e_va = 分层划(e, SEED)

    # P3f / P3g / P3h 归属直接读回上一轮实际使用的划分，确保逐条一致
    p3f_train_ids = set(r["id"] for r in 读("sft_train_P3f.jsonl") if str(r["id"]).startswith("P3F-"))
    f_tr = [r for r in f if r["id"] in p3f_train_ids]
    f_va = [r for r in f if r["id"] not in p3f_train_ids]
    assert len(f_tr) + len(f_va) == len(f), "P3f 归属读回不全"

    p3g_train_ids = set(r["id"] for r in 读("sft_train_P3g.jsonl") if str(r["id"]).startswith("P3G-"))
    g_tr = [r for r in g if r["id"] in p3g_train_ids]
    g_va = [r for r in g if r["id"] not in p3g_train_ids]
    assert len(g_tr) + len(g_va) == len(g), "P3g 归属读回不全"

    p3h_train_ids = set(r["id"] for r in 读("sft_train_P3h.jsonl") if str(r["id"]).startswith("P3H-"))
    h_tr = [r for r in h if r["id"] in p3h_train_ids]
    h_va = [r for r in h if r["id"] not in p3h_train_ids]
    assert len(h_tr) + len(h_va) == len(h), "P3h 归属读回不全"

    i_tr, i_va = 分层划(i, SEED)

    tr = sorted(c_tr + d_tr + e_tr + f_tr + g_tr + h_tr + i_tr, key=lambda x: x["id"])
    va = sorted(c_va + d_va + e_va + f_va + g_va + h_va + i_va, key=lambda x: x["id"])

    print("P3c: %d 条 (train %d / val %d)" % (len(c), len(c_tr), len(c_va)))
    print("P3d: %d 条 (train %d / val %d)" % (len(d), len(d_tr), len(d_va)))
    print("P3e: %d 条 (train %d / val %d)" % (len(e), len(e_tr), len(e_va)))
    print("P3f: %d 条 (train %d / val %d)" % (len(f), len(f_tr), len(f_va)))
    print("P3g: %d 条 (train %d / val %d)" % (len(g), len(g_tr), len(g_va)))
    print("P3h: %d 条 (train %d / val %d)" % (len(h), len(h_tr), len(h_va)))
    print("P3i: %d 条 (train %d / val %d)" % (len(i), len(i_tr), len(i_va)))
    print("合计: train %d / val %d" % (len(tr), len(va)))

    存 = len(c_tr) + len(d_tr) + len(e_tr) + len(f_tr) + len(g_tr) + len(h_tr)
    assert len(c_tr) + len(d_tr) == 3067, "存量 train 与 v4 不符: %d" % (len(c_tr) + len(d_tr))
    assert len(c_va) + len(d_va) == 341, "存量 val 与 v4 不符: %d" % (len(c_va) + len(d_va))
    assert len(e_tr) == 293 and len(e_va) == 32, "P3e 划分与 v5 不符: %d/%d" % (len(e_tr), len(e_va))
    assert len(g_tr) == 288 and len(g_va) == 32, "P3g 划分与 v7 不符: %d/%d" % (len(g_tr), len(g_va))
    assert len(h_tr) == 273 and len(h_va) == 32, "P3h 划分与 v8 不符: %d/%d" % (len(h_tr), len(h_va))
    assert len(tr) - 存 == len(i_tr), "P3i 并入数量异常"
    assert 存 == 4254, "v8 存量 train 应为 4254: %d" % 存

    dump(tr, "sft_train_P3i.jsonl", brief)
    dump(va, "sft_val_P3i.jsonl", brief)
    dump(tr, "sft_train_short_P3i.jsonl", short)
    dump(va, "sft_val_short_P3i.jsonl", short)

    print("train 层级", dict(sorted(collections.Counter(r["层级"] for r in tr).items())))
    print("val   层级", dict(sorted(collections.Counter(r["层级"] for r in va).items())))
    print("train 分组", dict(sorted(collections.Counter(r["分组"] for r in tr).items())))
    print("val   分组", dict(sorted(collections.Counter(r["分组"] for r in va).items())))
    长 = sorted(len(r["代码"]) for r in tr)
    print("train 代码长度 中位 %d / P95 %d / 最大 %d" % (长[len(长) // 2], 长[int(len(长) * 0.95)], 长[-1]))
    print("SYNTAX_BRIEF %d 字 | BRIEF_SHORT %d 字" % (len(brief), len(short)))
    print("口径 P3-SFT-1.7 | seed=%d val_rate=%.2f" % (SEED, VAL_RATE))


if __name__ == "__main__":
    main()
