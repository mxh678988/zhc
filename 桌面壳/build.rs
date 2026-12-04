fn main() {
    // 显式声明重跑条件：缺省时 cargo 会在每次构建都重跑 build script，
    // 导致本包永远重编译，「--locked 零重编译」的可复现判据失效（实测见验证报告）。
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=tauri.conf.json");
    println!("cargo:rerun-if-changed=icons");
    tauri_build::build()
}
