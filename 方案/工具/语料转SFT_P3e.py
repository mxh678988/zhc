# -*- coding: utf-8 -*-
"""P3c 全量 + P3d 增量 + P3e 亏损项补强 → v5 训练集（口径 P3-SFT-1.3）

输入: 方案\\语料\\corpus_P3c.jsonl        （3028 条，v3/v4 已用）
      方案\\语料\\corpus_P3d_H组.jsonl    （380 条，H 组系统与环境）
      方案\\语料\\corpus_P3e_亏损项.jsonl （325 条，v4 相对 v3 的新增失败项补强）
输出: sft_train_P3e.jsonl / sft_val_P3e.jsonl              （system=SYNTAX_BRIEF）
      sft_train_short_P3e.jsonl / sft_val_short_P3e.jsonl  （system=BRIEF_SHORT，训练用）

关键纪律（保证 v5 与 v4 唯一差异就是 P3e 新增语料，增益可归因）：
1. 三段独立划分。P3c、P3d 严格复用 seed=42 的既有分层抽样逻辑，所得 train/val
   与 v4 逐条一致；P3e 增量单独按 10% 划入验证集。三段混在一起重新分层会使
   存量各条归属被长度变化打乱，v4 的可比性立刻失效。
2. 不修改 zhc.py / SYNTAX_BRIEF / 评测集_100条_1.0.json（语言面契约冻结）。
3. BRIEF_SHORT 逐字复用 语料短提示_P3c.py 中的常量，不新增约束条目，
   避免"提示词变强"与"语料增加"两个变量混在一起。
4. 需求字面查重双向进行：P3e 不得与 P3c/P3d 同题，避免同一需求出现两套答案。
"""
import os
import io
import re
import json
import random
import importlib.util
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
    spec = importlib.util.spec_from_file_location("short_p3c", p)
    m = importlib.util.module_from_spec(spec)
    src = io.open(p, encoding="utf-8").read()
    return re.search(r'BRIEF_SHORT\s*=\s*(?:r?)(""")(.*?)\1', src, re.S).group(2)


def 读(path):
    with io.open(os.path.join(CORPUS, path), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def 分层划(rows, seed):
    """与 语料转SFT_P3d.py 完全一致的分层抽样，保证 P3c/P3d 部分归属与 v4 相同"""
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

    ids = set(r["id"] for r in c) | set(r["id"] for r in d) | set(r["id"] for r in e)
    assert len(ids) == len(c) + len(d) + len(e), "P3e/P3d/P3c 存在 id 冲突"

    # 需求字面查重：P3e 不得与存量同题
    有 = set(r["需求"].strip() for r in c) | set(r["需求"].strip() for r in d)
    撞 = [r["id"] for r in e if r["需求"].strip() in 有]
    assert not 撞, "P3e 与存量需求重复: %s" % 撞[:5]

    # P3e 内部自去重
    seen = set()
    dup = []
    for r in e:
        k = r["需求"].strip()
        if k in seen:
            dup.append(r["id"])
        seen.add(k)
    assert not dup, "P3e 内部需求重复: %s" % dup[:5]

    c_tr, c_va = 分层划(c, SEED)
    d_tr, d_va = 分层划(d, SEED)
    e_tr, e_va = 分层划(e, SEED)

    tr = sorted(c_tr + d_tr + e_tr, key=lambda x: x["id"])
    va = sorted(c_va + d_va + e_va, key=lambda x: x["id"])

    # 复算校验：P3c + P3d 的 train/val 总数必须与 v4 一致
    print("P3c: %d 条 (train %d / val %d)" % (len(c), len(c_tr), len(c_va)))
    print("P3d: %d 条 (train %d / val %d)" % (len(d), len(d_tr), len(d_va)))
    print("P3e: %d 条 (train %d / val %d)" % (len(e), len(e_tr), len(e_va)))
    print("合计: train %d / val %d" % (len(tr), len(va)))
    assert len(c_tr) + len(d_tr) == 3067, "存量 train 数与 v4 不符: %d" % (len(c_tr) + len(d_tr))
    assert len(c_va) + len(d_va) == 341, "存量 val 数与 v4 不符: %d" % (len(c_va) + len(d_va))

    dump(tr, "sft_train_P3e.jsonl", brief)
    dump(va, "sft_val_P3e.jsonl", brief)
    dump(tr, "sft_train_short_P3e.jsonl", short)
    dump(va, "sft_val_short_P3e.jsonl", short)

    print("train 层级", dict(collections.Counter(r["层级"] for r in tr)))
    print("val   层级", dict(collections.Counter(r["层级"] for r in va)))
    print("train 分组", dict(sorted(collections.Counter(r["分组"] for r in tr).items())))
    print("val   分组", dict(sorted(collections.Counter(r["分组"] for r in va).items())))
    长 = sorted(len(r["代码"]) for r in tr)
    print("train 代码长度 中位 %d / P95 %d / 最大 %d" % (长[len(长) // 2], 长[int(len(长) * 0.95)], 长[-1]))
    print("SYNTAX_BRIEF %d 字 | BRIEF_SHORT %d 字" % (len(brief), len(short)))
    print("口径 P3-SFT-1.3 | seed=%d val_rate=%.2f" % (SEED, VAL_RATE))


if __name__ == "__main__":
    main()
