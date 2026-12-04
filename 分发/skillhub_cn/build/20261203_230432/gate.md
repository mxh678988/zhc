# ZHC 四包发布前一致性门禁报告

- 生成时间：2026-12-03T23:04:32
- 真源目录：`D:\DevEnv\zhc\分发\skillhub`
- 结论：**通过**（48 项 / FAIL 0）

| 包 | 项 | 结果 | 检查内容 | 说明 |
|---|---|---|---|---|
| laomeng-zhc | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc | A7 | PASS | 必需文件齐全 | 17 文件 |
| laomeng-zhc | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.24 / SKILL=1.0.24 |
| laomeng-zhc | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc | A2 | PASS | 正文包内路径引用可解析 | 13 条引用全解析（跨包豁免 1 条） |
| laomeng-zhc | A3 | PASS | 计数口径与基线一致 | 一致 |
| laomeng-zhc | A4 | PASS | 是否含内核的声明与实际一致 | 含内核 |
| laomeng-zhc | A8 | PASS | 内核指纹自洽 | 190000 B / 9822E53484CE |
| laomeng-zhc | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 3 个待改名 |
| laomeng-zhc | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc | A12 | PASS | 文件类型受控（白名单） | 7 类已登记 |
| laomeng-zhc-agent | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-agent | A7 | PASS | 必需文件齐全 | 21 文件 |
| laomeng-zhc-agent | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.24 / SKILL=1.0.24 |
| laomeng-zhc-agent | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-agent | A2 | PASS | 正文包内路径引用可解析 | 16 条引用全解析 |
| laomeng-zhc-agent | A3 | PASS | 计数口径与基线一致 | 一致 |
| laomeng-zhc-agent | A4 | PASS | 是否含内核的声明与实际一致 | 含内核 |
| laomeng-zhc-agent | A8 | PASS | 内核指纹自洽 | 190000 B / 9822E53484CE |
| laomeng-zhc-agent | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 3 个待改名 |
| laomeng-zhc-agent | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-agent | A12 | PASS | 文件类型受控（白名单） | 7 类已登记 |
| laomeng-zhc-kb | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-kb | A7 | PASS | 必需文件齐全 | 9 文件 |
| laomeng-zhc-kb | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.24 / SKILL=1.0.24 |
| laomeng-zhc-kb | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-kb | A2 | PASS | 正文包内路径引用可解析 | 5 条引用全解析 |
| laomeng-zhc-kb | A3 | PASS | 计数口径与基线一致 | 一致 |
| laomeng-zhc-kb | A4 | PASS | 是否含内核的声明与实际一致 | 不含内核（声明一致） |
| laomeng-zhc-kb | A8 | PASS | 内核指纹自洽 | 本包不含内核，跳过 |
| laomeng-zhc-kb | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 无 |
| laomeng-zhc-kb | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-kb | A12 | PASS | 文件类型受控（白名单） | 3 类已登记 |
| laomeng-zhc-tutorial | P0 | PASS | 真源目录存在 |  |
| laomeng-zhc-tutorial | A7 | PASS | 必需文件齐全 | 21 文件 |
| laomeng-zhc-tutorial | A1 | PASS | README 版本 == SKILL frontmatter | README=1.0.24 / SKILL=1.0.24 |
| laomeng-zhc-tutorial | A5 | PASS | 示例命令无注释污染 | clean |
| laomeng-zhc-tutorial | A2 | PASS | 正文包内路径引用可解析 | 19 条引用全解析 |
| laomeng-zhc-tutorial | A3 | PASS | 计数口径与基线一致 | 一致 |
| laomeng-zhc-tutorial | A4 | PASS | 是否含内核的声明与实际一致 | 不含内核（声明一致） |
| laomeng-zhc-tutorial | A8 | PASS | 内核指纹自洽 | 本包不含内核，跳过 |
| laomeng-zhc-tutorial | A9 | PASS | 源目录 .zc 原名（打包自动转 .zc.txt） | 7 个待改名 |
| laomeng-zhc-tutorial | A11 | PASS | 真源目录无编译产物残留 | 无残留 |
| laomeng-zhc-tutorial | A12 | PASS | 文件类型受控（白名单） | 4 类已登记 |
| - | A10 | PASS | 同源校验 references/快速参考.md | 4 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/错误码表_E_1.5.md | 4 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/契约_1.8_全量参考.md | 3 包 / 1 个不同内容 |
| - | A10 | PASS | 同源校验 references/桥报文协议.md | 1 包 / 1 个不同内容 |
