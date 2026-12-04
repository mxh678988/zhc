# -*- coding: utf-8 -*-
"""P3c 全量 + P3d 增量 → v4 训练集（口径 P3-SFT-1.2）

输入: 方案\\语料\\corpus_P3c.jsonl（3408 前身，3028 条，v3 已用完）
      方案\\语料\\corpus_P3d_H组.jsonl（380 条，H 组系统与环境 + 内置函数名纠正）
输出: sft_train_P3d.jsonl / sft_val_P3d.jsonl                （system=SYNTAX_BRIEF）
      sft_train_short_P3d.jsonl / sft_val_short_P3d.jsonl    （system=BRIEF_SHORT，训练用）

关键纪律（保证 v4 与 v3 唯一差异就是新增语料，增益可归因）：
1. 两次划分独立进行。P3c 部分严格复用 seed=42 的既有划分逻辑，所得 train/val
   与 v3 逐条一致；P3d 增量单独按 10% 划入验证集。若把两者混在一起重新分层抽样，
   P3c 各条归属会被长度变化打乱，v3 的可比性立刻失效。
2. 不修改 zhc.py / SYNTAX_BRIEF / 评测集_100条_1.0.json。
3. BRIEF_SHORT 逐字复用 语料短提示_P3c.py 中的常量，不新增第 14 条约束，
   避免"提示词变强"与"语料增加"两个变量混在一起。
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
    """与 语料转SFT_P3c.py 完全一致的分层抽样，保证 P3c 部分归属与 v3 相同"""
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
    print("%-32s %d 条" % (path, len(rows)))


def main():
    brief = 取brief()
    short = 取short()

    c = 读("corpus_P3c.jsonl")
    d = 读("corpus_P3d_H组.jsonl")
    ids = set(r["id"] for r in c) | set(r["id"] for r in d)
    assert len(ids) == len(c) + len(d), "P3d 与 P3c 存在 id 冲突"

    # 需求字面查重：增量不得与存量同题，避免同一需求出现两套答案
    有 = set(r["需求"].strip() for r in c)
    撞 = [r["id"] for r in d if r["需求"].strip() in 有]
    assert not 撞, "增量与存量需求重复: %s" % 撞[:5]

    c_tr, c_va = 分层划(c, SEED)
    d_tr, d_va = 分层划(d, SEED)

    tr = sorted(c_tr + d_tr, key=lambda x: x["id"])
    va = sorted(c_va + d_va, key=lambda x: x["id"])

    print("P3c: %d 条 (train %d / val %d)" % (len(c), len(c_tr), len(c_va)))
    print("P3d: %d 条 (train %d / val %d)" % (len(d), len(d_tr), len(d_va)))
    print("合计: train %d / val %d" % (len(tr), len(va)))

    dump(tr, "sft_train_P3d.jsonl", brief)
    dump(va, "sft_val_P3d.jsonl", brief)
    dump(tr, "sft_train_short_P3d.jsonl", short)
    dump(va, "sft_val_short_P3d.jsonl", short)

    print("train 层级", dict(collections.Counter(r["层级"] for r in tr)))
    print("val   层级", dict(collections.Counter(r["层级"] for r in va)))
    print("train 分组", dict(sorted(collections.Counter(r["分组"] for r in tr).items())))
    print("val   分组", dict(sorted(collections.Counter(r["分组"] for r in va).items())))
    长 = sorted(len(r["代码"]) for r in tr)
    print("train 代码长度 中位 %d / P95 %d / 最大 %d" % (长[len(长) // 2], 长[int(len(长) * 0.95)], 长[-1]))
    print("SYNTAX_BRIEF %d 字 | BRIEF_SHORT %d 字" % (len(brief), len(short)))
    print("口径 P3-SFT-1.2 | seed=%d val_rate=%.2f" % (SEED, VAL_RATE))


if __name__ == "__main__":
    main()
