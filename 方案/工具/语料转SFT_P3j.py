# -*- coding: utf-8 -*-
"""P3j → v10 训练集（口径 P3-SFT-1.8）

纪律：v10 与 v9 的唯一差异是 P3j 新增 420 条（其中 10% 划入验证集）。
存量段逐条复用 sft_train_P3i.jsonl / sft_val_P3i.jsonl 的实际归属，不改任何存量样本。

输入: sft_train_P3i.jsonl / sft_val_P3i.jsonl（v9 实际训练集）
      corpus_P3j_零亏损收敛.jsonl（P3j 八族 420 条，全量 ok=true）
输出: sft_train_P3j.jsonl / sft_val_P3j.jsonl
      sft_train_short_P3j.jsonl / sft_val_short_P3j.jsonl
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


def 转(行, brief):
    rec = {"messages": [
        {"role": "system", "content": brief},
        {"role": "user", "content": "需求：" + 行["需求"] + "\n\n只输出代码。"},
        {"role": "assistant", "content": 行["代码"].rstrip() + "\n"},
    ], "id": 行["id"], "分组": 行["分组"], "层级": 行["层级"]}
    return rec


def 需求集(recs):
    s = set()
    for r in recs:
        u = [m["content"] for m in r["messages"] if m["role"] == "user"][0]
        s.add(" ".join(u.replace("需求：", "").replace("只输出代码。", "").split()))
    return s


def dump(rows, path, brief, 形态):
    with io.open(os.path.join(CORPUS, path), "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            if 形态 == "corpus":
                rec = 转(r, brief)
            else:
                rec = r
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("%-30s %d 条" % (path, len(rows)))


def main():
    brief = 取brief()
    short = 取short()

    存量训练 = 读("sft_train_P3i.jsonl")
    存量验证 = 读("sft_val_P3i.jsonl")
    有 = 需求集(存量训练) | 需求集(存量验证)

    j = 读("corpus_P3j_零亏损收敛.jsonl")
    assert len(j) == 420, "P3j 条数应为 420: %d" % len(j)
    assert all(r["id"].startswith("P3J-") for r in j), "P3j id 前缀异常"
    撞 = [r["id"] for r in j if " ".join(r["需求"].split()) in 有]
    assert not 撞, "P3j 与存量需求重复: %s" % 撞[:5]
    存id = set(r["id"] for r in 存量训练) | set(r["id"] for r in 存量验证)
    assert not (存id & set(r["id"] for r in j)), "P3j id 与存量冲突"

    j_tr, j_va = 分层划(j, SEED)
    assert len(j_tr) + len(j_va) == 420

    tr = 存量训练 + [转(r, brief) for r in j_tr]
    va = 存量验证 + [转(r, brief) for r in j_va]

    存tr_codes = set(m["content"] for r in 存量训练 for m in r["messages"] if m["role"] == "assistant")
    tr_short = []
    for r in 存量训练:
        tr_short.append(r)
    tr_short = [dict(r, messages=[{"role": "system", "content": short}] + r["messages"][1:])
                for r in 存量训练] + [转(r, short) for r in j_tr]
    va_short = [dict(r, messages=[{"role": "system", "content": short}] + r["messages"][1:])
                for r in 存量验证] + [转(r, short) for r in j_va]

    print("存量 v9: train %d / val %d" % (len(存量训练), len(存量验证)))
    print("P3j：train %d / val %d" % (len(j_tr), len(j_va)))
    print("合并 v10: train %d / val %d" % (len(tr), len(va)))

    assert len(tr) == len(存量训练) + len(j_tr), "train 拼接异常"
    assert len(va) == len(存量验证) + len(j_va), "val 拼接异常"
    assert len(tr) > 4254, "v10 train 应大于 v8 存量 4254: %d" % len(tr)

    with io.open(os.path.join(CORPUS, "sft_train_P3j.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in tr:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with io.open(os.path.join(CORPUS, "sft_val_P3j.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in va:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with io.open(os.path.join(CORPUS, "sft_train_short_P3j.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in tr_short:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with io.open(os.path.join(CORPUS, "sft_val_short_P3j.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in va_short:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("sft_train_P3j.jsonl          %d 条" % len(tr))
    print("sft_val_P3j.jsonl            %d 条" % len(va))
    print("sft_train_short_P3j.jsonl    %d 条" % len(tr_short))
    print("sft_val_short_P3j.jsonl      %d 条" % len(va_short))

    print("v10 train 层级", dict(sorted(collections.Counter(r.get("层级") for r in tr).items(), key=lambda x: str(x[0]))))
    print("v10 val   层级", dict(sorted(collections.Counter(r.get("层级") for r in va).items(), key=lambda x: str(x[0]))))
    print("SYNTAX_BRIEF %d 字 | BRIEF_SHORT %d 字" % (len(brief), len(short)))
    print("口径 P3-SFT-1.8 | seed=%d val_rate=%.2f" % (SEED, VAL_RATE))


if __name__ == "__main__":
    main()
