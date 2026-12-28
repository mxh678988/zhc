# -*- coding: utf-8 -*-
"""4.2 门禁：ASTRO-1.0（页面→Astro 源/站） + MCP-2.0（无状态智能体协议）。

跑法：python 门禁_4.2.py
退出码：0 全绿；1 存在红项。
产物：门禁证据/第4级/门禁_4.2_报告.json

铁律：门禁只认「真实产物」。Astro 一组必须真跑一次 npm 构建并断言 dist/index.html；
MCP 一组必须真起子进程逐请求问，不接受「函数能导入」当通过。
"""
import io
import json
import os
import re
import subprocess
import sys
import time

根 = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
桥脚本 = os.path.join(根, "桥", "zhc_bridge.py")
MCP脚本 = os.path.join(根, "智能", "zhc_mcp_server.py")
工作 = os.path.join(根, "temp", "p42_gate", "gate42")
站目录 = os.path.join(工作, "site_gate")
os.makedirs(工作, exist_ok=True)

协议版本 = "2026-07-28"
元 = {"protocolVersion": 协议版本, "clientInfo": {"name": "gate42", "version": "1.0"}}

结果 = []


def 记(名, 通过, 说明=""):
    结果.append({"项": 名, "通过": bool(通过), "说明": 说明})
    print(("[绿] " if 通过 else "[红] ") + 名 + ("  " + 说明 if 说明 else ""))


def 读(p):
    return io.open(p, encoding="utf-8").read()


class 桥:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, 桥脚本], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def 调(self, 模块, 方法, 参数):
        报文 = json.dumps({"版本": "1.0", "模块": 模块, "方法": 方法, "参数": 参数},
                          ensure_ascii=False)
        self.p.stdin.write((报文 + "\n").encode("utf-8"))
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline().decode("utf-8"))

    def 关(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


class MCP:
    """一进程一管道：逐请求读写，模拟真实客户端（无握手、无会话）。"""

    def __init__(self):
        self.p = subprocess.Popen([sys.executable, MCP脚本], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.原文 = []

    def 发(self, 方法, 参数=None, 号=1, 带元=True):
        参 = dict(参数 or {})
        if 带元:
            参["_meta"] = dict(元)
        请求 = {"jsonrpc": "2.0", "id": 号, "method": 方法, "params": 参}
        self.p.stdin.write((json.dumps(请求, ensure_ascii=False) + "\n").encode("utf-8"))
        self.p.stdin.flush()
        行 = self.p.stdout.readline().decode("utf-8")
        self.原文.append(行)
        return json.loads(行) if 行.strip() else {}

    def 关(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


表IR = {"列": [{"名": "名称", "类型": "文本"}, {"名": "数量", "类型": "整数"}],
       "行": [["螺丝", 1200], ["螺帽", 800], ["垫片", 300]]}

页面IR = {
    "标题": "老孟硬件速览",
    "预设": "竖屏720x1280",
    "组件": [
        {"类型": "标题", "级别": 1, "文本": "老孟硬件速览"},
        {"类型": "文本", "文本": "容器查询与弹性字号，无像素断点。"},
        {"类型": "表格", "表": 表IR, "标题": "库存"},
        {"类型": "列表", "项": ["容器查询", "clamp 弹性字号", "auto-fit 自适应栅格"]},
    ],
}


def 找_node目录():
    """定位 Node.js 安装目录：ZHC_NODE 优先，其次 PATH，最后各盘 Program Files。

    本机按「工具链装非系统盘」的既有口径把 Node 装在 D 盘且未入系统 PATH，
    门禁不能因环境变量缺失就判红——此处自行探测，并把该目录前置注入子进程 PATH。
    """
    候选 = []
    环境 = os.environ.get("ZHC_NODE")
    if 环境:
        候选.append(环境)
    try:
        import shutil as _sh
        候选.append(_sh.which("node") or "")
    except (OSError, AttributeError):
        pass
    for 盘 in ("C:", "D:", "E:", "F:"):
        for 目录 in ("Program Files", "Program Files (x86)"):
            候选.append(os.path.join(盘 + os.sep, 目录, "nodejs", "node.exe"))
    for p in 候选:
        if p and os.path.isfile(p):
            return os.path.dirname(p)
    return None


_NODE目录 = 找_node目录()


def 子环境():
    """子进程环境：node 目录前置到 PATH，保证 npm.cmd / npx.cmd 能拉起 node。"""
    环境 = dict(os.environ)
    if _NODE目录:
        环境["PATH"] = _NODE目录 + os.pathsep + 环境.get("PATH", "")
    return 环境


def _命令(名):
    """优先给完整路径：subprocess 不经 shell，裸 "npm.cmd" 依赖 PATH+PATHEXT 解析。"""
    if _NODE目录:
        全 = os.path.join(_NODE目录, 名 + ".cmd")
        if os.path.isfile(全):
            return 全
    return 名 + ".cmd"


def 跑(cmd, cwd, 超时=300, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=超时, env=env)
    except subprocess.TimeoutExpired:
        return 124, "", "超时"
    except OSError as ex:
        return 125, "", str(ex)
    return (p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))


def 挤(r):
    return json.dumps(r, ensure_ascii=False)[:180]


# ================================================================ A 组：Astro
def astro组():
    b = 桥()
    try:
        单页 = os.path.join(工作, "单页.astro")
        r1 = b.调("页面", "导出astro", {"路径": 单页, "页面": 页面IR})
        记("A1.1 单页 astro 导出成功", r1.get("成功"),
          (r1.get("结果") or {}).get("模式", "") if r1.get("成功") else 挤(r1.get("错误")))

        r2 = b.调("页面", "导出astro站", {"目录": 站目录, "页面": 页面IR})
        记("A1.2 站点导出成功（三件源文件）",
          bool(r2.get("成功")) and (r2.get("结果") or {}).get("文件数") == 3,
          挤(r2.get("结果") or r2.get("错误")))

        件 = [os.path.join(站目录, "package.json"),
              os.path.join(站目录, "astro.config.mjs"),
              os.path.join(站目录, "src", "pages", "index.astro")]
        记("A1.3 磁盘实存三件", all(os.path.isfile(p) for p in 件),
          "；".join("%s=%d" % (os.path.basename(p), os.path.getsize(p))
                   for p in 件 if os.path.isfile(p)))

        包 = json.loads(读(件[0])) if os.path.isfile(件[0]) else {}
        依 = 包.get("dependencies") or {}
        记("A1.4 依赖仅 astro 且锁 5.18.2",
          list(依.keys()) == ["astro"] and 依.get("astro") == "5.18.2", 挤(依))
        记("A1.5 包名净化（纯 ASCII 小写）",
          bool(包.get("name")) and all(c.isascii() and (c.islower() or c.isdigit() or c in "._-")
                                       for c in 包["name"]), 包.get("name", ""))

        配 = 读(件[1]) if os.path.isfile(件[1]) else ""
        记("A1.6 配置 static 且零集成",
          "output: 'static'" in 配 and "integrations" not in 配, "")

        a = 读(件[2]) if os.path.isfile(件[2]) else ""
        记("A2.1 astro 以 frontmatter 开头", a.startswith("---\n"),
          a.split("\n")[1][:46] if a else "")
        记("A2.2 frontmatter 声明标题/视口宽/预设",
          "const 标题 = `老孟硬件速览`;" in a and "const 视口宽 = 720;" in a
          and "const 预设名 = `竖屏720x1280`;" in a, "")
        记("A2.3 无 <script>", "<script" not in a.lower(), "")
        记("A2.4 无 @media / link / @import",
          "@media" not in a and "<link" not in a and "@import" not in a, "")
        记("A2.5 三响应式原语齐备",
          all(k in a for k in ("clamp(", "container-type:inline-size", "repeat(auto-fit,minmax(")), "")
        记("A2.6 视觉宽度经 --vp:720px 落地", "--vp:720px" in a, "")
        记("A2.7 无像素宽度断点", re.search(r"@media[^{]*max-width:\s*\d+px", a) is None, "")
        记("A3.1 单页与站内页字节一致（同 IR 可复现）",
          os.path.isfile(单页) and 读(单页) == a,
          "%d vs %d" % (os.path.getsize(单页) if os.path.isfile(单页) else -1,
                        len(a.encode("utf-8"))))

        r3 = b.调("页面", "导出astro", {"路径": os.path.join(工作, "兼容.astro"), "表": 表IR})
        记("A4.1 表兼容模式导出成功", r3.get("成功"), 挤(r3.get("结果") or r3.get("错误")))

        坏 = {"标题": "越界", "组件": [{"类型": "跑马灯", "文本": "x"}]}
        r4 = b.调("页面", "导出astro", {"路径": os.path.join(工作, "坏.astro"), "页面": 坏})
        息 = 挤((r4.get("错误") or {}).get("信息", ""))
        记("A4.2 白名单越界按 E405 拒", (not r4.get("成功")) and "E405" in 息, 息)
        记("A4.3 越界不落盘", not os.path.isfile(os.path.join(工作, "坏.astro")), "")

        r5 = b.调("页面", "导出astro", {"路径": os.path.join(工作, "缺.astro")})
        记("A4.4 缺页面/表 按 B004 拒",
          (not r5.get("成功")) and (r5.get("错误") or {}).get("码") == "B004", 挤(r5.get("错误")))
    finally:
        b.关()

    # ---- 真构建：源文件长得对不算通过
    if not os.path.isdir(os.path.join(站目录, "node_modules")):
        码, 出, 错 = 跑([_命令("npm"), "i", "--prefer-offline", "--registry=https://registry.npmmirror.com/"],
                       站目录, 超时=600, env=子环境())
        记("A5.1 npm i 安装成功", 码 == 0, (错 or 出).strip().splitlines()[-1][:120] if (错 or 出) else "rc=%d" % 码)
    else:
        记("A5.1 npm i 安装成功", True, "node_modules 已存在，复用缓存")

    码, 出, 错 = 跑([_命令("npx"), "astro", "build"], 站目录, 超时=600, env=子环境())
    dist = os.path.join(站目录, "dist", "index.html")
    记("A5.2 astro build 成功", 码 == 0 and os.path.isfile(dist),
      ((错 or 出).strip().splitlines() or [""])[-1][:140])
    if os.path.isfile(dist):
        h = 读(dist)
        记("A5.3 构建产物无 <script>/<link>", "<script" not in h.lower() and "<link" not in h, "")
        记("A5.4 构建产物无 @media", "@media" not in h, "")
        记("A5.5 构建产物保留响应式三原语",
          all(k in h for k in ("clamp(", "container-type", "repeat(auto-fit,minmax(")), "")
        记("A5.6 构建产物视口 width=720", 'width=720' in h, "")
        记("A5.7 表格行数=4（含表头）", h.count("<tr>") == 4, "tr=%d" % h.count("<tr>"))
        记("A5.8 构建产物字节数记录", True, "%d 字节" % os.path.getsize(dist))
    else:
        for 后 in ["A5.3", "A5.4", "A5.5", "A5.6", "A5.7"]:
            记(后 + " 构建产物断言", False, "dist/index.html 不存在")


# ================================================================ M 组：MCP 2026-07-28
源 = ("定义 t 为 表\n"
     "造列(t, \"名称\", 文本)\n"
     "定义 r 为 记录\n"
     "置元素(r, \"名称\", \"螺丝\")\n"
     "追加(t, r)\n"
     "输出 转JSON(t)\n")


def mcp组():
    c = MCP()
    try:
        鉴 = c.发("server/discover", {}, 号=0)
        记("M1.1 无 initialize 直接 server/discover 成功",
          (鉴.get("result") or {}).get("protocolVersion") == 协议版本, "")
        能 = (鉴.get("result") or {}).get("capabilities") or {}
        记("M1.2 能力面含 tools 与 tasks 扩展",
          "tools" in 能 and "tasks" in 能 and "io.modelcontextprotocol/tasks" in (能.get("extensions") or []),
          挤(能))
        记("M1.3 显式声明 roots/sampling/logging 已废弃",
          set(能.get("deprecated") or []) == {"roots", "sampling", "logging"}, "")
        记("M1.4 serverInfo 版本 2.1.0",
          ((鉴.get("result") or {}).get("serverInfo") or {}).get("version") == "2.1.0", "")

        列1 = c.发("tools/list", {}, 号=1)
        列2 = c.发("tools/list", {}, 号=2)
        具 = (列1.get("result") or {}).get("tools") or []
        名序 = [t["name"] for t in 具]
        记("M2.1 tools/list 无需握手即可用", len(具) == 7, ",".join(名序))
        记("M2.2 顺序确定（两次一致，保 prompt cache）",
          名序 == [t["name"] for t in ((列2.get("result") or {}).get("tools") or [])]
          and 名序 == sorted(名序), "")
        记("M2.3 列表带 ttlMs 与 cacheScope",
          (列1.get("result") or {}).get("ttlMs") == 60000
          and (列1.get("result") or {}).get("cacheScope") == "global", "")
        记("M2.4 每个工具有 inputSchema 与 description",
          all(t.get("inputSchema", {}).get("type") == "object" and t.get("description") for t in 具), "")

        r = c.发("tools/call", {"name": "zhc.诊断", "arguments": {"源码": 源}}, 号=3)
        记("M3.1 读类工具无确认直接完成",
          (r.get("result") or {}).get("resultType") == "complete", "")
        文0 = (((r.get("result") or {}).get("content") or [{}])[0]).get("text", "")
        记("M3.2 诊断返回 JSON 且 ok=true", '"ok": true' in 文0, 文0[:80])

        # 编辑面（与 IDE 扩展 0.2.8 同源）：格式化 / 跳转定义
        缩样本 = ("函数 加(甲:整数, 乙:整数) 返回 整数\n"
                   "输出 甲\n"
                   "如果 甲 > 0 则\n"
                   "输出 甲\n"
                   "否则\n"
                   "输出 乙\n"
                   "结束\n"
                   "结束\n")
        r = c.发("tools/call", {"name": "zhc.格式化", "arguments": {"源码": 缩样本}}, 号=14)
        文格 = (((r.get("result") or {}).get("content") or [{}])[0]).get("text", "")
        格行 = 文格.splitlines()
        is格 = bool(格行) and (
            格行[0] == "函数 加(甲:整数, 乙:整数) 返回 整数"
            and len(格行) > 4 and 格行[1] == " " * 4 + "输出 甲"
            and 格行[2] == " " * 4 + "如果 甲 > 0 则"
            and 格行[3] == " " * 8 + "输出 甲"
            and 格行[4] == " " * 4 + "否则"
            and 格行[6] == " " * 4 + "结束"
            and 格行[7] == "结束")
        记("M3.3 zhc.格式化 只改行首空白且按块分层",
          (r.get("result") or {}).get("resultType") == "complete" and is格, repr(文格[:120]))

        r = c.发("tools/call", {"name": "zhc.定义",
                                "arguments": {"源码": 缩样本, "行": 1, "列": 4}}, 号=15)
        文定 = (((r.get("result") or {}).get("content") or [{}])[0]).get("text", "")
        记("M3.4 zhc.定义 命中函数定义点并回传 1-based 位置",
          '"命中": true' in 文定 and '"名": "加"' in 文定
          and '"行": 1' in 文定 and '"类别": "函数"' in 文定, 文定[:120])

        r = c.发("tools/call", {"name": "zhc.运行", "arguments": {"源码": 源}}, 号=4)
        需 = (r.get("result") or {}).get("inputRequests") or []
        记("M4.1 副作用工具首次返回 input_required（MRTR）",
          (r.get("result") or {}).get("resultType") == "input_required" and len(需) == 1, "")
        记("M4.2 确认项带 id/kind/prompt/target",
          all(k in (需[0] if 需 else {}) for k in ("id", "kind", "prompt", "target")), "")
        记("M4.3 带 requestState 供重试还原",
          bool((r.get("result") or {}).get("requestState")), "")

        r = c.发("tools/call", {"name": "zhc.运行", "arguments": {"源码": 源},
                                "inputResponses": {"确认": True}}, 号=5)
        记("M4.4 携 inputResponses 重试后完成（MRTR 闭环）",
          (r.get("result") or {}).get("resultType") == "complete"
          and not (r.get("result") or {}).get("isError"), "")
        记("M4.5 重试结果含真实程序输出", "\"螺丝\"" in ((((r.get("result") or {}).get("content") or [{}])[0]).get("text", "")), "")

        r = c.发("tools/call", {"name": "zhc.运行", "arguments": {"源码": 源},
                                "inputResponses": {"确认": False}}, 号=6)
        记("M4.6 否认后仍停在 input_required（不执行）",
          (r.get("result") or {}).get("resultType") == "input_required", "")

        r = c.发("tasks/create", {"name": "zhc.手册", "arguments": {}}, 号=7)
        tid = (r.get("result") or {}).get("taskId")
        记("M5.1 tasks/create 建任务", bool(tid) and (r.get("result") or {}).get("status") == "working", tid or "")
        态 = ""
        for _ in range(60):
            time.sleep(0.4)
            g = c.发("tasks/get", {"taskId": tid}, 号=8)
            态 = (g.get("result") or {}).get("status") or ""
            if 态 in ("completed", "failed"):
                break
        记("M5.2 tasks/get 轮询至完成", 态 == "completed", 态)
        记("M5.3 任务带真实结果", "内置函数" in json.dumps(
            ((g.get("result") or {}).get("result") or ""), ensure_ascii=False)[:4000], "")

        u = c.发("tasks/update", {"taskId": tid, "result": "门禁改写"}, 号=9)
        记("M5.4 tasks/update 可改结果", (u.get("result") or {}).get("result") == "门禁改写", "")

        for 废 in ("initialize", "sampling/createMessage", "roots/list", "logging/setLevel"):
            e = c.发(废, {}, 号=10)
            记("M6.1 废弃方法 %s 拒服务" % 废,
              (e.get("error") or {}).get("code") == -32601
              and (e.get("error") or {}).get("data", {}).get("deprecated") is True, "")

        e = c.发("tools/nope", {}, 号=11)
        记("M6.2 未知方法 -32601", (e.get("error") or {}).get("code") == -32601, "")
        e = c.发("tools/call", {"name": "zhc.不存在", "arguments": {}}, 号=12)
        记("M6.3 未知工具 -32602", (e.get("error") or {}).get("code") == -32602, "")
        e = c.发("tools/list", {"_meta": {"protocolVersion": "2025-06-18"}}, 号=13, 带元=False)
        记("M6.4 版本不符 -32600", (e.get("error") or {}).get("code") == -32600, "")

        原 = "".join(c.原文)
        记("M7.1 全程无会话字段（sessionId / Mcp-Session-Id）",
          "sessionId" not in 原 and "Mcp-Session-Id" not in 原, "")
        记("M7.2 全程无握手方法调用痕迹", "initialized" not in 原, "")
    finally:
        c.关()

    src = 读(MCP脚本)
    第三方 = [m for m in re.findall(r"^(?:import|from)\s+([\w\.]+)", src, re.M)
             if m.split(".")[0] not in ("base64", "io", "json", "os", "subprocess", "sys",
                                        "threading", "time", "uuid")]
    记("M8.1 服务端零第三方依赖", not 第三方, ",".join(第三方))
    记("M8.2 服务端不 import 任何 ZHC 源模块",
      not re.search(r"^\s*(?:import|from)\s+(zhc\w*|zhc_bridge|zhc_mcp_server)", src, re.M), "")

    # 层间铁律：验证域不得 import 智能域源码，只用子进程探针取契约值
    探针 = ("import json,sys;sys.path.insert(0,sys.argv[1]);import zhc_mcp_server as s;"
           "print(json.dumps({'版本':s.协议版本,"
           "'头':s.路由头({'jsonrpc':'2.0','method':'tools/call','params':{'name':'zhc.运行'}})},"
           "ensure_ascii=False))")
    码, 出, 错 = 跑([sys.executable, "-c", 探针, os.path.dirname(MCP脚本)], 工作, 超时=120)
    try:
        得 = json.loads((出.strip().splitlines() or [""])[-1])
    except Exception:
        得 = {}
    头 = 得.get("头") or {}
    记("M9.1 HTTP 适配头含 Mcp-Method/Mcp-Name",
      头.get("Mcp-Method") == "tools/call" and 头.get("Mcp-Name") == "zhc.运行", 挤(头 or (错[:80])))
    记("M9.2 锁定的协议版本常量正确", 得.get("版本") == 协议版本, str(得.get("版本")))


def main():
    print("== A 组：ASTRO-1.0 ==")
    astro组()
    print("== M 组：MCP-2.0 ==")
    mcp组()

    总 = len(结果)
    过 = sum(1 for x in 结果 if x["通过"])
    报 = {"门禁": "ASTRO-1.0 + MCP-2.0", "总计": 总, "通过": 过, "失败": 总 - 过,
          "结论": "全绿" if 过 == 总 else "存在红项", "明细": 结果}
    证据目录 = os.path.join(根, "门禁证据", "第4级")
    os.makedirs(证据目录, exist_ok=True)
    证据 = os.path.join(证据目录, "门禁_4.2_报告.json")
    io.open(证据, "w", encoding="utf-8", newline="\n").write(
        json.dumps(报, ensure_ascii=False, indent=2))
    print("\n总计 %d，通过 %d，失败 %d → %s" % (总, 过, 总 - 过, 报["结论"]))
    print("证据：" + 证据)
    return 0 if 过 == 总 else 1


if __name__ == "__main__":
    sys.exit(main())


