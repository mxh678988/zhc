# Mxh_ 命名规则实施 1.3 收尾报告

- 生成时间：2026-11-11
- 口径：命名规则 Mxh_ 1.0（模式 sub = `Mxh_<子域码>_<原名>`）
- 分层真源：`方案\分层清单_K-R-G_1.0.json`（K-R-G 1.0，有效代码行口径）
- 源头基线：`zhc.py` 154617 字节，SHA256 `471F11D53855164D621EA7FAC6E798511C3E27F63AEB78025B39BF820EA64CB5`

## 一、结论

1.3 工具（`方案\工具\命名_Mxh_前缀_1.3.py`）已补全并跑通 dry-run 与 `--apply`，产出实做副本与映射表，**行为与原版逐字节一致，无违规残留**。zhc.py 本体未做任何修改。

## 二、1.3 相对 1.2 的修复

1.2 已修掉「类内成员被误改名」（`skip_def`），但仍存在一处越界：`Compiler.cast` 内的局部变量 `_列 = _a.col if _a is not None else 0`（本是一个整数列号）会被连带改成 `Mxh_K4_列`，形成语义污染。

1.3 新增局部名保护 `local_scopes` / `_in_local`，并守住两条边界：

| 边界 | 处理 | 理由 |
|---|---|---|
| 只取本层名字 | 进入嵌套 `def`/`class`/`lambda` 时只记其名字，不深入 body | 否则内层局部名会误算进外层作用域，造成跨作用域错误保护 |
| 扣除 `global` / `nonlocal` | 被 `global` 声明的名字不视为局部 | `Lexer.__init__` 的 `global _定位锚,_语句锚`、`peek` 的 `global _定位锚`、`parse_stmt` 的 `global _语句锚` 在函数内仍是模块级变量，必须照常改名；漏改会导致模块级已改名而 global 语句与赋值仍用旧名 → NameError |

初版实现（未扣除 global）的实测后果：替换点被压到 109、局部跳过 13 处，其中 8 处属 global 声明 —— 会直接炸运行时。修正后回到 117 / 5，与预期吻合。

## 三、实做数据

| 指标 | 数值 |
|---|---|
| 参与改名符号 | 24 个（K 13 / R 11） |
| 实际替换点 | 117 处 |
| 跳过：属性访问（`self._列` 等） | 5 处 |
| 跳过：类内成员定义（`Lexer._列`） | 1 处 |
| 跳过：函数内同名的真局部变量（`cast` 内 `_列`） | 5 处 |
| 违规残留 | 0 处 |

按子域替换点：K0 2 / K1 9 / K2 2 / K4 80 / R1 2 / R2 2 / R3 15 / R4 5 = 117。

24 个新名全部落地且有模块级定义点（24/24）：

K1 `Mxh_K1_Token` `Mxh_K1_Lexer` `Mxh_K1_is_word_char`；K2 `Mxh_K2_FuncSig`；K0 `Mxh_K0_Compiler`；
K4 `Mxh_K4_编译错误` `Mxh_K4_锚` `Mxh_K4_定位` `Mxh_K4_列` `Mxh_K4_码模式` `Mxh_K4_行模式` `Mxh_K4_定位锚` `Mxh_K4_语句锚`；
R1 `Mxh_R1_RUNTIME`；R2 `Mxh_R2_WASM_SHIM`；
R3 `Mxh_R3_c_str` `Mxh_R3_c_string` `Mxh_R3_find_vcvars` `Mxh_R3_build` `Mxh_R3_find_wasi_sdk` `Mxh_R3_find_wasmtime` `Mxh_R3_build_wasm`；
R4 `Mxh_R4_杀进程树` `Mxh_R4_限时运行`。

## 四、验证结果

| 项目 | 结果 |
|---|---|
| 副本 py_compile | 通过 |
| `Mxh_` 前缀标识符 | 24 个（无 `Mxh_Mxh_` 双前缀、无 `Mxh_ZHC_` 叠加） |
| 顶层 def / class | 原 61/5 → 新 61/5（合计 66 → 66） |
| `Lexer` 类内 `def _列(self)` | 保留，`self._列(` 引用 5 处保留 |
| 模块级 `def Mxh_K4_列(` | 存在，`def _列(` 无残留 |
| `cast` 内局部 `_列` | 保留未改名 |
| `global` 语句 | 已随模块级改名（`global Mxh_K4_定位锚,Mxh_K4_语句锚`） |
| `--api` 手册 | 逐字节一致（56 行 / 56 行） |
| `--emit-c` 逐字节比对 | 120 例，一致 120 / 不一致 0（副本置于同目录，消除桥路径伪差异，无需剔除位置相关行） |
| `--诊断` 逐字节比对 | 120 例，一致 120 / 不一致 0 |
| 旧名残留精确审计（tokenize 口径） | 属性访问 5 + 类内成员 1 + 局部 5 = 11 处，全部合法；违规 0 |

对比口径说明：1.2 时的 emit-c 比对为 65 例、需剔除 `ZHC_BRIDGE_HOME_BURN` 位置相关行；本次把副本放到与 `zhc.py` 同目录执行，位置差异消失，样本量提到 120 例，`emit-c` 与 `--诊断` 均逐字节零差异。

## 五、产物

| 文件 | 说明 |
|---|---|
| `方案\工具\命名_Mxh_前缀_1.3.py` | 实施工具（final） |
| `方案\zhc_Mxh13.py` | 实做副本，155378 字节，SHA256 `95437E2CBEB2D00375C1AE068751DEDC8B46C575B3EF2164E7959890D67651B8` |
| `方案\命名映射_Mxh_1.0.json` | 映射表（规则 / 模式 / 源指纹 / 映射 / 替换点数 / 逐符号 / 按子域） |
| `方案\验证证据_Mxh_1.3_行为比对.log` | 结构与行为比对原始输出 |
| `方案\验证证据_Mxh_1.3_残留审计.log` | 旧名残留审计原始输出 |
| `temp\zhc_Mxh13.py`、`temp\命名映射_Mxh_1.0.json` | 工作副本与工作映射 |

## 六、待决策（不擅自执行）

1. **是否切换本体**：用 `方案\zhc_Mxh13.py` 覆盖 `zhc.py`。属覆盖类操作，需明确授权；建议先备份为 `zhc.py.bak_before_Mxh13`。
2. **副本同步面**：全库共 3 份同内容 zhc.py —— 本体、`分发\skill\laomeng-zhc\scripts\zhc.py`、`分发\skill\laomeng-zhc-agent\scripts\zhc.py`（均为 154617 字节、同 SHA）。三份需同步切换，否则分发侧与本体符号面分叉。
3. **LSP 代码引用面**：`分发\skill\laomeng-zhc-agent\scripts\zhc_lsp.py` 直接引用 `Lexer` / `Compiler` / `编译错误`，本体改名后此文件必须同步，否则 LSP 导入即崩。其余 `import zhc智能体` 的 9 个冒烟/回放/门禁脚本不直接依赖这 24 个符号，暂不受影响。
4. **契约与文档展示名**：`分发\**\references\契约_1.0.md`、`错误码表_E_1.0.md` 中出现的 `Token` / `Lexer` / `Compiler` / `FuncSig` / `编译错误` 属对外契约展示名，按规则**不改**；若要让契约与本体重命名一致，需要单独走契约版本升级（如契约 1.1），不在本次范围。
5. **模式选择**：当前为 sub。plain 模式下符号名为 `Mxh_Token`、`Mxh_Compiler` 等（`ZHC_RUNTIME` 走 OVERRIDE 为 `Mxh_RUNTIME`），语义上弱化分层信号，但对外更短。若需要对外发布契约，建议保持 sub。
