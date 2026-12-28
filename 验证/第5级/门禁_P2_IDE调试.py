#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P2 调试器 · IDE 侧接入门禁：VS Code 扩展清单 + 随包一致性 + 真实 IDE 时序联调。

判据（A~H 全部 PASS 才算本项通过）：
  A 扩展清单     package.json 合法可解析、版本与本项声明的期望版本一致
  B 调试贡献点   contributes.debuggers 结构齐备（type/label/languages/launch.required/初始配置/片段）
  C 激活与设置   activationEvents 覆盖 onDebug* ；配置项 zhc.dapPath 存在
  D 扩展脚本     node --check 通过；工厂与配置提供者已注册（type=zhc）；适配器候选路径含 zhc-dap
  E 随包一致性   扩展目录 zhc-dap/zhc_dap.py 与源件 编辑器/zhc-dap/zhc_dap.py 逐字节一致
  F 发布包       vsix 存在且内含 extension/zhc-dap/zhc_dap.py 与 extension/src/extension.js，无备份/缓存残留
  G IDE 时序     按 VS Code 真实顺序 initialize → launch → setBreakpoints → configurationDone，
                 断点命中中文源码行、栈帧 source 指回中文源码、变量面板有中文名、单步严格前进、continue 至结束
  H 文档同步     README / CHANGELOG 已记录 0.2.9 调试用法与 zhc.dapPath 设置项

用法：
    python 门禁_P2_IDE调试.py          # 跑全部门禁并落报告
"""

import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile

ROOT = r"D:\DevEnv\zhc"
扩展目录 = os.path.join(ROOT, "编辑器", "zhc-vscode")
包清单 = os.path.join(扩展目录, "package.json")
扩展脚本 = os.path.join(扩展目录, "src", "extension.js")
随包适配器 = os.path.join(扩展目录, "zhc-dap", "zhc_dap.py")
源适配器 = os.path.join(ROOT, "编辑器", "zhc-dap", "zhc_dap.py")
VSIX = os.path.join(扩展目录, "zhc-chinese-language-0.2.10.vsix")
证据目录 = os.path.join(ROOT, "门禁证据", "第5级")
报告路径 = os.path.join(证据目录, "门禁_P2_IDE调试_报告.json")
期望版本 = "0.2.10"


def 找_node():
    """本机 node 未必在 PATH（实测 D:\\Program Files\\nodejs\\node.exe）。
    与 4.2／4.5 同口径：显式探测后再调用，避免裸 "node" 抛 FileNotFoundError 中断整轮门禁。"""
    env = os.environ.get("ZHC_NODE")
    if env and os.path.isfile(env):
        return env
    import shutil as _sh
    w = _sh.which("node")
    if w:
        return w
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in (os.path.join("Program Files", "nodejs", "node.exe"),
                    os.path.join("Program Files (x86)", "nodejs", "node.exe")):
            cand = os.path.join(drive + os.sep, sub)
            if os.path.isfile(cand):
                return cand
    return "node"


NODE = 找_node()

结果 = []


def 记(组, 名称, 通过, 说明=""):
    结果.append({"组": 组, "名称": 名称, "通过": bool(通过), "说明": 说明})
    print("[%s] %-4s %s %s" % ("PASS" if 通过 else "FAIL", 组, 名称, 说明))


def 加载DAP门禁():
    """复用 P2 DAP 门禁里已有的最小 DAP 客户端（该脚本有 __main__ 保护，import 不触发主流程）。"""
    p = os.path.join(ROOT, "验证", "第5级", "门禁_P2_DAP.py")
    spec = importlib.util.spec_from_file_location("zhc_gate_p2_dap", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def 读包清单():
    with io.open(包清单, encoding="utf-8") as f:
        return json.load(f)


def 主流程():
    os.makedirs(证据目录, exist_ok=True)
    t0 = time.time()

    # ---------- A 扩展清单
    清单 = None
    try:
        清单 = 读包清单()
        记("A", "package.json 可解析", True, "%d 字节" % os.path.getsize(包清单))
    except Exception as e:
        记("A", "package.json 可解析", False, repr(e))
    版本 = (清单 or {}).get("version", "")
    记("A", "扩展版本", 版本 == 期望版本, "version=%s（期望 %s）" % (版本, 期望版本))

    贡献 = (清单 or {}).get("contributes") or {}
    调试项 = (贡献.get("debuggers") or [])
    首调试 = 调试项[0] if 调试项 else {}
    属性 = (((首调试.get("configurationAttributes") or {}).get("launch") or {}).get("properties") or {})
    初始配置 = (首调试.get("initialConfigurations") or [])
    片段 = (首调试.get("configurationSnippets") or [])
    初始0 = 初始配置[0] if 初始配置 else {}

    # ---------- B 调试贡献点
    记("B", "debuggers 声明 1 项", len(调试项) == 1, "共 %d 项" % len(调试项))
    记("B", "type/label 合法", 首调试.get("type") == "zhc" and bool(首调试.get("label")),
        "type=%s label=%s" % (首调试.get("type"), 首调试.get("label")))
    记("B", "languages 含 zhc", "zhc" in (首调试.get("languages") or []),
        str(首调试.get("languages")))
    记("B", "launch.required 含 source",
        "source" in (((首调试.get("configurationAttributes") or {}).get("launch") or {}).get("required") or []),
        "properties=%s" % list(属性.keys()))
    记("B", "launch 参数含 source/cwd", {"source", "cwd"} <= set(属性.keys()),
        "source 默认 %s" % 属性.get("source", {}).get("default"))
    记("B", "初始配置可用",
        初始0.get("type") == "zhc" and 初始0.get("request") == "launch"
        and bool(初始0.get("name")) and bool(初始0.get("source")),
        "name=%s source=%s" % (初始0.get("name"), 初始0.get("source")))
    片段体 = (片段[0].get("body") if 片段 else {}) or {}
    记("B", "配置片段 body 合法", 片段体.get("type") == "zhc" and bool(片段体.get("source")),
        "snippets=%d" % len(片段))

    # ---------- C 激活与设置
    激活 = (清单 or {}).get("activationEvents") or []
    记("C", "activationEvents 覆盖调试",
        "onDebug:zhc" in 激活 and "onDebugResolve:zhc" in 激活, "共 %d 项" % len(激活))
    设置项 = (((贡献.get("configuration") or {}).get("properties")) or {})
    记("C", "配置项 zhc.dapPath", "zhc.dapPath" in 设置项,
        "设置项共 %d 个" % len(设置项))

    # ---------- D 扩展脚本
    try:
        r = subprocess.run([NODE, "--check", 扩展脚本], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        记("D", "node --check 通过", r.returncode == 0,
           ((r.stderr or "").strip()[:160] or ("node=" + NODE)))
    except OSError as e:
        记("D", "node --check 通过", False, "node 不可用（%s）：%s" % (NODE, e))
    脚本 = io.open(扩展脚本, encoding="utf-8").read()
    记("D", "工厂已注册", 'registerDebugAdapterDescriptorFactory("zhc"' in 脚本,
        "解析函数 resolveDapAdapter=%s" % ("resolveDapAdapter" in 脚本))
    记("D", "配置提供者已注册", 'registerDebugConfigurationProvider("zhc"' in 脚本,
        "resolveDebugConfiguration=%s" % ("resolveDebugConfiguration" in 脚本))
    记("D", "适配器候选路径含 zhc-dap", '"zhc-dap"' in 脚本 and "zhc_dap.py" in 脚本,
        "候选目录已内置")
    记("D", "ZHC_HOME 透传", 'env.ZHC_HOME' in 脚本, "调试构建可定位内核")

    # ---------- E 随包一致性
    if os.path.exists(随包适配器) and os.path.exists(源适配器):
        a, b = sha256(随包适配器), sha256(源适配器)
        记("E", "随包适配器与源件逐字节一致", a == b, "%s vs %s" % (a[:16], b[:16]))
    else:
        记("E", "随包适配器与源件逐字节一致", False, "缺失：%s" % (
            "随包" if not os.path.exists(随包适配器) else "源件"))

    # ---------- F 发布包
    if os.path.exists(VSIX):
        记("F", "vsix 存在", True, "%d 字节" % os.path.getsize(VSIX))
        try:
            名 = zipfile.ZipFile(VSIX).namelist()
            记("F", "vsix 内含随包适配器", "extension/zhc-dap/zhc_dap.py" in 名, "共 %d 条目" % len(名))
            记("F", "vsix 内含扩展脚本", "extension/src/extension.js" in 名,
                "package.json：%s" % ("extension/package.json" in 名))
            脏 = [x for x in 名 if "_bak" in x or "__pycache__" in x or x.endswith(".pyc") or x.startswith("extension/历史产物")]
            记("F", "vsix 无备份/缓存残留", not 脏, "命中 %s" % 脏[:3])
        except Exception as e:
            记("F", "vsix 内含随包适配器", False, repr(e))
    else:
        记("F", "vsix 存在", False, VSIX)

    # ---------- G IDE 时序（按 VS Code 真实顺序）
    dap = 加载DAP门禁()
    样本 = dap.写样本()
    源码 = 样本["s1_整数.zc"]
    断点行 = 3
    客户端 = dap.DAP客户端([sys.executable, "-X", "utf8", 源适配器])
    会话明细 = {"顺序": [], "栈帧": None, "变量": [], "单步行": None}
    try:
        初始化 = 客户端.请求("initialize", {"clientID": "vscode", "adapterID": "zhc",
                                       "linesStartAt1": True, "columnsStartAt1": True,
                                       "pathFormat": "path"})
        客户端.等事件("initialized", 超时=10)
        启动 = 客户端.请求("launch", {"source": 源码, "cwd": os.path.dirname(源码)})
        设断点 = 客户端.请求("setBreakpoints", {"source": {"path": 源码},
                                          "breakpoints": [{"line": 断点行}]})
        客户端.请求("configurationDone", {})
        会话明细["顺序"] = ["initialize", "launch", "setBreakpoints", "configurationDone"]
        记("G", "launch 先于 setBreakpoints", (启动 or {}).get("success") is True,
            "setBreakpoints 应答断点数 %d" % len(((设断点 or {}).get("body") or {}).get("breakpoints") or []))

        停止 = 客户端.等事件("stopped", 超时=40)
        记("G", "断点命中", 停止 is not None,
            "reason=%s" % ((停止 or {}).get("body") or {}).get("reason"))

        帧 = 客户端.请求("stackTrace", {"threadId": 1})
        栈 = ((帧 or {}).get("body") or {}).get("stackFrames") or []
        会话明细["栈帧"] = 栈[0] if 栈 else None
        行号 = (栈[0] or {}).get("line") if 栈 else None
        记("G", "栈帧行号为中文源码行", 行号 == 断点行, "line=%s 期望 %s" % (行号, 断点行))
        源路径 = (((栈[0] or {}).get("source") or {}).get("path")) if 栈 else None
        记("G", "栈帧 source 指回中文源码",
           源路径 and os.path.normcase(os.path.abspath(源路径)) == os.path.normcase(os.path.abspath(源码)),
           源路径 or "")

        变量 = 客户端.请求("variables", {"variablesReference": 1})
        列表 = ((变量 or {}).get("body") or {}).get("variables") or []
        会话明细["变量"] = 列表
        中文名 = [v for v in 列表 if re.search(r"[\u4e00-\u9fff]", v.get("name") or "")]
        记("G", "变量面板含中文变量名", bool(中文名),
            "变量 %d 个，如 %s" % (len(列表), [(v.get("name"), v.get("value")) for v in 中文名[:3]]))

        客户端.请求("next", {"threadId": 1})
        停止2 = 客户端.等事件("stopped", 超时=40)
        帧2 = 客户端.请求("stackTrace", {"threadId": 1})
        栈2 = ((帧2 or {}).get("body") or {}).get("stackFrames") or []
        行2 = (栈2[0] or {}).get("line") if 栈2 else None
        会话明细["单步行"] = 行2
        记("G", "单步严格前进", 停止2 is not None and 行2 == 断点行 + 1,
            "第 %s 行 → 第 %s 行" % (行号, 行2))

        客户端.请求("continue", {"threadId": 1})
        结束 = 客户端.等事件("terminated", 超时=40)
        记("G", "continue 到结束", 结束 is not None, "收到 terminated")
    except Exception as e:
        记("G", "IDE 时序端到端", False, repr(e))
    finally:
        try:
            客户端.请求("disconnect", {})
        except Exception:
            pass
        try:
            客户端.关闭()
        except Exception:
            pass

    # ---------- H 文档同步
    readme = io.open(os.path.join(扩展目录, "README.md"), encoding="utf-8").read()
    changelog = io.open(os.path.join(扩展目录, "CHANGELOG.md"), encoding="utf-8").read()
    记("H", "README 记录调试用法", "0.2.9 变更" in readme and "中文调试" in readme,
        "README %d 字节" % len(readme.encode("utf-8")))
    记("H", "README 记录 zhc.dapPath", "`zhc.dapPath`" in readme, "设置项表已含适配器路径")
    记("H", "CHANGELOG 记录 0.2.9", "## [0.2.9] - 2026-11-16" in changelog,
        "CHANGELOG %d 字节" % len(changelog.encode("utf-8")))
    记("H", "安装指引指向当前包", "0.2.9.vsix" in readme, "安装命令版本已对齐")

    通过 = sum(1 for x in 结果 if x["通过"])
    总数 = len(结果)
    结论 = "PASS" if 通过 == 总数 else "FAIL"
    报告 = {"工具": "zhc P2 IDE 调试接入门禁", "版本": "1.0", "结论": 结论,
            "通过": 通过, "总数": 总数, "耗时秒": round(time.time() - t0, 1),
            "扩展目录": 扩展目录, "vsix": VSIX, "期望版本": 期望版本,
            "会话明细": 会话明细, "明细": 结果}
    with open(报告路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump(报告, f, ensure_ascii=False, indent=1)
    print("\n汇总：%s  %d/%d  耗时 %.1fs  报告 %s" % (结论, 通过, 总数, time.time() - t0, 报告路径))
    return 0 if 结论 == "PASS" else 1


if __name__ == "__main__":
    sys.exit(主流程())
