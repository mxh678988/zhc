# Tauri 2 桌面壳 · 工具链获取与可复现校验口径 1.0

定稿时间：2026-11-11
适用范围：ZHC 生态 Tauri 2 桌面壳（`桌面壳/` 工程）的构建环境，**不适用于**语言内核 `zhc.py` 的 wasm/x86 双目标门禁（那是 `D:\ZHC-toolchain` 下 wasi-sdk + wasmtime 的口径，见 `门禁_4.3` 报告）。

---

## 一、环境就绪度实测（本机）

| 项 | 要求 | 实测 | 结论 |
|---|---|---|---|
| rustc / cargo | 需存在 | 安装前全缺失 | 已补（见第三节） |
| MSVC 编译器 | 需 `link.exe` | `14.44.35207` | 满足 |
| Windows SDK | 需 Lib/Include | `10.0.26100.0` | 满足 |
| vcvars64 | 便于显式激活 | `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat` | 存在 |
| WebView2 运行时 | Tauri 2 必需 | `158.0.4370.16` | 满足 |
| Node | 前端构建用 | `v26.3.1` | 满足 |
| 网络 | 拉 crate 与 rustup | `static.rust-lang.org` 200、`index.crates.io` 200、`rsproxy.cn` 200（索引可达）；清华 tuna 403 | 官方源实测更快，见第二节第 5 条 |

磁盘：C 剩 42.8 GB、D 剩 376.5 GB。工具链落 D 盘，与既有 `wasi-sdk` / `wasmtime` 同池。

---

## 二、获取口径（钉死，不允许"随最新"）

1. **安装位置固定**：`RUSTUP_HOME=D:\ZHC-toolchain\rust\rustup`、`CARGO_HOME=D:\ZHC-toolchain\rust\cargo`。
2. **不写系统 PATH**：安装时用 `--no-modify-path`。任何构建必须由脚本显式前置 `D:\ZHC-toolchain\rust\cargo\bin`，禁止依赖全局 PATH——否则换机、换会话即不可复现。
3. **工具链固定**：`stable-x86_64-pc-windows-msvc`，`--profile minimal`（只装 rustc/cargo/rust-std，不装 docs/clippy 之外的附加件）。
4. **获取器留档**：`rustup-init.exe` 必须保留在 `D:\ZHC-toolchain\dl\`，SHA256 入指纹库；重新获取时指纹不一致即中止，不静默覆盖。
5. **crate 源选择（实测反直觉，按实测走）**：本机 `static.crates.io` 单包下载 1.9 s 成功，`rsproxy.cn` 同一包 45 s 超时、且整轮构建因 `icu_collections` 卡死在 `transfer too slow`（已缓存 215 包后失败）。故**默认走官方源**，镜像仅作回退。`D:\ZHC-toolchain\rust\cargo\config.toml` 内已写入 `[net] retry=5`、`[http] timeout=180 / low-speed-limit=1 / multiplexing=false`，镜像替换段以注释形式保留，需要回退时取消注释即可。禁用已返回 403 的源，不做循环重试。

`config.toml` 现状（官方源）：

```toml
[net]
retry = 5

[http]
timeout = 180
low-speed-limit = 1
multiplexing = false

# [source.crates-io]
# replace-with = "rsproxy-sparse"
# [source.rsproxy-sparse]
# registry = "sparse+https://rsproxy.cn/index/"
```

已执行命令（可原样重放）：

```
set RUSTUP_HOME=D:\ZHC-toolchain\rust\rustup
set CARGO_HOME=D:\ZHC-toolchain\rust\cargo
rustup-init.exe -y --profile minimal --default-toolchain stable-x86_64-pc-windows-msvc --no-modify-path
```

---

## 三、可复现校验口径（三层，缺一层即判定"不可复现"）

### 第 1 层：工具链指纹

指纹文件：`D:\ZHC-toolchain\工具链指纹.json`（与既有 clang / wasm-ld / wasmtime 同库）。

**关键坑（已实测确认）**：`cargo\bin\` 下的 `rustc.exe`、`cargo.exe` 是 **rustup 的 hardlink 代理**（`Get-Item` 长度显示 0，读出的字节与 `rustup.exe` 完全相同）。因此：

- ❌ **禁止**用 `cargo\bin\rustc.exe` 的 SHA256 作为编译器版本指纹——它只反映 rustup 版本。
- ✅ 真实指纹三件套：
  1. `rustc -vV` 的 `commit-hash`：当前 `58cf8f9c35b355199727627d07ae34a4e2846d67`（release `1.99.1`，commit-date `2026-10-13`，host `x86_64-pc-windows-msvc`，LLVM `23.1.1`）；
  2. toolchain 目录名：`stable-x86_64-pc-windows-msvc`；
  3. 真实编译器二进制指纹：`rustup\toolchains\stable-x86_64-pc-windows-msvc\bin\rustc.exe`，110592 字节，SHA256 `ba03e3ba03a73d9fef19ab3659140f94b43615ec1d587fe9befc9aed3bd5aa72`。

### 第 2 层：依赖锁定

- 必须提交并锁定 `Cargo.lock` 与前端锁文件（`package-lock.json` / pnpm-lock）。构建判据是 `cargo build --locked`：锁文件与 manifest 不一致时**必须失败**，不得自动升级依赖。
- `tauri` 依赖用 `2` 系列精确小版本（写成 `2.x.y`），禁止 `*` 或仅 `^2` 漂移。
- `crates.io` 的 registry 版本一旦在 `Cargo.lock` 固定，即以锁文件为唯一事实源，不以"最新可用"为准。

### 第 3 层：产物指纹

- 每次构建产出记录：`exe` 字节数 + SHA256、`cargo -V`、`rustc -vV` 的 commit-hash、构建时间戳。
- 同样源码两次构建若 SHA256 不一致，先判定为**不可复现**并查因（时间戳嵌入、随机化、增量缓存），不得直接当"正常"放行。

---

## 四、隔离约束（不得反噬本体）——硬红线

1. **不碰内核**：桌面壳工程不得修改 `zhc.py`、`推理\冻结\` 下任何快照、`方案\契约_1.3.json`。壳只是调用方，通过命令行调 `zhc.py`，不 import 其内部函数。
2. **不进冻结台账**：`推理\冻结\清单.json` 只登记语言层与分发包版本；桌面壳自有版本号与登记位置，擅自写入会污染契约链。
3. **不写系统 PATH / 不改全局环境变量**：只允许进程级环境变量（构建脚本内 `$env:PATH`）。
4. **目录隔离**：工程建在 `zh\桌面壳\`，构建中间产物在 `zh\temp\tauri_build\`，不进 `分发\`。
5. **不上架**：桌面壳不随 `laomeng-zhc-1.0.1.zip` / agent 包发布，避免改变已冻结发布件指纹。
6. **失败不占用语言错误码**：壳的构建/运行失败是本机问题，禁止映射进 ZHC 的 38 个中文错误码（与 `[构建失败]` 口径同源）。

---

## 五、已验证证据（2026-11-11）

| 验证 | 命令 | 结果 |
|---|---|---|
| 版本 | `rustc --version` / `cargo --version` / `rustup show active-toolchain` | `1.99.1` / `1.99.1` / `stable-x86_64-pc-windows-msvc (default)` |
| 编译冒烟 A（不激活 vcvars） | `rustc hello.rs -o hello_novcvars.exe` | EXIT=0，产物 134144 字节 |
| 编译冒烟 B（激活 vcvars64 后） | `rustc hello.rs -o hello_msvc.exe` | EXIT=0，产物 134144 字节，运行输出 `ZHC-TAURI-SMOKE-OK 老孟` |
| 安装日志 | `rustup-init` EXIT=0 | `stable-x86_64-pc-windows-msvc installed - rustc 1.99.1` |
| 占用 | `D:\ZHC-toolchain\rust` | 602.7 MB |

结论：**rustc 自带 VS 探测可直连 MSVC 链接器，无需强制 vcvars**；但构建脚本仍显式激活 vcvars64，避免"本机能跑、换机不行"。

---

## 六、首次构建实跑记录与可复现基线（2026-11-11 09:47 完成）

工程：`zh\桌面壳\`（`name=zhc-studio`、`edition=2021`、`publish=false`）；中间产物落 `temp\tauri_build`（2.02 GB），`cargo registry` 缓存 609.5 MB，均在池内、可整目录删除重来。

失败到通过的完整链路（三次退，一次进）：

| 序 | 失败表现 | 根因 | 处置 |
|---|---|---|---|
| 1 | `generate-lockfile` 卡在 `Updating crates.io index` 无输出 | 官方 index 首次拉取超会话窗口 | 改后台脚本 + 日志落盘轮询 |
| 2 | `error: failed to download ... icu_collections/2.4.0`，`transfer too slow (transferred 0 bytes)`；已缓存 215 包 | rsproxy 镜像对该包挂死 | 实测对比后**切回官方源**（见第二节第 5 条） |
| 3 | `failed to run custom build command for zhc-studio`，`icons/icon.ico not found` | tauri-build 生成 Windows 资源必需 .ico，工程无 icons/ | 由 `assets\logo-language-256.png` 生成多尺寸 `icons\icon.ico`（16/24/32/48/64/128/256）+ `icon.png`/`32x32.png`/`128x128.png` |
| 4 | `proc macro panicked: frontendDist "../ui" doesn't exist` | `frontendDist` 以 `tauri.conf.json` 所在目录为基准，不是工程根 | 改为 `"ui"` |

最终基线：

| 项 | 值 |
|---|---|
| 依赖树 | 420 包（`Cargo.lock` 107820 字节 / SHA256 `8b86c1b8b60af564d012199f1462b266e8ca530e741c0ced2b245ab65150ae73`） |
| 首次全量编译 | 221 crate，109.4 s（下载另有约 2 分钟） |
| `cargo build --locked` 二次跑 | EXIT=0、10.2 s、**重编译包数 0** → 依赖锁定层成立 |
| 产物 | `temp\tauri_build\debug\zhc-studio.exe` 12362752 字节 |
| GUI 冒烟 | 进程存活、窗口标题「老孟中文编程 · ZHC 控制台」、工作集 40.1 MB、`CloseMainWindow` 后正常退出、无残留进程 |

**第 3 层的诚实边界**：两次构建的 exe SHA256 不同（`8980a98c…` / `e0cc2b77…`），因 dev profile 内嵌 debuginfo 与路径信息。因此本项目只主张**依赖树可复现**（`Cargo.lock` 字节一致 + `--locked` 零重解析），**不主张二进制字节可复现**；若将来需要字节级复现，须另立 release profile 关闭 debuginfo 并固定构建路径，属另案。

## 七、下一步（按序，未授权不越界）

1. ~~建最小壳并验证窗口能起~~ 已完成。
2. ~~首次 `cargo build` 记录依赖树规模、耗时、`Cargo.lock` 指纹~~ 已完成（见第六节）。
3. 待做：GUI 内 `zhc_run` / `zhc_check` / `zhc_env` 三个命令的端到端点击验证（需人工或后续自动化，当前仅验到窗口层与后端调用路径）。
4. 壳功能只做三件：源码编辑、编译/运行、中文报错回显；不做 Office 导出（走现有桥）。
5. 打包（`cargo tauri build` / 自有签名）另案，须先定代码签名证书口径。
