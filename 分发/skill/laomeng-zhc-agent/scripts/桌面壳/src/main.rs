//! ZHC 桌面控制台 —— Tauri 2 最小壳（只做三件事：编辑、编译运行、中文报错回显）
//!
//! 隔离约束：本壳只通过命令行调用 zhc.py，不 import 内核内部实现，不改内核、不动冻结快照。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};

/// 同进程内多次调用的序号，配合纳秒时间戳保证工作目录唯一。
static RUN_SEQ: AtomicU64 = AtomicU64::new(0);

/// 定位 zhc.py：ZHC_BIN 优先（文件），其次 ZHC_HOME（目录），最后按工程相对位置回退。
fn locate_zhc() -> Result<PathBuf, String> {
    if let Ok(p) = std::env::var("ZHC_BIN") {
        let pb = PathBuf::from(p);
        if pb.is_file() {
            return Ok(pb);
        }
    }
    if let Ok(h) = std::env::var("ZHC_HOME") {
        let pb = Path::new(&h).join("zhc.py");
        if pb.is_file() {
            return Ok(pb);
        }
    }
    // 回退：从当前 exe 向上找 zhc.py（桌面壳\target\debug\*.exe → 上溯 4 级）
    if let Ok(exe) = std::env::current_exe() {
        let mut cur = exe.as_path();
        for _ in 0..6 {
            if let Some(parent) = cur.parent() {
                let cand = parent.join("zhc.py");
                if cand.is_file() {
                    return Ok(cand);
                }
                cur = parent;
            }
        }
    }
    Err("未找到 zhc.py：请设置环境变量 ZHC_BIN（指向 zhc.py）或 ZHC_HOME（指向其所在目录）".into())
}

fn python_exe() -> String {
    std::env::var("ZHC_PYTHON").unwrap_or_else(|_| "python".to_string())
}

#[derive(serde::Serialize)]
struct RunOutcome {
    ok: bool,
    code: Option<i32>,
    stdout: String,
    stderr: String,
    zhc: String,
}

/// 每次调用独立工作目录：`<base>/<tag>_<pid>_<纳秒>_<序号>`。
///
/// 旧实现用 `studio_<pid>.zc` 单键命名，同进程并发调用（GUI 连点、一次运行 + 一次诊断）
/// 会互相覆盖源码、抢同一个 `cl` 产物，实测报 `WinError 32 另一个程序正在使用此文件`，
/// 且失败用例会误读成功用例的结果。故改为唯一目录 + 整目录回收。
/// 目录可由 `ZHC_STUDIO_DIR` 覆盖（便于把中间产物挪出系统临时目录）。
fn unique_work_dir(tag: &str) -> Result<PathBuf, String> {
    let base = match std::env::var("ZHC_STUDIO_DIR") {
        Ok(v) if !v.trim().is_empty() => PathBuf::from(v),
        _ => std::env::temp_dir().join("zhc_studio"),
    };
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let seq = RUN_SEQ.fetch_add(1, Ordering::SeqCst);
    let dir = base.join(format!("{tag}_{}_{}_{}", std::process::id(), nanos, seq));
    std::fs::create_dir_all(&dir).map_err(|e| format!("创建临时目录失败：{e}"))?;
    Ok(dir)
}

/// 回收工作目录：Windows 下子进程刚退出时其句柄与杀毒/索引扫描可能短暂持有文件，
/// 直接 `remove_dir_all` 会失败。原实现用 `let _ =` 把失败静默吞掉，留下残渣且无人察觉
/// （门禁 4.4 B6 曾因此报「残留 4 项」而无法定位）。
/// 窗口取「32 次 / 递增 250ms 封顶 1s（累计约 30s）」：`run` 模式会在工作目录里
/// 现编并执行 main.exe，Windows Defender 对新落盘 exe 的首次扫描可达数秒，6 次×递增
/// 40ms（合计约 0.8s）在门禁串联、系统 IO 高负载时必然不够——4.5 的 E4 里曾稳定漏
/// 4 个目录、单独跑 4.4 却全绿，就是回收窗口小于扫描窗口所致。
/// 实测（2026-11-26 19:23，4.5 的 E4 内）文件被持有超过 23s 才释放：11s 窗口 + 门禁
/// 12s 宽限仍判红，故封顶间隔放宽到 1s、窗口放到约 30s，与门禁 25s 宽限叠加覆盖 55s。
/// 正常路径首次即删成功，不引入额外耗时；仅失败时最长等待约 30s，并在彻底失败时打到
/// stderr 保证可观测（不再 `let _ =` 静默吞错）。
fn remove_dir_all_retry(dir: &Path) {
    const TRIES: u64 = 32;
    for i in 0..TRIES {
        // 本机实测：递归删除 API（Rust std::fs::remove_dir_all、Python shutil.rmtree）
        // 在 Windows 上可返回 Ok，却把目录项与文件原样留在盘上（静默空转）。
        // 2026-12-03 复核：门禁 4.4 B6 残留的 run_* / chk_* 目录内 main.zc / main.gen.c /
        // main.exe 全部完好，而门禁侧「逐项回收」同一路径可删净。故此处一律改为自底向上
        // 逐项删除，并用 exists() 校验真实结果，不再只看返回值。
        let _ = remove_tree_itemized(dir);
        if !dir.exists() {
            return;
        }
        if i + 1 == TRIES {
            eprintln!(
                "[ZHC-Studio] 回收工作目录失败（已重试 {TRIES} 次，累计约 30s）：{} —— 目录仍存在",
                dir.display()
            );
            return;
        }
        let ms = std::cmp::min(250 * (i + 1), 1000);
        std::thread::sleep(std::time::Duration::from_millis(ms));
    }
}

/// 自底向上逐项删除：先遍历收集目录树，再从最深层开始删文件、删空目录。
/// 不依赖递归删除 API，规避其「返回成功却未删除」的本机行为。
fn remove_tree_itemized(dir: &Path) -> std::io::Result<()> {
    if !dir.exists() {
        return Ok(());
    }
    let mut dirs: Vec<std::path::PathBuf> = Vec::new();
    let mut pending: Vec<std::path::PathBuf> = vec![dir.to_path_buf()];
    while let Some(d) = pending.pop() {
        dirs.push(d.clone());
        if let Ok(rd) = std::fs::read_dir(&d) {
            for ent in rd.flatten() {
                let p = ent.path();
                let is_dir = ent.file_type().map(|t| t.is_dir()).unwrap_or(false);
                if is_dir {
                    pending.push(p);
                } else {
                    let _ = std::fs::remove_file(&p);
                }
            }
        }
    }
    for d in dirs.into_iter().rev() {
        let _ = std::fs::remove_dir(&d);
    }
    Ok(())
}

/// 壳的统一后端调用：写源码 → 以独立工作目录为 cwd 调 zhc.py → 回收整目录。
/// cwd 即工作目录，因此 `cl` 生成的 `.c` / `.exe` 一并随目录删除，不留残渣。
fn call_zhc(source: &str, flag: &str, tag: &str) -> Result<RunOutcome, String> {
    let zhc = locate_zhc()?;
    let work = unique_work_dir(tag)?;
    let src = work.join("main.zc");
    std::fs::write(&src, source.as_bytes()).map_err(|e| format!("写源码失败：{e}"))?;

    let out = Command::new(python_exe())
        .arg("-X").arg("utf8")
        .arg(&zhc)
        .arg(&src)
        .arg(flag)
        .current_dir(&work)
        .output()
        .map_err(|e| format!("启动 python 失败：{e}（可用 ZHC_PYTHON 指定解释器）"))?;

    remove_dir_all_retry(&work);

    Ok(RunOutcome {
        ok: out.status.success(),
        code: out.status.code(),
        stdout: String::from_utf8_lossy(&out.stdout).to_string(),
        stderr: String::from_utf8_lossy(&out.stderr).to_string(),
        zhc: zhc.display().to_string(),
    })
}

/// 运行一段 ZHC 源码：写临时 .zc 文件后调 zhc.py --run
#[tauri::command]
fn zhc_run(source: String) -> Result<RunOutcome, String> {
    call_zhc(&source, "--run", "run")
}

/// 仅编译（诊断）：zhc.py <src> --诊断
#[tauri::command]
fn zhc_check(source: String) -> Result<RunOutcome, String> {
    call_zhc(&source, "--诊断", "chk")
}

/// 允许读写的源码扩展名白名单：其余扩展名一律拒绝，避免误把二进制文件读进编辑器。
fn is_source_ext(p: &Path) -> bool {
    matches!(
        p.extension()
            .and_then(|s| s.to_str())
            .map(|s| s.to_ascii_lowercase())
            .as_deref(),
        Some("zc") | Some("zhc") | Some("txt")
    )
}

/// 单个文件读取上限：超过即拒绝，防止把巨大文件塞进 textarea 卡死界面。
const MAX_FILE_BYTES: u64 = 4 * 1024 * 1024;

fn abs_path(p: &str) -> Result<PathBuf, String> {
    let pb = PathBuf::from(p.trim());
    if pb.as_os_str().is_empty() {
        return Err("路径为空".into());
    }
    if !pb.is_absolute() {
        return Err(format!("需要绝对路径：{p}"));
    }
    Ok(pb)
}

/// 文件面板起始目录：显式传入 > ZHC_HOME > 当前工作目录。
fn default_dir(dir: Option<String>) -> Result<PathBuf, String> {
    match dir.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        Some(d) => abs_path(d),
        None => {
            if let Ok(h) = std::env::var("ZHC_HOME") {
                let pb = PathBuf::from(h);
                if pb.is_dir() {
                    return Ok(pb);
                }
            }
            std::env::current_dir().map_err(|e| format!("取当前目录失败：{e}"))
        }
    }
}

/// 列目录：只回传子目录与源码文件（白名单扩展名），供前端文件面板渲染。
#[tauri::command]
fn zhc_fs_list(dir: Option<String>) -> Result<serde_json::Value, String> {
    let base = default_dir(dir)?;
    if !base.is_dir() {
        return Err(format!("不是目录：{}", base.display()));
    }
    let mut dirs: Vec<String> = Vec::new();
    let mut files: Vec<(String, u64)> = Vec::new();
    let rd = std::fs::read_dir(&base).map_err(|e| format!("读取目录失败：{e}"))?;
    for ent in rd.flatten() {
        let name = ent.file_name().to_string_lossy().to_string();
        if name.starts_with('.') {
            continue;
        }
        let path = ent.path();
        if path.is_dir() {
            dirs.push(name);
        } else if is_source_ext(&path) {
            let size = ent.metadata().map(|m| m.len()).unwrap_or(0);
            files.push((name, size));
        }
    }
    dirs.sort();
    files.sort_by(|a, b| a.0.cmp(&b.0));
    let files: Vec<serde_json::Value> = files
        .into_iter()
        .map(|(name, size)| serde_json::json!({ "name": name, "size": size }))
        .collect();
    Ok(serde_json::json!({
        "dir": base.display().to_string(),
        "parent": base.parent().map(|p| p.display().to_string()).unwrap_or_default(),
        "dirs": dirs,
        "files": files,
    }))
}

/// 读源码文件：仅白名单扩展名、仅 UTF-8、限大小。
#[tauri::command]
fn zhc_fs_read(path: String) -> Result<serde_json::Value, String> {
    let pb = abs_path(&path)?;
    if !pb.is_file() {
        return Err(format!("文件不存在：{}", pb.display()));
    }
    if !is_source_ext(&pb) {
        return Err("只支持 .zc / .zhc / .txt 文本源码文件".into());
    }
    let meta = std::fs::metadata(&pb).map_err(|e| format!("读取文件信息失败：{e}"))?;
    if meta.len() > MAX_FILE_BYTES {
        return Err(format!("文件过大（{} 字节），上限 4 MB", meta.len()));
    }
    let raw = std::fs::read(&pb).map_err(|e| format!("读取失败：{e}"))?;
    let text = String::from_utf8(raw).map_err(|_| "文件不是 UTF-8 文本，已拒绝载入".to_string())?;
    Ok(serde_json::json!({
        "path": pb.display().to_string(),
        "name": pb.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default(),
        "content": text,
    }))
}

/// 写源码文件：白名单扩展名（无扩展名自动补 .zc），先写临时文件再改名，避免写一半损坏原文件。
#[tauri::command]
fn zhc_fs_write(path: String, content: String) -> Result<serde_json::Value, String> {
    let mut pb = abs_path(&path)?;
    if pb.extension().is_none() {
        pb.set_extension("zc");
    }
    if !is_source_ext(&pb) {
        return Err("只支持保存为 .zc / .zhc / .txt 文件".into());
    }
    if let Some(parent) = pb.parent() {
        if !parent.is_dir() {
            return Err(format!("目录不存在：{}", parent.display()));
        }
    }
    let tmp = pb.with_extension(format!(
        "{}.tmp",
        pb.extension().and_then(|s| s.to_str()).unwrap_or("zc")
    ));
    std::fs::write(&tmp, content.as_bytes()).map_err(|e| format!("写入失败：{e}"))?;
    std::fs::rename(&tmp, &pb).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("保存失败：{e}")
    })?;
    let bytes = std::fs::metadata(&pb).map(|m| m.len()).unwrap_or(0);
    Ok(serde_json::json!({
        "path": pb.display().to_string(),
        "name": pb.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default(),
        "bytes": bytes,
    }))
}

#[tauri::command]
fn zhc_env() -> serde_json::Value {
    serde_json::json!({
        "zhc": locate_zhc().map(|p| p.display().to_string()).unwrap_or_default(),
        "python": python_exe(),
        "shell": env!("CARGO_PKG_VERSION"),
    })
}

// ==================== 2.0 能力扩展：转换落地 / 信息面 / 产物定位 ====================
// 约束不变：仍只经命令行调用 zhc.py，不 import 内核实现，不改内核、不动冻结快照。

/// 允许从 UI 透传给内核的标志白名单：杜绝前端拼接任意命令行。
fn is_safe_flag(flag: &str) -> bool {
    matches!(
        flag,
        "--run" | "--诊断" | "--emit-c" | "--api" | "--关于" | "--版本" | "--调试"
    )
}

/// 转换目标白名单：与内核 `--target` 取值一一对应。
fn is_target(t: &str) -> bool {
    matches!(t, "x86-64" | "wasm32-wasi" | "wasm32-unknown-unknown")
}

/// 目标 → 产物扩展名
fn target_ext(t: &str) -> &'static str {
    if t.starts_with("wasm32") {
        "wasm"
    } else {
        "exe"
    }
}

/// 产物文件名清洗：保留中文、字母、数字与 `_ - .`，其余替换为下划线。
fn sanitize_name(n: &str) -> String {
    let mut s: String = n
        .trim()
        .chars()
        .map(|c| {
            if c.is_alphanumeric() || matches!(c, '_' | '-' | '.') {
                c
            } else {
                '_'
            }
        })
        .collect();
    s = s.trim_matches('.').trim_matches('_').to_string();
    if s.is_empty() {
        s = "main".to_string();
    }
    s
}

/// 借系统 certutil 取 SHA256（失败返回空串，不影响主流程）。
fn sha256_of(p: &Path) -> String {
    if let Ok(o) = Command::new("certutil")
        .arg("-hashfile")
        .arg(p)
        .arg("SHA256")
        .output()
    {
        for line in String::from_utf8_lossy(&o.stdout).lines() {
            let hex: String = line.chars().filter(|c| c.is_ascii_hexdigit()).collect();
            if hex.len() == 64 {
                return hex.to_uppercase();
            }
        }
    }
    String::new()
}

#[derive(serde::Serialize)]
struct BuildOutcome {
    ok: bool,
    code: Option<i32>,
    target: String,
    artifact: String,
    name: String,
    bytes: u64,
    sha256: String,
    stdout: String,
    stderr: String,
    zhc: String,
}

/// 多目标转换：临时目录内编译，成功后把产物搬出到目标目录，再回收临时目录。
/// 目标目录必须是已存在的绝对路径目录；产物同名时直接覆盖（编译产物的常规语义）。
#[tauri::command]
fn zhc_build(
    source: String,
    target: String,
    out_dir: Option<String>,
    out_name: Option<String>,
) -> Result<BuildOutcome, String> {
    if !is_target(&target) {
        return Err(format!(
            "不支持的转换目标：{target}（可选 x86-64 / wasm32-wasi / wasm32-unknown-unknown）"
        ));
    }
    let zhc = locate_zhc()?;
    let dir = match out_dir.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        Some(d) => abs_path(d)?,
        None => default_dir(None)?,
    };
    if !dir.is_dir() {
        return Err(format!("产物目录不存在：{}", dir.display()));
    }

    let ext = target_ext(&target);
    let base = sanitize_name(out_name.as_deref().unwrap_or("main"));
    let base = if base.to_lowercase().ends_with(&format!(".{ext}")) {
        base
    } else {
        format!("{base}.{ext}")
    };
    let final_path = dir.join(&base);
    if final_path.exists() {
        return Err(format!(
            "目标已存在同名文件：{}（请换个文件名，或先删除旧产物）",
            final_path.display()
        ));
    }

    let seq = RUN_SEQ.fetch_add(1, Ordering::SeqCst);
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let work = dir.join(format!(".zhc_build_{}_{}_{}", std::process::id(), stamp, seq));
    std::fs::create_dir_all(&work).map_err(|e| format!("建临时编译目录失败：{e}"))?;

    let src = work.join("main.zc");
    if let Err(e) = std::fs::write(&src, source.as_bytes()) {
        remove_dir_all_retry(&work);
        return Err(format!("写源码失败：{e}"));
    }
    let staged = work.join(&base);

    let out = Command::new(python_exe())
        .arg("-X")
        .arg("utf8")
        .arg(&zhc)
        .arg(&src)
        .arg("--target")
        .arg(&target)
        .arg("-o")
        .arg(&staged)
        .current_dir(&work)
        .output()
        .map_err(|e| {
            remove_dir_all_retry(&work);
            format!("启动 python 失败：{e}（可用 ZHC_PYTHON 指定解释器）")
        })?;

    let ok = out.status.success();
    let mut artifact = String::new();
    let mut name = String::new();
    let mut bytes = 0u64;
    let mut digest = String::new();

    if ok && staged.is_file() {
        match std::fs::rename(&staged, &final_path) {
            Ok(()) => {
                artifact = final_path.display().to_string();
                name = base.clone();
                bytes = std::fs::metadata(&final_path).map(|m| m.len()).unwrap_or(0);
                digest = sha256_of(&final_path);
            }
            Err(e) => {
                remove_dir_all_retry(&work);
                return Err(format!("产物落地失败：{e}"));
            }
        }
    }
    remove_dir_all_retry(&work);

    Ok(BuildOutcome {
        ok: ok && !artifact.is_empty(),
        code: out.status.code(),
        target,
        artifact,
        name,
        bytes,
        sha256: digest,
        stdout: String::from_utf8_lossy(&out.stdout).to_string(),
        stderr: String::from_utf8_lossy(&out.stderr).to_string(),
        zhc: zhc.display().to_string(),
    })
}

/// 通用调用：白名单标志经同一后端（写源码 → 调 zhc.py → 回收目录）。
#[tauri::command]
fn zhc_call(source: String, flag: String) -> Result<RunOutcome, String> {
    if !is_safe_flag(&flag) {
        return Err(format!("不允许的标志：{flag}"));
    }
    call_zhc(&source, &flag, "call")
}

/// 内核信息面：版本行 + 可用转换目标 + 解释器与内核路径。
#[tauri::command]
fn zhc_version() -> Result<serde_json::Value, String> {
    let zhc = locate_zhc()?;
    let out = Command::new(python_exe())
        .arg("-X")
        .arg("utf8")
        .arg(&zhc)
        .arg("--版本")
        .output()
        .map_err(|e| format!("启动 python 失败：{e}"))?;
    let ver = String::from_utf8_lossy(&out.stdout).trim().to_string();
    Ok(serde_json::json!({
        "version": ver,
        "ok": out.status.success(),
        "zhc": zhc.display().to_string(),
        "python": python_exe(),
        "targets": ["x86-64", "wasm32-wasi", "wasm32-unknown-unknown"],
    }))
}

/// 桥调用：把一次 (模块, 方法, 参数) 交给 `桥\zhc_bridge.py`，按 BRIDGE-1.0 单行 JSON 收发。
///
/// 壳只喂报文、只读响应，不 import 桥内部实现：一行请求 → 一行响应 → 桥进程退出。
/// 桥自带的启动期安全自检若失败，桥会把结论打到 stderr 并退出，这里原样转成壳侧错误。
#[tauri::command]
fn zhc_bridge_call(
    module: String,
    method: String,
    params: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    let zhc = locate_zhc()?;
    let root = zhc
        .parent()
        .ok_or_else(|| "内核路径异常：无法定位工程根".to_string())?
        .to_path_buf();
    let bridge = root.join("桥").join("zhc_bridge.py");
    if !bridge.is_file() {
        return Err(format!("桥模块不存在：{}", bridge.display()));
    }
    let req = serde_json::json!({
        "版本": "1.0",
        "模块": module,
        "方法": method,
        "参数": params.unwrap_or_else(|| serde_json::json!({})),
    });
    let line = serde_json::to_string(&req).map_err(|e| format!("报文序列化失败：{e}"))?;
    let mut child = Command::new(python_exe())
        .arg("-X")
        .arg("utf8")
        .arg(&bridge)
        .current_dir(&root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("启动 python 失败：{e}（可用 ZHC_PYTHON 指定解释器）"))?;
    {
        let stdin = child
            .stdin
            .as_mut()
            .ok_or_else(|| "无法写入桥 stdin".to_string())?;
        stdin
            .write_all(line.as_bytes())
            .and_then(|_| stdin.write_all(b"\n"))
            .and_then(|_| stdin.flush())
            .map_err(|e| format!("写入桥 stdin 失败：{e}"))?;
    }
    let out = child
        .wait_with_output()
        .map_err(|e| format!("等待桥退出失败：{e}"))?;
    let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
    let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
    let first = stdout.lines().next().unwrap_or("").trim().to_string();
    if first.is_empty() {
        return Err(if stderr.is_empty() {
            format!("桥未返回响应（退出码 {:?}）", out.status.code())
        } else {
            format!("桥启动失败：{stderr}")
        });
    }
    serde_json::from_str::<serde_json::Value>(&first)
        .map_err(|e| format!("桥响应不是合法 JSON：{e}｜{first}"))
}

/// 在资源管理器中定位文件/目录（只做定位，不执行任何内容）。
#[tauri::command]
fn zhc_reveal(path: String) -> Result<serde_json::Value, String> {
    let pb = abs_path(&path)?;
    if !pb.exists() {
        return Err(format!("路径不存在：{}", pb.display()));
    }
    let target = if pb.is_dir() {
        pb.clone()
    } else {
        pb.parent().map(|p| p.to_path_buf()).unwrap_or(pb.clone())
    };
    Command::new("explorer")
        .arg(target.as_os_str())
        .spawn()
        .map_err(|e| format!("打开资源管理器失败：{e}"))?;
    Ok(serde_json::json!({
        "ok": true,
        "path": pb.display().to_string(),
        "dir": target.display().to_string(),
    }))
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            zhc_run,
            zhc_check,
            zhc_env,
            zhc_fs_list,
            zhc_fs_read,
            zhc_fs_write,
            zhc_build,
            zhc_call,
            zhc_version,
            zhc_reveal,
            zhc_bridge_call
        ])
        .run(tauri::generate_context!())
        .expect("Tauri 启动失败");
}

/// 命令层端到端验证：不点 GUI，直接调 `#[tauri::command]` 函数本体，
/// 覆盖「壳 → python → zhc.py → 中文回显」全链路。
/// 定位内核走工程相对位置（桌面壳/ 的同级 zhc.py），不依赖系统 PATH。
#[cfg(test)]
#[allow(non_snake_case)]
mod tests {
    use super::*;

    fn bind_zhc() {
        let zhc = Path::new(env!("CARGO_MANIFEST_DIR")).join("../zhc.py");
        let zhc = zhc.canonicalize().expect("找不到内核 zhc.py");
        std::env::set_var("ZHC_BIN", &zhc);
    }

    /// 用例源码：直接取仓库示例，避免测试自带源码与示例漂移
    fn ok_source() -> String {
        let p = Path::new(env!("CARGO_MANIFEST_DIR")).join("../示例/你好.zc");
        std::fs::read_to_string(&p).expect("读示例失败")
    }

    #[test]
    fn t1_zhc_env_定位到内核() {
        bind_zhc();
        let v = zhc_env();
        let zhc = v["zhc"].as_str().unwrap_or_default().to_string();
        assert!(zhc.ends_with("zhc.py"), "zhc 定位异常: {zhc}");
        assert!(Path::new(&zhc).is_file(), "zhc 不是文件: {zhc}");
        assert_eq!(v["shell"].as_str().unwrap(), env!("CARGO_PKG_VERSION"));
    }

    #[test]
    fn t2_zhc_run_成功用例_中文输出透传() {
        bind_zhc();
        let r = zhc_run(ok_source()).expect("zhc_run 调用失败");
        assert!(r.ok, "应编译运行成功，code={:?} stderr={}", r.code, r.stderr);
        assert_eq!(r.code, Some(0));
        assert!(r.stdout.contains("你好，老孟"), "stdout 未回显: {}", r.stdout);
    }

    #[test]
    fn t3_zhc_run_语法错误_中文错误码透传() {
        bind_zhc();
        let r = zhc_run("设 甲 为 。".into()).expect("zhc_run 调用失败");
        assert!(!r.ok, "错误源码不应成功");
        assert_eq!(r.code, Some(1));
        let all = format!("{}{}", r.stdout, r.stderr);
        assert!(all.contains("[E013]"), "未回显中文错误码: {all}");
    }

    #[test]
    fn t4_zhc_check_诊断_JSON_两态() {
        bind_zhc();
        let good = zhc_check(ok_source()).expect("zhc_check 调用失败");
        assert!(good.ok && good.code == Some(0));
        assert!(good.stdout.contains("\"ok\": true"), "诊断 JSON 异常: {}", good.stdout);

        let bad = zhc_check("设 甲 为 。".into()).expect("zhc_check 调用失败");
        assert!(!bad.ok && bad.code == Some(1));
        assert!(bad.stdout.contains("\"码\": \"E013\""), "诊断码异常: {}", bad.stdout);
    }

    #[test]
    fn t5_文件命令_读写往返与扩展名白名单() {
        bind_zhc();
        let dir = std::env::temp_dir().join(format!("zhc_fs_test_{}", std::process::id()));
        std::fs::create_dir_all(&dir).expect("建测试目录失败");
        let body = "输出 \"文件读写 ok\"";

        let target = dir.join("读写用例.zc");
        let w = zhc_fs_write(target.display().to_string(), body.into()).expect("写失败");
        assert!(target.is_file(), "文件应落盘");
        assert_eq!(w["name"].as_str().unwrap(), "读写用例.zc");

        let r = zhc_fs_read(target.display().to_string()).expect("读失败");
        assert_eq!(r["content"].as_str().unwrap(), body, "读写内容须一致");

        // 无扩展名自动补 .zc
        let w2 = zhc_fs_write(dir.join("无扩展名").display().to_string(), body.into())
            .expect("无扩展名写入失败");
        assert!(
            w2["path"].as_str().unwrap().ends_with("无扩展名.zc"),
            "应自动补 .zc: {}",
            w2["path"]
        );

        // 白名单：二进制与脚本扩展名一律拒绝
        assert!(zhc_fs_write(dir.join("a.exe").display().to_string(), "x".into()).is_err());
        assert!(zhc_fs_read(dir.join("a.py").display().to_string()).is_err());
        // 相对路径拒绝
        assert!(zhc_fs_read("rel.zc".into()).is_err());

        let l = zhc_fs_list(Some(dir.display().to_string())).expect("列目录失败");
        let names: Vec<String> = l["files"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v["name"].as_str().unwrap().to_string())
            .collect();
        assert_eq!(
            names,
            vec!["无扩展名.zc".to_string(), "读写用例.zc".to_string()],
            "列目录应只含白名单内的源码文件"
        );

        // 单测自身也要走同一回收策略：此处原为 `let _ = remove_dir_all`，静默吞错会在
        // 系统临时目录里留残渣，与壳主路径的回收纪律不一致。
        remove_dir_all_retry(&dir);
    }

    #[test]
    fn t6_桥调用_版本与导出xlsx全链路() {
        bind_zhc();
        let v = zhc_bridge_call("桥".into(), "版本".into(), None).expect("桥版本调用失败");
        assert_eq!(v["成功"], true, "桥版本应成功: {v}");
        assert_eq!(v["结果"]["协议"], "1.0", "协议应为 1.0: {v}");

        let dir = std::env::temp_dir().join(format!("zhc_bridge_test_{}", std::process::id()));
        std::fs::create_dir_all(&dir).expect("建测试目录失败");
        let target = dir.join("桥导出.xlsx");
        let params = serde_json::json!({
            "表": {
                "列": [
                    {"名": "零件", "类型": "文本"},
                    {"名": "数量", "类型": "整数"},
                    {"名": "单价", "类型": "浮点"}
                ],
                "行": [["螺丝", 12, 0.35], ["扳手", 3, 19.9]]
            },
            "路径": target.display().to_string()
        });
        let r = zhc_bridge_call("表".into(), "导出xlsx".into(), Some(params)).expect("桥导出调用失败");
        assert_eq!(r["成功"], true, "导出应成功: {r}");
        assert_eq!(r["结果"]["行数"], 2, "行数应为 2: {r}");
        assert!(target.is_file(), "产物应落盘");

        let mut head = [0u8; 2];
        {
            use std::io::Read;
            let mut f = std::fs::File::open(&target).expect("打开产物失败");
            f.read_exact(&mut head).expect("读取产物头失败");
        }
        assert_eq!(&head, b"PK", "xlsx 应为 zip 容器（PK 头）");
        remove_dir_all_retry(&dir);
    }
}
