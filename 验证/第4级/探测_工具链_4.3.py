# -*- coding: utf-8 -*-
"""4.3 前置探测：外部工具链只读盘点（不安装、不改 PATH、不下载任何东西）。

用途：4.3 要做 C 中间码 → wasm32-wasi 第二目标，判据是「双目标行为一致」。
在写一行实现之前，先如实盘清本机到底有没有 clang / wasm-ld / wasm 运行时，
避免把「工具链缺失」误记成「功能未实现」，也避免门禁写成假绿。

只读动作清单（全部无副作用）：
  1. 逐个 Get-Command 探测候选命令是否存在、路径在哪；
  2. 对存在的命令取 --version 首行（用于版本锁定口径）；
  3. 记录 C/D/E 盘可用空间（wasi-sdk 解包后约 1.5~2 GB）；
  4. 记录 node 版本（Tauri 2 壳与前端工具链相关）。

退出码：
  0 = 双目标链路所需工具齐全（clang + wasm-ld + wasm 运行时）
  2 = 不齐全（SKIP，4.3 实现不得开工；门禁必须显式报 SKIP 而非 PASS）
  1 = 脚本自身异常

产物：门禁证据/第4级/工具链探测_4.3.json
"""
import json
import os
import subprocess
import sys
import time

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
产出目录 = os.path.join(根, "门禁证据", "第4级")
os.makedirs(产出目录, exist_ok=True)
产出 = os.path.join(产出目录, "工具链探测_4.3.json")

# 分组：缺哪一组，卡哪一段能力
分组 = {
    "wasm目标编译": ["clang", "wasm-ld", "llc", "wasi-sdk"],
    "wasm运行时": ["wasmtime", "wasmer", "wasm3", "node"],
    "宿主C编译": ["cl", "clang-cl", "tcc", "gcc", "zig"],
    "Rust与Tauri壳": ["rustc", "cargo", "npm"],
}


def 探命令(名):
    ps = ("$c=Get-Command %s -ErrorAction SilentlyContinue; "
          "if($c){$c.Source}else{'__MISSING__'}" % 名)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, timeout=60)
        文 = r.stdout.decode("utf-8", "ignore").strip()
    except Exception as e:                                   # noqa: BLE001
        return {"存在": False, "错误": str(e)[:120]}
    if not 文 or 文 == "__MISSING__":
        return {"存在": False}
    路 = 文.splitlines()[-1].strip()
    return {"存在": True, "路径": 路}


def 取版本(路):
    for 参 in (["--version"], ["-v"], ["-version"]):
        try:
            r = subprocess.run([路] + 参, capture_output=True, timeout=60)
            文 = (r.stdout or r.stderr).decode("utf-8", "ignore").strip().splitlines()
            if 文:
                return 文[0][:160]
        except Exception:                                    # noqa: BLE001
            continue
    return None


结果 = {}
for 组, 命令们 in 分组.items():
    项 = {}
    for 名 in 命令们:
        d = 探命令(名)
        if d.get("存在"):
            v = 取版本(d["路径"])
            if v:
                d["版本"] = v
        项[名] = d
    结果[组] = 项

盘 = {}
for 字母 in ("C", "D", "E"):
    路 = 字母 + ":\\"
    if os.path.exists(路):
        try:
            import shutil
            u = shutil.disk_usage(路)
            盘[字母] = {"剩余GB": round(u.free / 1024 ** 3, 1), "总GB": round(u.total / 1024 ** 3, 1)}
        except Exception:                                    # noqa: BLE001
            pass

必备 = ["clang", "wasm-ld"]
运行 = ["wasmtime", "wasmer", "wasm3"]
齐编译 = all(结果["wasm目标编译"].get(n, {}).get("存在") for n in 必备)
齐运行 = any(结果["wasm运行时"].get(n, {}).get("存在") for n in 运行)
判定 = "齐全" if (齐编译 and 齐运行) else "缺失"

报 = {
    "探测时刻": time.strftime("%Y-%m-%d %H:%M:%S"),
    "目的": "4.3（C→wasm32-wasi 第二目标 + Tauri 2 壳）开工前置盘点，只读无副作用",
    "工具链": 结果,
    "磁盘": 盘,
    "判定": {
        "wasm编译链齐全": 齐编译,
        "wasm运行时齐全": 齐运行,
        "结论": 判定,
        "缺口": [n for n in 必备 if not 结果["wasm目标编译"].get(n, {}).get("存在")] +
                ["wasm 运行时(wasmtime/wasmer/wasm3 三者皆无)" if not 齐运行 else ""],
    },
    "决策建议": {
        "若齐全": "直接进 4.3：先立 L4-WASM 门禁（双目标行为一致），再改 emit 后端",
        "若缺失": "先定工具链获取与版本锁定（wasi-sdk 解包后约 1.5~2 GB，另加 wasmtime），"
                  "经用户授权后离线/镜像获取；未授权前 4.3 实现一律不开工，门禁报 SKIP",
        "禁止": "不得以 node 存在就宣称 wasm 可跑；不得以「能生成 .wasm 文件」替代「两目标 stdout 逐字节相等」",
    },
}
with open(产出, "w", encoding="utf-8", newline="\n") as f:
    json.dump(报, f, ensure_ascii=False, indent=1)

print("探测完成 ·", 报["判定"]["结论"])
for 组, 项 in 结果.items():
    print("  [%s]" % 组)
    for 名, d in 项.items():
        print("    %-10s %s" % (名, d.get("路径") or "缺失"))
print("缺口：", "、".join([x for x in 报["判定"]["缺口"] if x]) or "无")
print("证据：", 产出)
sys.exit(0 if 判定 == "齐全" else 2)
