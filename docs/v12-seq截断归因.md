---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 350ab7144af9618434cdce7bfa6d84e8_5760cca6f9bf11f1a94f525400de85a5
    ReservedCode1: i99qX7J0vHx6J25WBOLYK0Aenu5cULavpUb8e7d4SorvfVNGTng00YHzl6cJbbNTn1SqfHapGEI3YYUj2Ypz+5pGpHglLjnDA2c0Y+omKbqoMeeiZhbYz3+k2aMscRaYxECSFBKcaEYWqSvxj+qHAfBxishm7gSBm09N4EkgtYMah6cTimT0SsG8hpg=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 350ab7144af9618434cdce7bfa6d84e8_5760cca6f9bf11f1a94f525400de85a5
    ReservedCode2: i99qX7J0vHx6J25WBOLYK0Aenu5cULavpUb8e7d4SorvfVNGTng00YHzl6cJbbNTn1SqfHapGEI3YYUj2Ypz+5pGpHglLjnDA2c0Y+omKbqoMeeiZhbYz3+k2aMscRaYxECSFBKcaEYWqSvxj+qHAfBxishm7gSBm09N4EkgtYMah6cTimT0SsG8hpg=
---

# v12 序列截断归因：seq=896 下训练信号为空

口径：P3-PLAN-1.0 附项（对 v12 处方 §1「seq 896 与 v11 逐字相同」的量测复核）
出具日期：2026-12-17
结论等级：**实测证据（非推断）**

## 一、发现

按 v12 处方 §4 命令口径以 `--seq 896` 起跑前置检查时，用基座 tokenizer
（`Qwen2.5-Coder-3B-Instruct-fresh`，`apply_chat_template` 全文本 + `truncation=True,
max_length=seq`，与 `训练QLoRA_P3v2.py::load_split` 同一路径）对 v12 数据集逐条量测，
assistant 段（即答案代码）在序列窗口内的可见长度如下：

| seq 上限 | train 整条未截断 | assistant 部分可见 | assistant 全失 | 代码平均可见率 |
|---|---|---|---|---|
| 896 | 0 / 517（0%） | 0 | **517** | **0%** |
| 1280 | 0 / 517（0%） | 0 | **517** | **0%** |
| 1792 | 481 / 517（93%） | 36 | 0 | 98% |
| 2048 | 517 / 517（100%） | 0 | 0 | 100% |

val（60 条）同向：seq=896 / 1280 全失，seq=1792 98%，seq=2048 100%。
补强段 k-*（108 条）总长 P50=1707，seq=896 下代码可见率 0%。

数据集总长：train P50=1640 / max=1896；val P50=1641 / max=1885。
由 `SYNTAX_BRIEF`（2038 字）+ user 需求构成的 prompt 前缀已占用约 1200–1500 token，
`seq=896` 与 `seq=1280` 两个上限都落在前缀内部，答案段从未进入训练窗口。

## 二、对既有归因的重判

- v10、v11 若确以 `seq=896` 训练，则两版的**答案段全部被截断**，模型只学到
  「brief + 需求前缀」的续写起点，未学到任何代码目标。这与此前观测到的
  「净增益 +0.0、L1 36/40、能力在组间平移而非净增」完全吻合：
  训练信号为空时，权重更新只反映前缀分布，输出分布不会出现定向增益。
- 因此 v11 作废归因中的判断二（**「训练集构成对 L1 基础语法分布造成挤压」**）
  在 `seq=896` 前提下**不成立**——挤压需要一个有效的训练信号才能发生。
  该判断须降级为「未证」，不与新证据并列陈述。

## 三、对 v12 执行的调整

| 项 | 处方原值 | 实际执行 | 依据 |
|---|---|---|---|
| 训练集 | P3-SFT-1.9（577 条） | 同左 | 处方 §3 |
| lr | 1e-4 | 1e-4 | 照抄 |
| accum | 8 | 8 | 照抄 |
| epochs | 1.0 | 1.0 | 照抄 |
| seq | 896 | **2048** | 本节 §1 量测，896/1280 代码可见率 0%，1792 尚有 36 条部分截断 |
| 评测集 / SYNTAX_BRIEF / BRIEF_SHORT / 判据 | 不动 | 不动 | 处方 §6 |

调整后的实验性质变更（如实记账）：

- 原设计「唯一变量=训练集，对照 v11」。因 v11 训练信号为空，该对照基线无效。
- 现设计「训练集 × seq 两处变更，对照 v9 评测基线 89.0%」。判据三项
  （E204 残留=0 / 一次通过率>89.0% / 逐条退化≤3）与附加硬条件（L1≥40/40）不变。
- 若 v12 达 PASS，增益**不得单独归因于训练集**；需补一版对照
  （tag `v11r`：P3-SFT-1.8 旧数据 + seq 2048，仅改 seq）才能分离两个变量。

## 四、后续动作

1. v12 以 seq=2048 训练（517 条 × 1 epoch，accum 8）。
2. 评测沿用 `评测_P3_hf.py --模式 chat --tag sft_v12`，与 v9 同栈同口径。
3. 验收沿用 `验收_P3j_vs_v9.py --base sft_v9 --cand sft_v12`。
4. 无论 v12 结论，均补跑 `v11r` 对照，用于判定「seq 修复」与「训练集处方」各自贡献。
5. 处方 §1 的 `seq 896` 应在新处方中订正为 `seq ≥ 2048`，并加一条执行前置门禁：
   起跑前必须输出「代码平均可见率」，低于 100% 拒绝开训。

*（内容由AI生成，仅供参考）*
*（内容由AI生成，仅供参考）*
