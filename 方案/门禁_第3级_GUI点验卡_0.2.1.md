# 第 3 级门禁 · 第 2 条 · GUI 零命令行点验卡

- 对象：`编辑器\zhc-vscode\zhc-chinese-language-0.2.1.vsix`（482025 字节，324 条目）
- 目的：证明「写 → 报错 → 改 → 跑」在 VS Code 图形界面内全程可完成，**不打开任何终端**
- 内核闭环已 PASS（`方案\门禁数据\门禁_L3_写改跑闭环_1.0.json`，5 步；LSP didOpen/didChange 真实驱动）
- 本卡只覆盖脚本无法替代的 GUI 层，**五步全过才可立 `ZHC-LSP-1.0` 冻结条目**

---

## 第 0 步 · 装扩展

VS Code 里 `Ctrl+Shift+X` → 右上 `…` → **从 VSIX 安装** → 选 `编辑器\zhc-vscode\zhc-chinese-language-0.2.1.vsix`。

装完确认：扩展列表出现 **ZHC 中文编程语言**，版本 `0.2.1`。

> 若列表里还留着旧的 0.2.0，先卸载再装，避免两份 LSP 抢端口/抢诊断。

## 第 1 步 · 配两项路径

`Ctrl+,` → 搜 `zhc` → 填两项（其余 `ollamaModel` / `ollamaEndpoint` / `lspPath` 不动）：

| 配置项 | 填 |
|---|---|
| `zhc.pythonPath` | `E:\Program Files\Tencent\Marvis\MarvisAgent\1.60.3400.795\runtime\python311\python.exe` |
| `zhc.compilerPath` | `C:\Users\15266\AppData\Roaming\Tencent\Marvis\User\oAN1i2Rl9l9-Oz2ndrGkoT6RNZhw\workspace\conv_218a0423cfa14b1eb65ee3c1af82487f\output\zhc` |

也可直接在用户 `settings.json` 追加（**别覆盖原有内容**）：

```json
  "zhc.pythonPath": "E:\\Program Files\\Tencent\\Marvis\\MarvisAgent\\1.60.3400.795\\runtime\\python311\\python.exe",
  "zhc.compilerPath": "C:\\Users\\15266\\AppData\\Roaming\\Tencent\\Marvis\\User\\oAN1i2Rl9l9-Oz2ndrGkoT6RNZhw\\workspace\\conv_218a0423cfa14b1eb65ee3c1af82487f\\output\\zhc",
```

配完执行一次 `Ctrl+Shift+P` → `ZHC：重启语言服务（诊断/补全）`，让 LSP 用新路径起。

## 第 2 步 · 打开点验文件

`文件` → `打开文件夹` → 选 `...\output\zhc`，再打开根目录里的 **`点验_写改跑.zc`**（已预置为错版，第 4 行 `输出 合计` 前缺 `结束`）。

状态栏右下角语言应显示 **ZHC**（不是 Plain Text）。若显示 Plain Text，说明扩展没接管 `.zc`，停在这里先排查装包。

## 第 3 步 · 看红标（写 → 报错）

预期：

- 第 4 行 `输出 合计` 行末出现**红色波浪线**
- `问题` 面板（`Ctrl+Shift+M`）出现 1 条：级别 **错误**、来源 `zhc`、代码 **E201**，消息为
  `[E201] 第 5 行附近：文件在块结束前到达末尾，缺少「结束」：每个 如果／...`
- 悬停红标能看到的原始行列是 **第 5 行**

> **位置看似不符属于正常**：E201 的锚点在文件末尾（第 5 行，空行无字符），LSP 协议要求 range 必须落在行内，因此展示位置被夹到第 4 行末，原始行列由诊断 `data.行/列` 保留（门禁账本里记作「range 裁切 1」）。这不是缺陷，判据已把它单列为一维。

❌ 若无红标：`Ctrl+Shift+P` → `ZHC：重启语言服务`，仍无则看 `输出` 面板选 `ZHC` 通道报错。

## 第 4 步 · 补上「结束」（改 → 红标消失）

在 `输出 合计` 上一行（或把 `循环` 块闭合）加：

```
结束
```

改完正确形态：

```
定义 合计 为 整数 0
循环 序 从 1 到 3 步 1
    设 合计 为 合计 + 序
结束
输出 合计
```

预期：红标**立即消失**，`问题` 面板该条清空，无残留错误。

## 第 5 步 · Ctrl+Alt+R（跑）

光标停在该文件内，按 **`Ctrl+Alt+R`**（命令 `ZHC：编译并运行`）。

预期在 `输出` 面板的 **ZHC** 通道看到：

```
[编译成功] ...\点验_写改跑.exe
6
```

`6` = 1+2+3，与内核账本第 5 步一致。全程未打开终端即完成闭环。

---

## 判定表（照此勾）

| # | 动作 | 预期 | 结果 |
|---|---|---|---|
| 0 | 装 0.2.1 | 扩展列表出现 0.2.1，旧 0.2.0 已卸 | ☐ |
| 1 | 配两项路径 + 重启语言服务 | 无报错弹窗 | ☐ |
| 2 | 打开 `点验_写改跑.zc` | 状态栏显示 ZHC | ☐ |
| 3 | 不改动看诊断 | 第 4 行红标 + E201 + 消息含「第 5 行附近」 | ☐ |
| 4 | 补 `结束` | 红标消失、问题面板清空 | ☐ |
| 5 | `Ctrl+Alt+R` | 输出面板 `[编译成功]` + `6` | ☐ |

**五步任一不通过 → 第 3 级门禁不成立，不得立 `ZHC-LSP-1.0`。** 记录实际现象（截图/消息原文）回填到本卡末尾，再定位是扩展、路径配置还是 LSP 启动问题。

## 回填区

- 实际结果：
- 异常现象（若有）：
- 点验时刻：
