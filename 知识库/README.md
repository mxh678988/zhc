---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 350ab7144af9618434cdce7bfa6d84e8_72917f9be0bb11f189bc525400248c00
    ReservedCode1: lgiIJtkiQNxw7SriSTRLFQ4Z+hnxWIsScKosIVTH0amwgqD3p5tOt+BX+GgCkYiPGoOIHxniZJkpfKzllS/0FK3uomRGm8lMVlyFw3SCOG/lla4Hu7QOcc/q17KNFRLQTZ3rBpreesEYb4fuucPAx2LzbX1Evb+FeWIPhXGEfcJKipITJ/uQdFSaNdo=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 350ab7144af9618434cdce7bfa6d84e8_72917f9be0bb11f189bc525400248c00
    ReservedCode2: lgiIJtkiQNxw7SriSTRLFQ4Z+hnxWIsScKosIVTH0amwgqD3p5tOt+BX+GgCkYiPGoOIHxniZJkpfKzllS/0FK3uomRGm8lMVlyFw3SCOG/lla4Hu7QOcc/q17KNFRLQTZ3rBpreesEYb4fuucPAx2LzbX1Evb+FeWIPhXGEfcJKipITJ/uQdFSaNdo=
---

# ZHC 工程知识库

把工程里散落的 200+ 份文档（契约、门禁、宪章、错误码、分发技能、教程、推理台账）编成一份可检索的索引，解决三件事：**找不到、记不住版本、不知道以哪份为准**。

## 一、设计原则（为什么它不拖慢开发）

| 原则 | 做法 | 对开发的影响 |
|---|---|---|
| 只读 | 只读文件、只写自己的 `知识库\` 目录 | 不改任何源文档，不动内核 |
| 离线 | 纯标准库、无网络、无第三方包 | 秒级完成 |
| 幂等 | 重复「重建」结果一致，增删文件自动跟随 | 无需手工维护 |
| 不进门禁 | 独立运行，不参与构建链路 | 不增加门禁耗时 |
| 可核对 | 每条带 `sha256` 前 16 位与修改时间 | 引用文档可追指纹 |

## 二、怎么用

```powershell
cd D:\DevEnv\zhc
$env:PYTHONIOENCODING='utf-8'

python -X utf8 知识库\知识库.py 重建          # 全量扫描，重写索引与导航
python -X utf8 知识库\知识库.py 查 门禁        # 关键词检索（多词空格分隔＝同时命中）
python -X utf8 知识库\知识库.py 域 契约        # 列出某个域的全部文档
python -X utf8 知识库\知识库.py 统计          # 域分布与总量
python -X utf8 知识库\知识库.py 校验          # 索引与磁盘一致性自检
```

产物：

- `知识库\知识库索引.json` —— 机器可读，供 IDE 扩展、智能体、门禁脚本消费
- `知识库\知识库.md` —— 人读导航，按域分组的表格（文档 / 版本 / 大小 / 摘要）

## 三、域划分

| 域 | 覆盖内容 | 现状 |
|---|---|---|
| 契约 | `契约_x.y.json/.md`、AGENT/LSP/OFFICE-WEB 契约草案、协议面同步方案 | 27 条 |
| 错误码 | `方案\错误码库\`（语义层、账簿、全库、工具）+ 历史错误码表 | 9 条 |
| 门禁 | 各级门禁设计、点验卡、通过报告、消融复算 | 21 条 |
| 治理 | 架构宪章、冻结路线、冻结清单、台账条目、命名映射、分层清单 | 15 条 |
| 评测基线 | 评测集、一次通过率基线、实测报告、验证证据 | 6 条 |
| 推理台账 | `推理\` 下 TYR 验证报告、GUI 接轨与自检口径 | 91 条 |
| 分发技能 | `分发\skill*\` 四目录 references 与技能正文 | 39 条 |
| 教程 | `教程\` 全部课程与示例说明 | 9 条 |
| 路线选型 | 可行性评估、技术选型、立项书 | 3 条 |
| 壳与工具链 | Tauri2 壳命令验证与工具链口径 | 2 条 |
| 其他 | 品牌资产、补丁 | 3 条 |

当前总量 **225 条 / 11 个域**（2026-11-15 首次建立）。

## 四、与错误码库的分工

- 「这句话什么意思／有没有相关资料」→ 知识库 `查 <关键词>`
- 「`[E303]` 是什么、怎么修、在哪触发」→ `python -X utf8 方案\错误码库\错误码库.py 查 E303`

知识库 `查` 子命令检测到 `Exxx` 形态时会自动提示转到错误码库，两库不重叠。

## 五、维护时机

1. 新增契约版本、门禁通过报告、验证报告落盘后；
2. 分发包升版、`references` 追平后；
3. 教程新增课次后；
4. 提交前跑一次 `校验`：`[PASS]` 说明索引与磁盘一致，`[WARN]` 说明有文档未入索引，`[FAIL]` 说明索引指向已删文件——`重建` 即可消解。

## 六、不纳入索引的东西（有意排除）

| 排除项 | 原因 |
|---|---|
| `方案\门禁数据\`（1400+ 日志/种子文件） | 一次性证据，非知识文档 |
| `推理\冻结\<版本>\` 快照副本 | 版本档案，入口只有 `清单.json`（已单独纳入治理域） |
| 构建中间物、`build\`、`__pycache__`、运行日志 | 无检索价值 |
| `.zc` 源码、`.py` 脚本 | 代码走 IDE 与门禁，不走文档库 |
*（内容由AI生成，仅供参考）*
