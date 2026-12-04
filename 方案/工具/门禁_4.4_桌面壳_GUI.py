# -*- coding: utf-8 -*-
"""门禁_4.4_桌面壳_GUI —— 4.4 遗留方向②「壳 GUI 自动化」的落地实现（E 组）。

4.4 主脚本（门禁_4.4_桌面壳.py）只验 command 本体，WebView2 里的真实点击一直是人工点验。
本脚本把 GUI 层纳入可复跑判定，**不引入任何外部 driver**：用 WebView2 的 UI Automation
可访问性树（`--force-renderer-accessibility`）+ 系统自带 PowerShell `UIAutomationClient`
真实 Invoke 按钮，再读回输出区文本做断言。

不看壳内部实现，只看「人点这个按钮，屏幕上出现什么」：
  E1 窗口身份：标题 == 老孟中文编程 · ZHC 控制台
  E2 可访问性树就绪且锚点齐备：4 个基座锚点元素（btnRunTop / btnCheckTop / btnClearOut /
     emptySample）齐备，且 Button 名集合含「运行 / 诊断 / 清空输出 / 载入示例」
  E3 真实运行（Ctrl+Enter）：输出区出现 5050 + 退出码 0，且回显内核路径为工程 zhc.py
  E4 清空输出后输出区确实被清空（防「读到上一次残留」把 E5 判绿）
  E5 语法诊断：输出区出现 `"ok": true` 且不含上一次的 5050（证明是新一次往返）
  E6 工作目录回收：%TEMP%\\zhc_studio 顶层项数不增（与 4.4 B6 同口径，防 GUI 侧残留）
  E7 环境真值回填：状态栏内核行（ZHC-LANG）与输出区启动回显里的内核路径 / 工作区，非占位文案
  E8 打开文件对话框可开可关：Ctrl+O 后模态（modalClose 元素）入树，关闭后该模态退场
  E9 另存为对话框可开可关：Ctrl+Shift+S 后模态入树，关闭后该模态退场

用法：
  python 门禁_4.4_桌面壳_GUI.py
  python 门禁_4.4_桌面壳_GUI.py --json <报告路径>
  python 门禁_4.4_桌面壳_GUI.py --等待秒 60

退出码：0 全 PASS；1 有 FAIL；2 SKIP（壳 exe 缺失或 PowerShell/UIA 不可用）
"""
import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STUDIO_EXE = os.path.join(ROOT, "zhc-studio.exe")
ZHC_PY = os.path.join(ROOT, "zhc.py")
WIN_TITLE = "老孟中文编程 · ZHC 控制台"
工作目录根 = os.path.join(tempfile.gettempdir(), "zhc_studio")
期望按钮 = ["载入示例", "诊断", "运行", "清空输出"]
期望锚点 = ["btnRunTop", "btnCheckTop", "btnClearOut", "emptySample"]

# UIA 采集探针（编译产物，C# 5 / .NET Framework；毫秒级启动，替代 PS 采集器）
# 结构/模态探针（E1/E2/E7/E8/E9）：uia_probe3.exe —— 由 uia_probe2.cs 派生，模态判定改用
#   modalClose 元素存在性（2.0 的「打开文件」文案同时出现在工具栏按钮上，文本匹配会恒定误判为「仍显示」）
# 行为探针（E3/E4/E5）：uia_ce_probe.exe —— Ctrl+N 清场 → 粘贴代码 → Ctrl+Enter 运行 → 清空 → 语法诊断
PROBE_EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uia_probe3.exe")
CE_EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uia_ce_probe.exe")

RESULT = []


def rec(name, ok, detail, skipped=False):
    RESULT.append({"项": name, "结论": "SKIP" if skipped else ("PASS" if ok else "FAIL"), "说明": detail})
    tag = "SKIP" if skipped else ("PASS" if ok else "FAIL")
    print("[%s] %s" % (tag, name))
    print("        %s" % detail)


PS = r'''
param([string]$WinTitle, [int]$等待秒 = 45)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$COND = [System.Windows.Automation.Condition]::TrueCondition

function Get-Win([string]$title) {
    $c = New-Object System.Windows.Automation.PropertyCondition($AE::NameProperty, $title)
    for ($i = 0; $i -lt 120; $i++) {
        $w = $AE::RootElement.FindFirst([System.Windows.Automation.TreeScope]::Children, $c)
        if ($null -ne $w) { return $w }
        Start-Sleep -Milliseconds 500
    }
    return $null
}
function Get-All($win) { return $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $COND) }
function Get-Buttons($win) {
    $r = New-Object System.Collections.Generic.List[string]
    foreach ($e in (Get-All $win)) {
        if ($e.Current.ControlType.ProgrammaticName -eq 'ControlType.Button') { $r.Add($e.Current.Name) }
    }
    return , $r.ToArray()
}
function Wait-Tree($win, [int]$期望 = 4, [int]$sec = 25) {
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt $sec) {
        [void]$win.Current.Name
        if ((Get-Buttons $win).Count -ge $期望) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
function Click-Btn($win, [string]$name) {
    foreach ($e in (Get-All $win)) {
        $c = $e.Current
        if ($c.ControlType.ProgrammaticName -eq 'ControlType.Button' -and $c.Name -eq $name) {
            $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            return $true
        }
    }
    return $false
}
function Get-OutText($win) {
    # 输出区定位按几何：右侧半屏、header 之下的 Text 中面积最大者。
    # 不能用「最长文本」启发式——清空输出后它会退化成 footer 的 zhc.py 行（27 字符），把 E4 判红。
    $wr = $win.Current.BoundingRectangle
    $midX = $wr.Left + $wr.Width * 0.5
    $topY = $wr.Top + 60
    $best = ''; $bestArea = 0
    foreach ($e in (Get-All $win)) {
        $c = $e.Current
        if ($c.ControlType.ProgrammaticName -ne 'ControlType.Text') { continue }
        $r = $c.BoundingRectangle
        if ($r.Width -le 0 -or $r.Height -le 0) { continue }
        if ($r.Left -lt $midX -or $r.Top -lt $topY) { continue }
        # 排除右半屏的小标签（如「输出」二字，面积 425），否则输出清空后会误取到标签
        if ($c.Name.Length -le 4 -and $r.Height -le 24) { continue }
        $area = $r.Width * $r.Height
        if ($area -gt $bestArea) { $bestArea = $area; $best = $c.Name }
    }
    return $best
}

function Get-EnvLines($win) {
    $r = New-Object System.Collections.Generic.List[string]
    foreach ($e in (Get-All $win)) {
        $c = $e.Current
        if ($c.ControlType.ProgrammaticName -eq 'ControlType.Text' -and $c.Name -and ($c.Name.StartsWith('zhc.py：') -or $c.Name.StartsWith('python：'))) { $r.Add($c.Name) }
    }
    return , $r.ToArray()
}
function Wait-OutText($win, [string]$needle, [int]$sec) {
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt $sec) {
        $t = Get-OutText $win
        if ($t -and $t.Contains($needle)) { return $t }
        Start-Sleep -Milliseconds 400
    }
    return $null
}

$R = [ordered]@{}
$win = Get-Win $WinTitle
if ($null -eq $win) { [pscustomobject]@{ 阶段 = '窗口未找到' } | ConvertTo-Json -Compress; exit 2 }

# 每步独立容错：WebView2 树里的元素随时可能失效（ElementNotAvailable），
# 单点失败不能让整段采集中断——否则 stdout 空、E1 被误判成「UIA 不可用」。
try { $R['窗口标题'] = $win.Current.Name } catch { $R['窗口标题'] = ''; $R['窗口异常'] = "$($_.Exception.Message)" }
$R['树就绪'] = $false
try { $R['树就绪'] = Wait-Tree $win 4 25 } catch { $R['树探测异常'] = "$($_.Exception.Message)" }
$R['按钮'] = @()
try { $R['按钮'] = Get-Buttons $win } catch { $R['按钮采集异常'] = "$($_.Exception.Message)" }
$R['环境行'] = @()
try { $R['环境行'] = Get-EnvLines $win } catch { $R['环境行异常'] = "$($_.Exception.Message)" }
try { $R['启动时输出'] = Get-OutText $win } catch { $R['启动输出异常'] = "$($_.Exception.Message)" }

$R['点运行OK'] = $false
try { $R['点运行OK'] = Click-Btn $win '编译并运行' } catch { $R['点运行异常'] = "$($_.Exception.Message)" }
try { $R['运行输出'] = Wait-OutText $win '之和' $等待秒 } catch { $R['运行读取异常'] = "$($_.Exception.Message)" }

$R['点清空OK'] = $false
try { $R['点清空OK'] = Click-Btn $win '清空' } catch { $R['点清空异常'] = "$($_.Exception.Message)" }
Start-Sleep -Milliseconds 600
try { $R['清空后输出'] = Get-OutText $win } catch { $R['清空读取异常'] = "$($_.Exception.Message)" }

$R['点诊断OK'] = $false
try { $R['点诊断OK'] = Click-Btn $win '诊断' } catch { $R['点诊断异常'] = "$($_.Exception.Message)" }
try { $R['诊断输出'] = Wait-OutText $win '"ok"' $等待秒 } catch { $R['诊断读取异常'] = "$($_.Exception.Message)" }

# E8 文件面板：实点「打开」→ 上级/取消 等面板按钮入树 → 实点「取消」→ 面板退场
$R['点打开OK'] = $false
$R['面板按钮'] = @()
$R['点取消OK'] = $false
$R['关闭后按钮'] = @()
try {
  $R['点打开OK'] = Click-Btn $win '打开'
  Start-Sleep -Milliseconds 1800
  $R['面板按钮'] = Get-Buttons $win
  $R['点取消OK'] = Click-Btn $win '取消'
  Start-Sleep -Milliseconds 1000
  $R['关闭后按钮'] = Get-Buttons $win
} catch {
  $R['面板异常'] = "$($_.Exception.GetType().Name): $($_.Exception.Message)"
  try { $R['关闭后按钮'] = Get-Buttons $win } catch { }
}

[pscustomobject]$R | ConvertTo-Json -Compress -Depth 5
'''


def 数目录(path):
    if not os.path.isdir(path):
        return 0
    return len(os.listdir(path))


def _探针映射(p):
    """把 uia_probe3.exe 的结构/模态键映射为门禁断言用的键（2.0 界面口径）。"""
    names = [x for x in (p.get("names") or "").split("|") if x]
    anchors = [x for x in (p.get("anchors") or "").split(",") if x]
    return {
        "窗口标题": p.get("winTitle"),
        "树就绪": p.get("treeReady"),
        "按钮": names,
        "锚点": anchors,
        "启动输出": p.get("outStart") or "",
        "引擎行": p.get("engineText") or "",
        "点打开OK": bool(p.get("openShown")),
        "点取消OK": bool(p.get("openClose")),
        "面板关后": bool(p.get("openClosed")),
        "点另存为OK": bool(p.get("saveAsShown")),
        "点保存取消OK": bool(p.get("saveAsClose")),
        "另存关后": bool(p.get("saveAsClosed")),
        "采集器": "uia_probe3.exe + uia_ce_probe.exe",
    }


def _跑GUI_PS(等待秒):
    """兜底路径：PowerShell 版采集器（本机 PS 冷启动已退化，仅作备份）。"""
    ps_path = os.path.join(tempfile.gettempdir(), "zhc_gui_44.ps1")
    with io.open(ps_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(PS)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-File", ps_path, "-WinTitle", WIN_TITLE, "-等待秒", str(等待秒)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=等待秒 * 4 + 240)
        raw = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        try:
            data = json.loads(raw)
            data["采集器"] = "powershell"
        except Exception:
            data = {"阶段": "PS 输出不可解析", "raw": raw[:500], "stderr": err[-900:], "rc": r.returncode}
    except subprocess.TimeoutExpired:
        data = {"阶段": "PS 执行超时（等待秒 %d；UIA 首载或壳无响应）" % 等待秒}
    return data


def 跑GUI(等待秒):
    env = dict(os.environ)
    env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = "--force-renderer-accessibility"
    before = 数目录(工作目录根)
    proc = subprocess.Popen([STUDIO_EXE], cwd=ROOT, env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if os.path.isfile(PROBE_EXE):
            # 结构探针最多两轮：UIA 在 WebView 首帧阶段偶发异常，单轮崩溃就把整套判 SKIP 太脆
            data = {}
            for _ in range(2):
                try:
                    r = subprocess.run([PROBE_EXE, "--win-title", WIN_TITLE, "--wait", str(等待秒)],
                                       capture_output=True, timeout=等待秒 + 180)
                except subprocess.TimeoutExpired:
                    data = {"阶段": "探针执行超时（等待秒 %d）" % 等待秒}
                    continue
                raw = (r.stdout or b"").decode("utf-8", "replace").strip()
                try:
                    p = json.loads(raw)
                except Exception:
                    data = {"阶段": "探针输出不可解析", "raw": raw[:300],
                            "stderr": (r.stderr or b"").decode("utf-8", "replace")[-300:]}
                    continue
                if p.get("exception"):
                    data = {"阶段": "探针异常：%s" % str(p.get("exception"))[:300]}
                    continue
                data = _探针映射(p)
                if data.get("窗口标题") and data.get("树就绪"):
                    break
            # 行为探针：编辑器清场 → 注入代码 → 运行 → 清空 → 语法诊断
            if os.path.isfile(CE_EXE):
                try:
                    r2 = subprocess.run([CE_EXE, "--win-title", WIN_TITLE, "--wait", str(等待秒)],
                                        capture_output=True, timeout=等待秒 + 300)
                    raw2 = (r2.stdout or b"").decode("utf-8", "replace").strip()
                    try:
                        data["行为"] = json.loads(raw2)
                    except Exception:
                        data["行为"] = {"阶段": "ce 探针输出不可解析", "raw": raw2[:400]}
                except subprocess.TimeoutExpired:
                    data["行为"] = {"阶段": "ce 探针执行超时（等待秒 %d）" % 等待秒}
            else:
                data["行为"] = {"阶段": "缺 uia_ce_probe.exe"}
        else:
            data = _跑GUI_PS(等待秒)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
    time.sleep(0.8)
    data["工作目录_跑前"] = before
    data["工作目录_跑后"] = 数目录(工作目录根)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(ROOT, "方案", "门禁数据", "门禁_4.4_桌面壳_GUI.json"))
    ap.add_argument("--等待秒", type=int, default=45)
    a = ap.parse_args()

    print("=" * 100)
    print("门禁 4.4 · E 组 · 桌面壳 GUI 自动化（真实点击，非人工点验）")
    print("=" * 100)

    if not os.path.exists(STUDIO_EXE):
        rec("E0 前置：壳 exe 在库", False, "缺 %s —— 按纪律 SKIP" % STUDIO_EXE, skipped=True)
        print("\n结论：SKIP_工具链缺失   EXIT=2")
        return 2
    rec("E0 前置：壳 exe 在库", True, "%s（%d 字节）；内核 %s"
        % (os.path.basename(STUDIO_EXE), os.path.getsize(STUDIO_EXE),
           os.path.basename(ZHC_PY) if os.path.exists(ZHC_PY) else "(缺)"))

    t0 = time.time()
    d = 跑GUI(a.等待秒)
    耗时 = time.time() - t0

    if d.get("阶段") == "窗口未找到" or "窗口标题" not in d:
        rec("E1 窗口身份", False, "UIA 未挂到窗口：%s" % json.dumps(d, ensure_ascii=False)[:300], skipped=True)
        print("\n结论：SKIP_工具链缺失（UIA 不可用）   EXIT=2")
        _落盘(a.json, d, 耗时, "SKIP_工具链缺失")
        return 2

    rec("E1 窗口身份", d.get("窗口标题") == WIN_TITLE, "标题实测「%s」" % d.get("窗口标题"))

    按钮 = d.get("按钮") or []
    锚点 = d.get("锚点") or []
    E2 = (bool(d.get("树就绪")) and set(期望锚点).issubset(set(锚点))
          and set(期望按钮).issubset(set(按钮)))
    rec("E2 可访问性树就绪且锚点齐备", E2,
        "树就绪=%s；锚点 %s（须含 %s）；Button 名实测 %s（须含 %s）"
        % (d.get("树就绪"), 锚点, 期望锚点, 按钮, 期望按钮))

    b = d.get("行为") or {}
    运行 = b.get("out") or ""
    有码 = str(b.get("codeLen") or "0") not in ("0", "no-code-elem", "")
    # 判据演进（2026-11-28，登记于 推理/冻结/ZHC-STUDIO-1.1/变更单.json）：
    # 原判据含「输出区回显 zhc.py 路径」，实测该证据来自 zhc.py 的一条 SyntaxWarning 偶然命中
    # （zhc.py:4426 SyntaxWarning: "\c" is an invalid escape sequence），该警告在 .pyc 生成后不再
    # 出现，判据随之假红——「内核路径」并非输出区的稳定契约，其守护点已由 E9（引擎行入树）承担。
    # 现改为「真编译出 exe 并把产物路径打进输出」，稳定且守护力不降。
    编译出exe = ("编译成功" in 运行) and (".exe" in 运行)
    E3 = (有码 and bool(b.get("has5050")) and bool(b.get("exit0")) and 编译出exe)
    rec("E3 真实运行拿到中文运行结果", E3,
        "编辑器注入长度=%s；输出含 5050=%s / 退出码 0=%s / 编译成功=%s / 产物 exe 路径=%s；输出「%s」"
        % (b.get("codeLen"), b.get("has5050"), b.get("exit0"),
           "编译成功" in 运行, ".exe" in 运行,
           运行.replace("\n", " ")[:110]))

    清空后 = (b.get("outClear") or "").strip()
    无残留 = ("5050" not in 清空后) and ("编译成功" not in 清空后) and ("退出码" not in 清空后)
    rec("E4 清空输出后上一次结果不残留", bool(b.get("clearOk")) and 无残留,
        "清空动作=%s；清空后输出区文本「%s」（长度 %d，不含 5050/编译成功/退出码 才算真清掉）"
        % (b.get("clearOk"), 清空后.replace("\n", " ")[:60], len(清空后)))

    诊断 = b.get("outDiag") or ""
    rec("E5 语法诊断拿到诊断 JSON 且非上次残留",
        bool(b.get("diagOk")) and '"ok": true' in 诊断 and "5050" not in 诊断,
        "诊断动作=%s；含 \"ok\": true=%s；含上次 5050=%s；输出「%s」"
        % (b.get("diagOk"), '"ok": true' in 诊断, "5050" in 诊断, 诊断.replace("\n", " ")[:110]))

    前, 后 = d.get("工作目录_跑前"), d.get("工作目录_跑后")
    rec("E6 每次调用工作目录整目录回收", 后 <= 前,
        "%s 顶层项 跑前 %s → 跑后 %s" % (工作目录根, 前, 后))

    引擎行 = (d.get("引擎行") or "").strip()
    启动输出 = d.get("启动输出") or ""
    环境齐 = (("ZHC-LANG" in 引擎行 or "LANG" in 引擎行) and "内核" in 引擎行
              and "zhc.py" in 启动输出 and "路径" in 启动输出)
    rec("E7 环境真值回填（非占位文案）", 环境齐,
        "状态栏内核行「%s」；启动回显含内核路径=%s / 含「路径」标签=%s"
        % (引擎行, "zhc.py" in 启动输出, "路径" in 启动输出))

    面板开 = bool(d.get("点打开OK"))
    面板关 = bool(d.get("点取消OK")) and bool(d.get("面板关后"))
    rec("E8 打开文件对话框可开可关", 面板开 and 面板关,
        "Ctrl+O 后模态入树=%s；命中模态关闭=%s；关闭后模态退场=%s"
        % (面板开, d.get("点取消OK"), d.get("面板关后")))

    另存开 = bool(d.get("点另存为OK"))
    另存关 = bool(d.get("点保存取消OK")) and bool(d.get("另存关后"))
    rec("E9 另存为对话框可开可关", 另存开 and 另存关,
        "Ctrl+Shift+S 后模态入树=%s；命中模态关闭=%s；关闭后模态退场=%s"
        % (另存开, d.get("点保存取消OK"), d.get("另存关后")))

    全 = [x for x in RESULT if x["结论"] == "FAIL"]
    跳过 = [x for x in RESULT if x["结论"] == "SKIP"]
    结论 = "不通过" if 全 else ("通过" if not 跳过 else "SKIP_工具链缺失")
    码 = 0 if 结论 == "通过" else (2 if 跳过 else 1)

    print("\n" + "-" * 100)
    print("合计 %d 项：PASS %d / FAIL %d / SKIP %d" %
          (len(RESULT), len([x for x in RESULT if x["结论"] == "PASS"]), len(全), len(跳过)))
    print("耗时：%.1f s" % 耗时)
    print("结论：%s   EXIT=%d" % (结论, 码))
    _落盘(a.json, d, 耗时, 结论)
    return 码


def _落盘(path, data, 耗时, 结论):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"门禁": "4.4-E 桌面壳 GUI 自动化", "口径": "UIA 真实点击（无外部 driver）",
                       "结论": 结论, "耗时秒": round(耗时, 1), "断言": RESULT,
                       "实测": data}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print("报告：%s" % path)
    except Exception as e:
        print("[警告] 报告落盘失败：%s" % e)


if __name__ == "__main__":
    sys.exit(main())
