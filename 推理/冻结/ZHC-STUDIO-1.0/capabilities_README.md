---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 350ab7144af9618434cdce7bfa6d84e8_d8e1fd48de1f11f19232525400248c00
    ReservedCode1: mkdKYc26AlFEyO2yspR761nvZLmnfVjCQtaFN9Zpcz+TwNrj+DcLec1lnr4QoZd9vsBAbV1KNvrGFO3YeFQanwFRIb0kPd6O22aIdWieeFWlWe+FAStL0phnXtzYc+XxXJx/M2RVixqYD23lurumOb/UCZCWNRrw4FcnHpy/SjxiGOnUtVzApIIYT6E=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 350ab7144af9618434cdce7bfa6d84e8_d8e1fd48de1f11f19232525400248c00
    ReservedCode2: mkdKYc26AlFEyO2yspR761nvZLmnfVjCQtaFN9Zpcz+TwNrj+DcLec1lnr4QoZd9vsBAbV1KNvrGFO3YeFQanwFRIb0kPd6O22aIdWieeFWlWe+FAStL0phnXtzYc+XxXJx/M2RVixqYD23lurumOb/UCZCWNRrw4FcnHpy/SjxiGOnUtVzApIIYT6E=
---

# capabilities/ 占位目录（勿删）

本目录当前**不放任何能力声明文件**（壳无自定义权限需求），但**必须存在**。

原因：`tauri-build` 会在 `build.rs` 的 `cargo:rerun-if-changed` 中登记本目录的绝对路径。
Cargo 的规则是——**登记的路径不存在时，每次构建都重跑 build script**，于是本包永远重编译，
`cargo build --locked` 的「零重编译」可复现判据会失真（实测：同一源码连续两次 `--locked`
均触发 `Compiling zhc-studio`，耗时 46.01 s / 8.33 s）。

保留本目录后，Cargo 只在内容真正变化时重跑，二次构建应为「0 个 Compiling」。
删掉本目录不会导致构建失败，但会静默退回「每次都重编」的状态，属可复现性回退。

验证方法见 `方案\Tauri2_壳三命令验证_1.0.md`。
*（内容由AI生成，仅供参考）*
