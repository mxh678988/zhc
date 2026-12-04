# 第 3 级门禁 · 第 2 条 · GUI 点验前置复核（0.2.2）

- 复核时刻：2026-11-09（本机时间）
- 复核对象：`laomeng.zhc-chinese-language@0.2.2` 与本机 VS Code 实际运行实例
- 结论：**自动化侧链路全部有效，唯一阻塞为「窗口内未执行重启语言服务」这一人工动作**

---

## 1. 配置链路是否真的生效（关键复核）

`src\extension.js` 的 `resolveLspServer()` 实现为：

```js
const cfg = getConfig().get("lspPath") || "";
if (cfg && fs.existsSync(cfg)) return cfg;
```

判据要点：Node 的 `fs.existsSync` **不展开环境变量**，若 `zhc.lspPath` 写成 `%USERPROFILE%\...` 将静默失效并回退到候选查找。

实测 `%APPDATA%\Code\User\settings.json` 中的值已是**纯绝对路径**：

```json
"zhc.lspPath": "C:\\Users\\15266\\.vscode\\extensions\\laomeng.zhc-chinese-language-0.2.2\\zhc-lsp\\zhc_lsp.py"
```

| 核验项 | 结果 |
|---|---|
| 该绝对路径 `Test-Path -LiteralPath` | True（存在） |
| 带 `%USERPROFILE%` 原样字面量是否存在 | False（证实变量写法会失效） |
| 该文件 SHA256 | `fb9bee7c9ec2c67c4a57b3413777e63bd2f9629f87f999ad0db372b0149561af`（= 包内 = 源副本，三方一致） |

**判决**：配置面有效，`resolveLspServer()` 首次命中即为 0.2.2 发布包内服务端，不会走到候选查找。

## 2. 重启命令能否重新读取配置（关键复核）

`activate()` 中 `zhc.restartLsp` 实现：

```js
if (lspClient) { try { await lspClient.stop(); } catch(_){} lspClient = null; }
const ok = await startLsp(context);
vscode.window.showInformationMessage(ok ? "ZHC 语言服务已重启" : "语言服务未启动，当前为内置轻量补全");
```

- 先 `stop()` 再 `startLsp()`，`startLsp` 内部重新调用 `resolveLspServer()` 与 `getConfig()`，**不存在路径缓存**，改配置后重启即生效
- 命令注册表（包内 `package.json`）齐全，5 条命令：`zhc.build` / `zhc.run` / `zhc.emitC` / `zhc.aiGenerate` / `zhc.restartLsp`
- 语言扩展点正确：`contributes.languages` → `id=zhc, extensions=.zc`，`.zc` 文件必被接管（第 2 步状态栏显示 ZHC 的静态依据）
- 弹窗文案即第 1 步的人工确认锚点：「ZHC 语言服务已重启」/「语言服务未启动，当前为内置轻量补全」

**判决**：重启链路无缺陷，执行后必然加载 0.2.2 包内实例。

## 3. 当前运行实例实况（证明尚未重启）

| PID | PPID | 实际服务端路径 | 判定 |
|---|---|---|---|
| 12928 | 12748 | `...\.vscode\extensions\laomeng.zhc-chinese-language-0.2.1\zhc-lsp\zhc_lsp.py` | 0.2.1 目录（已标 obsolete），serverInfo 仍 0.2.0 |
| 38380 | 34208 | `...\output\zhc\编辑器\zhc-lsp\zhc_lsp.py` | 源目录副本（非发布包） |

- 两个实例的启动时刻分别为 3:34:36 与 3:36:59，均早于/无关于本次 `zhc.lspPath` 生效后的重启动作
- 目标实例（0.2.2 包内路径）**当前不存在** → 证实窗口内尚未执行「ZHC：重启语言服务」

**判据（重启后自动核验）**：出现新 `python.exe` 进程，命令行含
`\.vscode\extensions\laomeng.zhc-chinese-language-0.2.2\zhc-lsp\zhc_lsp.py`，即为发布包自证通过。

## 4. 点验样本现状

| 项 | 值 |
|---|---|
| 路径 | `output\zhc\点验_写改跑.zc` |
| 大小 / 修改时刻 | 102 字节 / 2026-11-09 1:20:49 |
| 形态 | **仍是错版**（第 4 行 `输出 合计` 前缺「结束」） |

**判决**：样本未被改动，第 3 步红标复现条件仍成立（若先做第 4 步再回头做第 3 步，需删掉「结束」那一行回到错版）。

## 5. 窗口实况

- 主窗口 PID 17768，标题 `点验_写改跑.zc - zhc - Visual Studio Code [管理员]`，启动 2026-11-09 3:34:36
- 目标文件已在编辑器内 → **第 2 步「打开文件夹 + 打开 .zc」实际已完成**，只剩状态栏语言确认

---

## 5.5 用户重启后实测：查出并修正一处真实缺陷 D1

用户于 9:56 执行「ZHC：重启语言服务」，实测结果分两半：

**扩展侧（通过）**

| 项 | 实测值 |
|---|---|
| 存活 LSP 实例 | 仅 1 个：PID 8188，起始 9:56:47 |
| 进程链 | 8188 ← 34208（Code.exe 扩展宿主）← 17768（点验窗口）✅ 确系该窗口启动 |
| 实际服务端路径 | `\.vscode\extensions\laomeng.zhc-chinese-language-0.2.2\zhc-lsp\zhc_lsp.py` ✅ 发布包内，非源副本 |
| 该文件 SHA256 | `fb9bee7c…9561af` ✅ 与包内、源副本三方一致 |
| 旧实例 | 12928（0.2.1 目录）、38380（源目录副本）均已消失 ✅ |
| 编译器频道日志 | `ZHC 语言服务已启动：C:\Users\15266\.vscode\extensions\laomeng.zhc-chinese-language-0.2.2\zhc-lsp\zhc_lsp.py` ✅ |
| 运行期 `serverInfo.version` | `0.2.2` ✅ 版本自证成立（0.2.1 的缺陷已修复） |

**服务端侧（失败 → 已定位根因）**

`8-ZHC 语言服务.log`（9:55:13，148 字节）报：

```
[Warn - 09:55:13] 未找到 zhc.py，诊断暂不可用。请在工作区放置 zhc/zhc.py，或设置 zhc.compilerPath / 环境变量 ZHC_HOME。
```

根因在扩展代码，与本次打包无关，属**存量的真实发布缺陷（记 D1）**：

```js
// resolveCompiler()：只判存在，不判是文件还是目录
const cfg = getConfig().get("compilerPath") || "";
if (cfg && fs.existsSync(cfg)) return cfg;      // 目录也会直接返回

// startLsp()：对返回值无条件取 dirname
const compilerPath = resolveCompiler();
if (compilerPath) env.ZHC_HOME = path.dirname(compilerPath);
initializationOptions: compilerPath ? { zhcPath: path.dirname(compilerPath) } : {}
```

原先 `zhc.compilerPath` 填的是**目录** `…\output\zhc`，于是 `path.dirname()` 退到上一级 `…\output`，
而 `zhc.py` 实际在 `…\output\zhc` 下 → 服务端拿到的 `ZHC_HOME` 指向空的父目录 → 报 Warn、诊断全废。
实测复算：`dirname(…\output\zhc)` = `…\output`，该目录下 `zhc.py` = False，与此前现象完全吻合。

**处置：先做配置面修正（不动包、不动版本）**

`%APPDATA%\Code\User\settings.json` 的 `zhc.compilerPath` 由目录改指文件（备份 `settings.json.bak_20261109_0958`，1379 字节）：

```json
"zhc.compilerPath": "C:\\Users\\15266\\AppData\\Roaming\\Tencent\\Marvis\\User\\oAN1i2Rl9l9-Oz2ndrGkoT6RNZhw\\workspace\\conv_218a0423cfa14b1eb65ee3c1af82487f\\output\\zhc\\zhc.py"
```

JSON 复校合法；复算 `dirname(新值)` = `…\output\zhc`，该目录下 `zhc.py` = True。

**修正后实测（直连包内服务端，ZHC_HOME/zhcPath 均按修正值传入）**

```
serverInfo = {'name': 'zhc-lsp', 'version': '0.2.2'}
window/logMessage: zhc 语言服务已就绪，编译器：…\output\zhc
诊断条数 = 1
  code=E201 severity=1 source=zhc range={start:{line:3,character:0}, end:{line:3,character:5}}
  data={"码":"E201","行":5,"列":1,"期望":"结束","实际":"文件末尾","类别":"源码","裁切":true}
```

即：**服务端行为与点验卡第 3 步预期逐项一致**（E201、错误级、来源 zhc、第 4 行 range、原始第 5 行锚点、裁切标记 true）。剩余仅为 GUI 渲染观察。

**D1 待办（记入 0.2.3，不在本轮冻结前改包）**

- `resolveCompiler()` 未区分文件/目录，建议目录时直接返回该目录、文件时返回其父目录；
  或 `startLsp()` 取父目录前先判 `fs.statSync(cfg).isDirectory()`
- 该缺陷不属于 0.2.2 引入（0.2.1 同源），但会让任何「把 compilerPath 填成目录」的用户失去诊断，
  属发布质量项，须在下一版修掉并回归
- 在新版本发布前，`zhc.compilerPath` 一律填 `zhc.py` 文件全路径，不要填目录

---

## 5.6 第二次重启（10:02:56）复测：D1 修正确认生效

| 项 | 09:56 那次 | 10:02:56 这次 |
|---|---|---|
| LSP 实例 | 8188 | 40744（来源仍为 0.2.2 包内） |
| `ZHC 语言服务` 频道日志 | `10-…log` 148B，含 `[Warn] 未找到 zhc.py` | `11-…log` / `12-…log` **均 0 字节** |
| 判定 | 诊断不可用 | **Warn 消失 = 编译器定位成功，诊断可用** |

`1-ZHC 编译器.log` 增至 544B（多一条「已启动：…0.2.2\zhc-lsp\zhc_lsp.py」），四次启动记录全部指向 0.2.2 包内，无一次回落源副本或 0.2.1 目录。

**结论：D1 的配置面修正确认生效，`ZHC_HOME` / `zhcPath` 已正确指向 `…\output\zhc`。**

## 5.7 附带排查：窗口内 `Error: Language model unavailable`（与 ZHC 无关）

10:03:22 用户界面出现该提示，经查 `exthost.log` 定位为：

```
2026-11-09 10:03:22.681 [error] Error: Language model unavailable
  at r.getModelForRequest (…/extensionHostProcess.js)
  at async r.$invokeAgent (…) {"id":"GitHub.copilot-chat", …}
```

- 抛出方是 **GitHub Copilot Chat**（`GitHub.copilot-chat`）的 `$invokeAgent` → `getModelForRequest`，本机无可用 Copilot 模型（未登录/无订阅/提供方不可达）
- 时间点上 10:03:18 还有 `ms-python.vscode-pylance` 的 `onMcpCollection:pylanceMcp` 激活，属正常活动
- **ZHC 扩展不使用 VS Code 语言模型 API**：`doAiGenerate` 走 `ollamaGenerate()`，直连 `http://127.0.0.1:11434/api/generate`，模型默认 `qwen2.5:3b`
- 本机 Ollama 实测正常：进程在跑、11434 监听、`qwen2.5:3b`（1.8GB）在位

**结论：该报错属 Copilot 侧，不影响 ZHC 点验，也不影响「用大模型生成代码」。**

---

## 6. 剩余人工动作（按顺序，约 30 秒）

1. **再按一次** `Ctrl+Shift+P` → `重启语言服务` → 回车（`compilerPath` 已改指 `zhc.py` 文件，必须重启才生效，env 只在启动时传入）
   - 期望弹窗：「ZHC 语言服务已重启」；**若是「语言服务未启动…」立即停手回报**
   - 期望 `输出` 面板 `ZHC 语言服务` 通道出现：`zhc 语言服务已就绪，编译器：…\output\zhc`
   - **若仍是 `未找到 zhc.py，诊断暂不可用` → 停手回报**，说明修正未生效，需回查 settings 是否被 VS Code 覆盖写回
2. 看右下角状态栏语言是否为 `ZHC`；若不改，`Ctrl+Shift+M` 看问题面板是否有 E201
3. 回到编辑器，不改任何字符，观察第 4 行 `输出 合计` 行末是否有红波浪线
4. 在 `输出 合计` 上一行插入一行 `结束`，保存 → 红标应消失、问题面板清空
5. 光标停文件内按 `Ctrl+Alt+R` → `输出` 面板 ZHC 通道应出现 `[编译成功] …点验_写改跑.exe` 与 `6`

第 1 步完成后回报一句「重启了」，可由 Agent 自动采证（进程路径 + 服务端自报版本），无需截图。
