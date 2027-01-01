# ZHC 四包发布前一致性门禁报告

- 生成时间：2026-12-29T19:05:43
- 真源目录：`D:\DevEnv\zhc\分发\skillhub`
- 结论：**通过**（63 项 / FAIL 0）

| 包 | 项 | 结果 | 检查内容 | 说明 |
|---|---|---|---|---|
| laomeng-zhc | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc | A7 | PASS | 必需文件齐全 | 18 文件 |
| laomeng-zhc | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.31 / SKILL=1.0.31 |
| laomeng-zhc | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc | A2 | PASS | 正文包内路径引用可解析 | 13 条引用全解析（跨包豁免 1 条） |
| laomeng-zhc | A3 | PASS | 计数口径与基线一致 | 与 契约_1.9.json 一致 |
| laomeng-zhc | A4 | PASS | 是否含内核的声明与实际一致 | 含内核 |
| laomeng-zhc | A8 | PASS | 内核指纹自洽 | 228153 B / 1CEB2D947FBA |
| laomeng-zhc | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 3 个待改名 |
| laomeng-zhc | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc | A12 | PASS | 文件类型受控（白名单） | 7 类已登记 |
| laomeng-zhc-agent | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-agent | A7 | PASS | 必需文件齐全 | 22 文件 |
| laomeng-zhc-agent | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.31 / SKILL=1.0.31 |
| laomeng-zhc-agent | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-agent | A2 | PASS | 正文包内路径引用可解析 | 16 条引用全解析 |
| laomeng-zhc-agent | A3 | PASS | 计数口径与基线一致 | 与 契约_1.9.json 一致 |
| laomeng-zhc-agent | A4 | PASS | 是否含内核的声明与实际一致 | 含内核 |
| laomeng-zhc-agent | A8 | PASS | 内核指纹自洽 | 228153 B / 1CEB2D947FBA |
| laomeng-zhc-agent | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 3 个待改名 |
| laomeng-zhc-agent | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-agent | A12 | PASS | 文件类型受控（白名单） | 7 类已登记 |
| laomeng-zhc-kb | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-kb | A7 | PASS | 必需文件齐全 | 10 文件 |
| laomeng-zhc-kb | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.31 / SKILL=1.0.31 |
| laomeng-zhc-kb | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-kb | A2 | PASS | 正文包内路径引用可解析 | 6 条引用全解析 |
| laomeng-zhc-kb | A3 | PASS | 计数口径与基线一致 | 与 契约_1.9.json 一致 |
| laomeng-zhc-kb | A4 | PASS | 是否含内核的声明与实际一致 | 不含内核（声明一致） |
| laomeng-zhc-kb | A8 | PASS | 内核指纹自洽 | 本包不含内核，跳过 |
| laomeng-zhc-kb | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 无 |
| laomeng-zhc-kb | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-kb | A12 | PASS | 文件类型受控（白名单） | 3 类已登记 |
| laomeng-zhc-tutorial | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-tutorial | A7 | PASS | 必需文件齐全 | 22 文件 |
| laomeng-zhc-tutorial | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.31 / SKILL=1.0.31 |
| laomeng-zhc-tutorial | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-tutorial | A2 | PASS | 正文包内路径引用可解析 | 19 条引用全解析 |
| laomeng-zhc-tutorial | A3 | PASS | 计数口径与基线一致 | 与 契约_1.9.json 一致 |
| laomeng-zhc-tutorial | A4 | PASS | 是否含内核的声明与实际一致 | 不含内核（声明一致） |
| laomeng-zhc-tutorial | A8 | PASS | 内核指纹自洽 | 本包不含内核，跳过 |
| laomeng-zhc-tutorial | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 7 个待改名 |
| laomeng-zhc-tutorial | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-tutorial | A12 | PASS | 文件类型受控（白名单） | 4 类已登记 |
| - | A13 | PASS | 真源根条目受控 | 4 个包目录 + 0 件在册历史件（白名单 12 件），无多余条目 |
| - | A14 | PASS | 真源历史件哈希锁定 | 12 件在册件基线：0 件在盘且 SHA256 逐件一致；其中 12 件为已裁定永久遗失（2026-12-08 四路取证不可回补，登记见说明.md 39.26，不阻断发布但持续声明） |
| - | A10 | PASS | 同源校验 references/快速参考.md | 4 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/错误码表_E_1.5.md | 4 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/契约_1.9_全量参考.md | 4 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/契约_1.8_全量参考.md | 3 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/桥报文协议.md | 1 包 / 1 个不同内容 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 授权.py | 包 8739 B / 根 8739 B，摘要一致 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 哨兵.py | 包 7374 B / 根 7374 B，摘要一致 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 签名.py | 包 7456 B / 根 7456 B，摘要一致 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 完整性.py | 包 16819 B / 根 16819 B，摘要一致 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 水印.py | 包 5482 B / 根 5482 B，摘要一致 |
| skill/laomeng-zhc | A15 | PASS | 安全件同源 发行标记.txt | 包 287 B / 根 287 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 授权.py | 包 8739 B / 根 8739 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 哨兵.py | 包 7374 B / 根 7374 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 签名.py | 包 7456 B / 根 7456 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 完整性.py | 包 16819 B / 根 16819 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 水印.py | 包 5482 B / 根 5482 B，摘要一致 |
| skill/laomeng-zhc-agent | A15 | PASS | 安全件同源 发行标记.txt | 包 287 B / 根 287 B，摘要一致 |
