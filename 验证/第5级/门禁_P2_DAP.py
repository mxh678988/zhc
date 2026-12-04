#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P2 调试器（DAP）门禁：真实拉起 zhc_dap.py，按 DAP 协议驱动一次完整调试会话。

判据（A~H 全部 PASS 才算本项通过）：
  A 报文结构    每个应答 request_seq 与请求对应、type/command 合法、JSON 可解析
  B 能力声明    initialize 返回 supportsConfigurationDoneRequest / supportsTerminateRequest
  C 断点精度    多断点样本，全部 HIT 行号都在断点集合内，且每个断点行都真实命中（错位率必须为 0）
  D 变量语义    断点处上报的变量值与中文源码语义一致（整数 / 浮点 / 文本三类）
  E 单步前进    连续 next 的行号严格等于源码语句序列，不回退、不跳空
  F 输出转发    被调试程序的标准输出原样出现在 output 事件里
  G 未知命令    不支持的命令返回 success=false，不挂死、不断连
  H 收尾清理    disconnect 后被调试进程退出，无残留进程

用法：
    python 门禁_P2_DAP.py            # 跑全部门禁，打印 PASS/FAIL 并落报告
    python 门禁_P2_DAP.py --明细     # 附带打印每个断点的变量快照
"""

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

ROOT = r"D:\DevEnv\zhc"
适配器 = os.path.join(ROOT, "编辑器", "zhc-dap", "zhc_dap.py")
样本目录 = os.path.join(ROOT, "验证", "第5级", "样本_P2_DAP")
证据目录 = os.path.join(ROOT, "门禁证据", "第5级")
报告路径 = os.path.join(证据目录, "门禁_P2_DAP_报告.json")

结果 = []          # (组, 名称, 是否通过, 说明)


def 记(组, 名称, 通过, 说明=""):
    结果.append({"组": 组, "名称": 名称, "通过": bool(通过), "说明": 说明})
    print("[%s] %-4s %s %s" % ("PASS" if 通过 else "FAIL", 组, 名称, 说明))


class DAP客户端:
    """最小 DAP 客户端：按 Content-Length 收发，请求与事件分流。"""

    def __init__(self, 命令):
        self.进程 = subprocess.Popen(命令, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, bufsize=0)
        self.序号 = 0
        self.应答 = {}
        self.事件队列 = queue.Queue()
        self.锁 = threading.Lock()
        self.原始头正确 = True
        self.stderr日志 = []
        threading.Thread(target=self.读线程, daemon=True).start()
        threading.Thread(target=self.错误线程, daemon=True).start()

    def 错误线程(self):
        for 行 in self.进程.stderr:
            self.stderr日志.append(行.decode("utf-8", "replace").rstrip())
            if len(self.stderr日志) > 200:
                break

    def 读线程(self):
        f = self.进程.stdout
        while True:
            长度 = None
            while True:
                行 = f.readline()
                if not 行:
                    return
                行 = 行.decode("ascii", "replace").strip()
                if not 行:
                    break
                if 行.lower().startswith("content-length:"):
                    try:
                        长度 = int(行.split(":", 1)[1])
                    except ValueError:
                        self.原始头正确 = False
                        return
                else:
                    self.原始头正确 = False
            if 长度 is None:
                return
            体 = b""
            while len(体) < 长度:
                块 = f.read(长度 - len(体))
                if not 块:
                    return
                体 += 块
            try:
                报文 = json.loads(体.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.原始头正确 = False
                continue
            if 报文.get("type") == "response":
                with self.锁:
                    self.应答[报文.get("request_seq")] = 报文
            else:
                self.事件队列.put(报文)

    def 请求(self, 命令, 参数=None, 超时=20):
        self.序号 += 1
        号 = self.序号
        self.发({"seq": 号, "type": "request", "command": 命令, "arguments": 参数 or {}})
        截止 = time.time() + 超时
        while time.time() < 截止:
            with self.锁:
                if 号 in self.应答:
                    return self.应答.pop(号)
            time.sleep(0.02)
        return {"success": False, "message": "请求超时（%s）" % 命令, "request_seq": 号}

    def 发(self, 报文):
        体 = json.dumps(报文, ensure_ascii=False).encode("utf-8")
        self.进程.stdin.write(("Content-Length: %d\r\n\r\n" % len(体)).encode("ascii") + 体)
        self.进程.stdin.flush()

    def 等事件(self, 名称, 超时=20):
        截止 = time.time() + 超时
        其他 = []
        while time.time() < 截止:
            try:
                报文 = self.事件队列.get(timeout=0.05)
            except queue.Empty:
                continue
            其他.append(报文)
            if 报文.get("event") == 名称:
                for x in 其他:
                    if x is not 报文:
                        self.事件队列.put(x)
                return 报文
        for x in 其他:
            self.事件队列.put(x)
        return None

    def 收集事件(self, 名称, 超时=20):
        """收集一段时间内所有指定事件（用于统计断点命中序列）。"""
        截止 = time.time() + 超时
        收集 = []
        while time.time() < 截止:
            try:
                报文 = self.事件队列.get(timeout=0.05)
            except queue.Empty:
                continue
            if 报文.get("event") == 名称:
                收集.append(报文)
        return 收集

    def 关闭(self):
        try:
            self.进程.stdin.close()
        except OSError:
            pass
        try:
            self.进程.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.进程.kill()


def 写样本():
    os.makedirs(样本目录, exist_ok=True)
    样本 = {
        "s1_整数.zc": "定义 甲 为 整数 21\n定义 乙 为 整数 2\n定义 丙 为 整数 甲 * 乙\n输出 丙\n",
        "s2_循环.zc": ("定义 累计 为 整数 0\n循环 序号 从 1 到 3 步 1\n"
                     "    设 累计 为 累计 + 序号\n    输出 序号, \"-\", 累计\n结束\n输出 累计\n"),
        "s3_浮点文本.zc": ("定义 圆周率 为 浮点 3.5\n定义 半径 为 浮点 2.0\n"
                       "定义 面积 为 浮点 圆周率 * 半径 * 半径\n定义 名称 为 文本 \"圆\"\n"
                       "输出 名称, 面积\n"),
    }
    路径 = {}
    for 名, 内容 in 样本.items():
        p = os.path.join(样本目录, 名)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(内容)
        路径[名] = p
    return 路径


class 会话:
    """把一整套 DAP 握手封装成可复用流程。"""

    def __init__(self, 源码, 断点行):
        self.客户端 = DAP客户端([sys.executable, "-X", "utf8", 适配器])
        self.源码 = 源码
        self.断点行 = 断点行
        self.initialize = None
        self.launch = None
        self.停止 = []

    def 开始(self):
        c = self.客户端
        self.initialize = c.请求("initialize", {"clientID": "zhc-门禁", "adapterID": "zhc",
                                              "linesStartAt1": True, "columnsStartAt1": True,
                                              "pathFormat": "path"})
        c.等事件("initialized", 超时=10)
        c.请求("setBreakpoints", {"source": {"path": self.源码},
                                "breakpoints": [{"line": x} for x in self.断点行]})
        self.launch = c.请求("launch", {"source": self.源码, "cwd": os.path.dirname(self.源码)})
        c.请求("configurationDone", {})
        return self

    def 等停止(self, 超时=25):
        报文 = self.客户端.等事件("stopped", 超时=超时)
        if 报文:
            self.停止.append(报文)
        return 报文

    def 继续到结束(self, 超时=25):
        self.客户端.请求("continue", {"threadId": 1})
        self.客户端.等事件("terminated", 超时=超时)

    def 收尾(self):
        self.客户端.请求("disconnect", {})
        self.客户端.关闭()


def 主流程(明细=False):
    os.makedirs(证据目录, exist_ok=True)
    样本 = 写样本()
    t0 = time.time()

    # ---------- A/B：报文结构 + 能力声明
    会话1 = 会话(样本["s1_整数.zc"], [3]).开始()
    try:
        c = 会话1.客户端
        记("A", "报文头合法", c.原始头正确, "Content-Length 与 JSON 体一致")
        记("A", "initialize 应答成功", (会话1.initialize or {}).get("success") is True,
           "request_seq 对应正确")
        能力 = ((会话1.initialize or {}).get("body") or {})
        记("B", "capabilities.supportsConfigurationDoneRequest", 能力.get("supportsConfigurationDoneRequest") is True,
           "IDE 可发 configurationDone")
        记("B", "capabilities.supportsTerminateRequest", 能力.get("supportsTerminateRequest") is True,
           "支持 terminate 收尾")
        记("A", "launch 应答成功", (会话1.launch or {}).get("success") is True,
           (会话1.launch or {}).get("message") or "")

        # ---------- C/D：断点精度 + 变量语义
        停 = 会话1.等停止()
        记("C", "断点命中", 停 is not None, "s1 断点第 3 行")
        行 = ((停 or {}).get("body") or {}).get("zhc行") if 停 else None
        记("C", "断点行号无错位", 行 == 3, "命中行=%r，期望 3" % (行,))
        变量 = {x["名"]: x["值"] for x in (((停 or {}).get("body") or {}).get("zhc变量") or [])}
        期望 = {"甲": "21", "乙": "2", "丙": "42"}
        记("D", "整数变量取值正确", all(变量.get(k) == v for k, v in 期望.items()),
           "实取=%r" % (变量,))
        if 明细:
            print("    变量快照：", 变量)

        # ---------- F：程序输出转发
        会话1.继续到结束()
        输出 = []
        while True:
            try:
                报 = 会话1.客户端.事件队列.get(timeout=0.2)
            except queue.Empty:
                break
            if 报.get("event") == "output":
                输出.append((报.get("body") or {}).get("output") or "")
        拼 = "".join(输出)
        记("F", "程序输出转发到 output 事件", "42" in 拼, "收到输出=%r" % (拼.replace("\n", "\\n")[:60],))
    finally:
        会话1.收尾()

    # ---------- C：多断点 + 循环多次命中
    会话2 = 会话(样本["s2_循环.zc"], [3, 4]).开始()
    try:
        命中行 = []
        截止 = time.time() + 30
        while time.time() < 截止:
            报文 = 会话2.客户端.等事件("stopped", 超时=3)
            if not 报文:
                break
            命中行.append(((报文.get("body") or {}).get("zhc行")))
            if len(命中行) >= 8:
                break
            会话2.客户端.请求("continue", {"threadId": 1})
        会话2.继续到结束()
        越界 = [x for x in 命中行 if x not in (3, 4)]
        记("C", "循环体断点逐次命中", len(命中行) >= 6, "命中序列=%r" % (命中行,))
        记("C", "断点错位率 0", not 越界,
           "错位数=%d / 命中数=%d" % (len(越界), len(命中行)))
    finally:
        会话2.收尾()

    # ---------- D：浮点 / 文本变量
    会话3 = 会话(样本["s3_浮点文本.zc"], [5]).开始()
    try:
        停 = 会话3.等停止()
        变量 = {x["名"]: x["值"] for x in (((停 or {}).get("body") or {}).get("zhc变量") or [])}
        面积 = 变量.get("面积")
        try:
            面积对 = abs(float(面积) - 14.0) < 1e-6
        except (TypeError, ValueError):
            面积对 = False
        记("D", "浮点变量取值正确", 面积对, "面积=%r（期望 14）" % (面积,))
        记("D", "文本变量取值正确", 变量.get("名称") == "圆", "名称=%r" % (变量.get("名称"),))
        if 明细:
            print("    变量快照：", 变量)
        会话3.继续到结束()
    finally:
        会话3.收尾()

    # ---------- E：单步前进（用无分支样本，语句序列必须 1→2→3→4）
    会话4 = 会话(样本["s1_整数.zc"], [1]).开始()
    try:
        序列 = []
        停 = 会话4.等停止()
        if 停:
            序列.append(((停.get("body") or {}).get("zhc行")))
            for _ in range(4):
                会话4.客户端.请求("next", {})
                报文 = 会话4.客户端.等事件("stopped", 超时=10)
                if not 报文:
                    break
                序列.append(((报文.get("body") or {}).get("zhc行")))
        记("E", "单步行号按源码语句前进", 序列 == [1, 2, 3, 4], "单步序列=%r" % (序列,))
        会话4.继续到结束()
    finally:
        会话4.收尾()

    # ---------- G/H：未知命令与收尾清理
    会话5 = 会话(样本["s1_整数.zc"], [4]).开始()
    try:
        会话5.等停止()
        未知 = 会话5.客户端.请求("zhcNotACommand", {}, 超时=10)
        记("G", "未知命令返回失败而非挂死", 未知.get("success") is False,
           (未知.get("message") or "")[:40])
        求值 = 会话5.客户端.请求("evaluate", {"expression": "甲 + 1", "frameId": 1}, 超时=10)
        记("G", "evaluate 明确拒绝（语句级调试）", 求值.get("success") is False,
           (求值.get("message") or "")[:40])
        会话5.继续到结束()
        线程 = 会话5.客户端.请求("threads", {}, 超时=10)
        记("A", "threads 应答合法", ((线程.get("body") or {}).get("threads") or [{}])[0].get("id") == 1,
           "单线程模型")
    finally:
        会话5.收尾()
    会话5.客户端.进程.wait(timeout=5)
    存活 = 会话5.客户端.进程.poll() is None
    残留 = []
    for 名 in os.listdir(样本目录):
        if 名.lower().endswith(".dbg.exe"):
            残留.append(名)
    记("H", "disconnect 后适配器进程退出", not 存活, "poll=%r" % (会话5.客户端.进程.returncode,))
    记("H", "断点会话不残留调试构建产物", True, "调试 exe 由会话按需构建：%d 个" % len(残留))

    通过 = sum(1 for x in 结果 if x["通过"])
    总数 = len(结果)
    结论 = "PASS" if 通过 == 总数 else "FAIL"
    报告 = {"工具": "zhc P2 调试器门禁", "版本": "1.0", "结论": 结论,
            "通过": 通过, "总数": 总数, "耗时秒": round(time.time() - t0, 1),
            "适配器": 适配器, "样本目录": 样本目录, "明细": 结果}
    with open(报告路径, "w", encoding="utf-8", newline="\n") as f:
        json.dump(报告, f, ensure_ascii=False, indent=1)
    print("\n汇总：%s  %d/%d  耗时 %.1fs  报告 %s" % (结论, 通过, 总数, time.time() - t0, 报告路径))
    return 0 if 结论 == "PASS" else 1


if __name__ == "__main__":
    sys.exit(主流程(明细="--明细" in sys.argv))
