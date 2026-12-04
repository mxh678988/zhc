# -*- coding: utf-8 -*-
"""P3 语料 → SFT 训练集转换（口径 P3-SFT-1.0）

输入: D:\DevEnv\zhc\方案\语料\corpus_P3b.jsonl（由 语料生成_P3.py 产出，全部通过内核前端全链路）
输出: D:\DevEnv\zhc\方案\语料\sft_train_P3b.jsonl / sft_val_P3b.jsonl

格式: {"messages":[{"role":"system","content":SYNTAX_BRIEF},
                  {"role":"user","content":"<需求>"},
                  {"role":"assistant","content":"<ZHC 代码>"}]}

划分: 90/10，按 id 排序后固定随机种子 42 分层抽（保证 A~J 每组都进验证集）。
纪律: 不改 zhc.py、不改 SYNTAX_BRIEF、不改评测集；SYNTAX_BRIEF 从 智能/zhc智能体.py 正则抽取，与推理完全同源。
"""
import os
import re
import io
import json
import random
import collections

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AGENT = os.path.join(ZHC, "智能", "zhc智能体.py")
SRC = os.path.join(ZHC, "方案", "语料", "corpus_P3b.jsonl")
OUT_DIR = os.path.join(ZHC, "方案", "语料")
VAL_RATE = 0.10
SEED = 42


def 取brief():
    s = io.open(AGENT, encoding="utf-8").read()
    return re.search(r"SYNTAX_BRIEF\s*=\s*(?:r?)('''|\"\"\")(.*?)\1", s, re.S).group(2)


def main():
    brief = 取brief()
    rows = [json.loads(l) for l in io.open(SRC, encoding="utf-8") if l.strip()]
    print("语料条数 %d，SYNTAX_BRIEF %d 字" % (len(rows), len(brief)))

    # 分层抽样：按 分组 分组，每组取 10% 作验证
    rnd = random.Random(SEED)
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

    def dump(rows_, path):
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            for r in rows_:
                rec = {"messages": [
                    {"role": "system", "content": brief},
                    {"role": "user", "content": "需求：" + r["需求"] + "\n\n只输出代码。"},
                    {"role": "assistant", "content": r["代码"].rstrip() + "\n"},
                ], "id": r["id"], "分组": r["分组"], "层级": r["层级"]}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("%s  %d 条" % (os.path.basename(path), len(rows_)))

    tr = os.path.join(OUT_DIR, "sft_train_P3b.jsonl")
    va = os.path.join(OUT_DIR, "sft_val_P3b.jsonl")
    dump(sorted(train, key=lambda x: x["id"]), tr)
    dump(sorted(val, key=lambda x: x["id"]), va)

    # 统计
    print("层级分布 train:", dict(collections.Counter(r["层级"] for r in train)))
    print("层级分布 val  :", dict(collections.Counter(r["层级"] for r in val)))
    print("分组分布 val  :", dict(sorted(collections.Counter(r["分组"] for r in val).items())))
    长 = sorted(len(r["代码"]) for r in rows)
    print("代码长度 中位 %d / P95 %d / 最大 %d" % (长[len(长) // 2], 长[int(len(长) * 0.95)], 长[-1]))
    print("口径 P3-SFT-1.0 | seed=%d val_rate=%.2f" % (SEED, VAL_RATE))


if __name__ == "__main__":
    main()
