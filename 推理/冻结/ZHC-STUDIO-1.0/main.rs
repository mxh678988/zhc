//! ZHC 桌面控制台 —— Tauri 2 最小壳（只做三件事：编辑、编译运行、中文报错回显）
//!
//! 隔离约束：本壳只通过命令行调用 zhc.py，不 import 内核内部实现，不改内核、不动冻结快照。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::{Path, PathBuf};
use std::process::Command;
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

    let _ = std::fs::remove_dir_all(&work);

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

#[tauri::command]
fn zhc_env() -> serde_json::Value {
    serde_json::json!({
        "zhc": locate_zhc().map(|p| p.display().to_string()).unwrap_or_default(),
        "python": python_exe(),
        "shell": env!("CARGO_PKG_VERSION"),
    })
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![zhc_run, zhc_check, zhc_env])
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
}
