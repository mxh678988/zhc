# Tauri 2 桌面壳 · 三命令端到端验证 1.0

定稿时间：2026-11-12
工程：`桌面壳/`（`zhc-studio` 0.1.0）
上位口径：`方案\Tauri2_工具链口径_1.0.md`（第七节第 3 项「待做」即本文交付物）
性质：**只验证与修缺陷，不动内核、不动契约、不进冻结台账、不随分发包发布**

---

## 一、目的

`Tauri2_工具链口径_1.0.md` 第六节只验到"窗口能起 + 后端调用路径存在"，第七节第 3 项把
`zhc_run` / `zhc_check` / `zhc_env` 三条命令的端到端验证挂为待做，理由是"需人工或后续自动化"。
本文用**命令层自动化**把它闭环：不点 GUI，直接调用 `#[tauri::command]` 函数本体，
覆盖「壳 → `python -X utf8 zhc.py` → 中文回显」全链路，成功态与失败态都要过。

## 二、环境与可复现命令

工具链不在系统 PATH（口径第二节第 2 条），每次构建必须显式前置：

```powershell
$env:RUSTUP_HOME='D:\ZHC-toolchain\rust\rustup'
$env:CARGO_HOME='D:\ZHC-toolchain\rust\cargo'
$env:PATH='D:\ZHC-toolchain\rust\cargo\bin;' + $env:PATH
$env:CARGO_TARGET_DIR='<temp>\tauri_build'      # 中间产物隔离，不进 分发\
Set-Location '<...>\输出\zhc\桌面壳'
cargo build --locked
cargo test  --locked
```

实测版本：`rustc 1.99.1 (58cf8f9c3 2026-10-13)` / `cargo 1.99.1` / `stable-x86_64-pc-windows-msvc (default)`。
`Cargo.lock` 107820 字节 / SHA256 `8b86c1b8b60af564d012199f1462b266e8ca530e741c0ced2b245ab65150ae73`，**本轮未变**。

## 三、实测结果

| 项 | 命令 | 结果 |
|---|---|---|
| 构建 #1（改源码后） | `cargo build --locked` | EXIT=0，10.55 s，`Compiling zhc-studio` |
| 构建 #2（同源码紧接再跑） | `cargo build --locked` | EXIT=0，1.30 s，**0 个 Compiling** → 可复现判据恢复成立 |
| 测试 | `cargo test --locked` | EXIT=0，**4 passed / 0 failed**，7.11 s |
| 产物 | `temp\tauri_build\debug\zhc-studio.exe` | 12370944 字节 / SHA256 `1876c7c2fba029e0f3a7ed0b1bda0bb61fd16d5e4bc0aa2a65d0c9e4baecdc53` |
| GUI 冒烟（回归确认） | 启动 exe，读窗口标题后 `CloseMainWindow` | 进程存活、标题「老孟中文编程 · ZHC 控制台」、工作集 39.4 MB、正常退出、残留进程 0 |

## 四、三命令覆盖矩阵

| 用例 | 命令 | 输入 | 期望 | 实测 |
|---|---|---|---|---|
| t1 | `zhc_env` | — | `zhc` 指向真实 `zhc.py`，`shell` = 包版本 | ok（`ZHC_BIN` 绑定后路径可 `is_file()`） |
| t2 | `zhc_run` | `示例\你好.zc` | `ok=true`、`code=0`、stdout 回显「你好，老孟」 | ok |
| t3 | `zhc_run` | `设 甲 为 。` | `ok=false`、`code=1`、回显 `[E013]` 中文报错 | ok |
| t4 | `zhc_check` | 同 t2 / t3 | 诊断 JSON 两态：`"ok": true` / `"码": "E013"`，EXIT 0 / 1 | ok |

用例源码**直接读 `示例\你好.zc`**，不在测试里另写一份，避免"测试样本与仓库示例漂移"。
内核定位走 `CARGO_MANIFEST_DIR/../zhc.py`，不依赖系统 PATH 与用户环境变量。

## 五、本轮发现并修掉的三个缺陷

### 5.1 临时文件单键命名导致并发互踩（真 bug，最重）

- **现象**：首轮 4 个用例 2 passed / 2 failed，报
  `PermissionError: [WinError 32] 另一个程序正在使用此文件，进程无法访问。`
  且 t3（错误源码）竟返回"成功"。
- **根因**：`zhc_run` 用 `studio_<pid>.zc`、`zhc_check` 用 `studio_chk_<pid>.zc` 做文件名。
  同一进程内并发调用时 `pid` 相同 → 源码互相覆盖、`cl` 抢写同一个 `.exe` 产物，
  失败用例还读到了成功用例的编译结果。GUI 侧"连点运行"或"运行中再点诊断"同样会中招。
- **处置**：改为每次调用一个独立工作目录 `<base>/<tag>_<pid>_<纳秒>_<序号>`，
  源码固定写入 `main.zc`，**以该目录为 `cwd`** 调用内核，结束后整目录回收——
  `cl` 产生的 `.c` / `.exe` 一并消失，不再残留。目录可用 `ZHC_STUDIO_DIR` 覆盖。
- **复验**：4/4 通过，且两次调用互不影响。

### 5.2 `capabilities` 目录缺失 → 每次构建必重编译

- **现象**：同一源码连续两次 `cargo build --locked`，第二次仍 `Compiling zhc-studio`（46.01 s / 8.33 s）。
  这与口径第六节"二次跑零重编译"的记录矛盾判据。
- **根因**：`tauri-build` 在构建脚本输出里登记了
  `cargo:rerun-if-changed=<工程>\capabilities`，而工程内**并无该目录**。
  Cargo 规则是"登记的路径不存在 → 每次重跑 build script"（不是忽略），于是本包永远重编。
  证据：`temp\tauri_build\debug\build\zhc-studio-cc6dd2c5…\output` 中该行与
  `cargo:rerun-if-changed=…\tauri.conf.json` 并列存在。
- **处置**：新增 `桌面壳\capabilities\README.md` 占位（内含"勿删 + 删了会退回永久重编"说明），
  不写任何能力声明，权限面维持为空。
- **复验**：构建 #2 **0 个 Compiling**、1.30 s。

### 5.3 `build.rs` 未显式声明重跑条件

文档层面缺省值不明确，容易让人把 5.2 的锅归到 build.rs 头上。已在 `build.rs` 显式写
`rerun-if-changed`（`build.rs` / `tauri.conf.json` / `icons`），使重跑条件可读、可审。
**结论要写清**：5.2 的真正根因是缺失目录，不是缺这几行；本节为口径补强，非修复项。

## 六、诚实边界

1. **未覆盖 GUI 点击层**：本文验到"命令函数 → 内核 → 回显"的完整数据链路，但
   「界面上点按钮 → IPC → 命令」这一段仍只验到窗口与前端的加载（第三节 GUI 冒烟）。
   要覆盖需 UI 自动化驱动 WebView2，不在本轮范围。
   **〔2026-11-12 已覆盖，见第八节；原句保留为时点留痕〕**
2. **不主张二进制字节可复现**：沿用口径第六节的边界，dev profile 内嵌 debuginfo 与路径信息，
   本文只主张**依赖树可复现**（`Cargo.lock` 字节一致 + `--locked` 零重解析 + 零重编译）。
   本轮 exe SHA256 与前次不同属预期，不得当作缺陷。
3. **不进冻结台账**：`推理\冻结\清单.json` 只登记语言层与分发包版本，壳自有版本号与登记位置
   （口径第四节硬红线第 2 条），本文不写入台账。
4. **不随包发布**：`桌面壳/` 不进 `分发\laomeng-zhc-1.0.7.zip` / agent 包，避免改动已冻结发布件指纹。
5. **失败不占用语言错误码**：壳的构建/运行失败一律是本机问题，不映射进 38 个中文错误码。

## 七、回退

壳工程独立于内核，回退只动壳、不触内核：

- 撤销 5.1：`src\main.rs` 恢复为 pid 单键命名（不推荐，会复现 WinError 32）。
- 撤销 5.2：删除 `桌面壳\capabilities\`（构建仍成功，代价是退回"每次都重编"）。
- 整目录重来：删 `temp\tauri_build`（约 2 GB）+ `D:\ZHC-toolchain\rust\cargo\registry` 缓存，重新 `cargo build --locked`。

## 八、GUI 点击层验证与 release 验真（2026-11-12 追加）

### 8.1 结论

**第六节第 1 条边界已消除**：GUI 点击层（界面上点按钮 → IPC → 命令 → 内核 → 回显）已端到端跑通，且是在 **release 产物**上跑通的。

### 8.2 release 验真

| 项 | 结果 |
| --- | --- |
| `cargo build --release --locked` | 三次均 `EXIT=0`：首次 4m46s（全量）、二次 1.28s / `Compiling` 0、改前端后 2m27s / `Compiling` 1 |
| 产物 | `zhc-studio.exe` 5,882,880 B；`zhc_studio.pdb` 2,822,144 B |
| SHA256 | `DB685F13A03575F79ACA69D0C63FC678958E5440118193C7B7F24918F020A44F`（改前端示例后重建） |
| 前次指纹 | `786C3004…394B0A`（示例修正前）；两次 SIZE 相同属巧合，指纹不同是前端资源内嵌所致的预期差异 |
| `cargo test --release --locked` | 4 passed / 0 failed / 7.57s，与 debug 一致 |
| release GUI 冒烟 | 标题「老孟中文编程 · ZHC 控制台」、工作集 35.8 MB（debug 39.4 MB）、关闭后无残留 |

### 8.3 GUI 点击层方法（可复现）

用 UI Automation 驱动 WebView2（`temp\tauri_build\uia_gui_e2e.ps1`）：启动前设 `ZHC_BIN` / `ZHC_STUDIO_DIR`，按 `ProcessId` 取主窗口，按 `AutomationId` 取控件，`InvokePattern.Invoke()` 点击，`ValuePattern` 读编辑器内容，遍历 `ControlType.Text` 读回显。

**关键发现**：WebView2 页面无障碍树**完整暴露**——26 个元素，`btnSample` / `btnRun` / `btnCheck` / `btnClear` 四个按钮均带 `InvokePattern`，`code` 文本框带 `ValuePattern`。**此前「WebView2 无法 UIA 驱动」的判断是错的**，GUI 自动化对 Tauri 2 + WebView2 可行。

### 8.4 实测链路与结果

| 步骤 | 动作 | 观测 |
| --- | --- | --- |
| 1 | 启动 | 标题「老孟中文编程 · ZHC 控制台」；页脚 `zhc.py：<绝对路径>`、`python：python` |
| 2 | 点 `btnSample` | 编辑器被写入示例，长度 95 字符，首行「定义 甲 为 整数 1」 |
| 3 | 点 `btnRun` | 状态「完成」；回显 `[编译成功] …\main.exe` + `1 到 100 之和：5050` + `[退出码 0]` |
| 4 | 点 `btnCheck` | 状态「完成」；回显 `{"ok": true, …}` + `[退出码 0]` |
| 5 | 关窗 | 存活 `False`；残留进程 0 |

### 8.5 本轮修掉的壳侧缺陷：内置示例自身编不过

`ui/index.html` 的 `SAMPLE` 原为 `定义 甲 为 1` / `当 甲 小于等于 100` / `总和 变为 总和 加 甲` / `甲 变为 甲 加 1` / `显示 总和`。四处写法在现契约下**全部不成立**（缺类型、缺「则」、无 `变为`、无 `显示`），首次点击「编译并运行」必报 `E205`——**开箱体验是坏的**，而此前只验命令层，未点过按钮，故一直没暴露。

已改为契约合法写法：

```
定义 甲 为 整数 1
定义 总和 为 整数 0
当 甲 <= 100 则
    设 总和 为 总和 + 甲
    设 甲 为 甲 + 1
结束
输出 "1 到 100 之和：", 总和
```

实测输出 `5050`。因前端资源内嵌进 exe，**必须重建方可生效**，指纹随之变化（8.2）。

### 8.6 顺带撞出的内核侧缺陷（壳不修，只登记）

1. **`循环 i 从 a 到 b` 编译通过但只跑一轮**。生成 C 为 `int64_t _b = 1LL, _e = 5LL, _s = ('1LL', 'int');`：步长缺省时被生成为**逗号表达式**，取值落到多字符常量 `'int'`（6909556），首轮后 `v1 += _s` 即越界退出。`循环 甲 从 1 到 5` 只输出 `1` 可复现。契约 `①语法集.语句形态` 公开的该形态实质不可用。
2. **`定义 x 为 类型 [=初值]` 与实现不符**：`定义 总和 为 整数 = 0` 报 `E203 表达式处出现意外的 '='`，初值须不带等号。

两条**不属壳的修复权**（壳红线：不碰内核、不占语言错误码），壳侧已绕开（示例改用 `当 … 则`）。列为内核侧待办。

### 8.7 打包与签名口径

1. **不引入 `tauri-cli`、不做安装包**：`bundle.active=false`，装 `tauri-cli` 只多一条构建链并引入 Node 依赖，不改变交付形态；壳的交付形态就是单 exe。
2. **不做 Authenticode 签名**：本机无代码签名证书，且壳不对外分发，签名只在对外分发（SmartScreen）场景才有意义。当前以 **SHA256 指纹登记 + 发布件清单**（8.2）替代。证书类型、签名时机、指纹登记位置列为**分发前置条件**，另案处理；届时须接受「签名后二进制不可复现」，不再主张字节可复现。

### 8.8 边界（不变）

壳不进台账、不进分发包；本节不改变 1.0.7 发布终态，清单指纹仍为 `5542AB22…`。

- **回退**：`ui/index.html` 的 `SAMPLE` 可逐字还原；GUI 自动化脚本在 `temp`，删除无副作用；release 产物重删重建即可。

### 8.9 内核缺陷修复后复验：壳源码零改动、链路仍贯通（2026-11-12 追加）

**前提**：8.6 登记的两条内核缺陷已在 `output\zhc\zhc.py` 修复（根因、修复点、27 项验证矩阵见 `分发\说明.md` 17.14）。本节只回答一个问题：**内核变了，壳要不要跟着改**。

**结论：不需要。壳源码 `src\main.rs` / `ui\index.html` / `tauri.conf.json` 一行未动，全部验证通过。**

1. **壳测试复跑**：`cargo test --release --locked` 4 passed / 0 failed / 7.40s——四条用例（`zhc_env` 定位内核、`zhc_run` 中文输出透传、语法错误中文错误码透传、`zhc_check` 两态）全部落在新内核上通过。该次 `cargo test` 只重编 test harness（`deps\zhc_studio-78de72087d394439.exe`），**未覆盖发布产物**：`zhc-studio.exe` 仍为 5,882,880 B、`SHA256=DB685F13A03575F79ACA69D0C63FC678958E5440118193C7B7F24918F020A44F`，与 8.2 一致。
2. **GUI 点击层复跑**（UIA 驱动，release 产物）：载入示例（95 字符，首行 `定义 甲 为 整数 1`）→ 编译并运行 → `[编译成功]` + `1 到 100 之和：5050` + `[退出码 0]` + 状态「完成」→ 诊断 → `{"ok": true, "消息": "", …}` + `[退出码 0]` → 关窗后存活 `False`、残留进程 0。与 8.4 逐项一致。

**方法论收获**：壳与内核是两条独立演进线。壳经 `zhc_run` / `zhc_check` / `zhc_env` 三个命令只消费内核的**外部契约**（进程调用、stdout 透传、诊断 JSON），所以内核内部修 bug 不传导到壳，壳也不因内核升版而需要重打包——这是三命令边界设计的实际收益。**唯一例外**是内核契约发生破坏性变更（语法形态、JSON 字段改名）时，壳的文案与错误码映射需同步，届时按 8.5 的同类流程处理。

**边界**：本节为复验记录，不新增交付件，不改变 1.0.7 发布终态与壳的指纹登记口径（8.7、8.8 不变）。
