#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZHC 中文编程助手 —— 本地大模型 × 中文编译器 闭环

流程：
    中文需求 → 本地 Ollama 生成 ZHC 源码 → zhc 编译为 x64 → 失败则错误回灌 → 重试
这样模型不需要"记住"语言，只需要读懂编译器报错，就能自我修正。

用法：
    python 智能编程助手.py "输出 1 到 100 之间所有能被 3 整除的数" -o 示例\三的倍数.zc
    python 智能编程助手.py "求斐波那契数列前 20 项" --model qwen2.5:3b --rounds 3 --run
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

SYNTAX_BRIEF = """你是 ZHC 纯中文编程语言的代码生成器。语言规则（必须严格遵守）：
- 变量定义：定义 变量名 为 类型 表达式   （类型只能是：整数/浮点/文本/逻辑）
- 赋值：设 变量名 为 表达式
- 输出：输出 表达式, 表达式 ...   （多个值用半角逗号分隔）
- 条件：如果 条件 则 ... 否则如果 条件 则 ... 否则 ... 结束
- 当循环：当 条件 则 ... 结束
- 计数循环：循环 变量 从 起 到 止 步 步长 ... 结束
- 函数：函数 名称(参数名:类型, 参数名:类型) 返回 类型 ... 结束
- 返回：返回 表达式
- 布尔值：真 / 假    逻辑运算：且 或 非
- 比较：< > <= >= == !=
- 注释：# 到行尾
- 命名：标识符必须是中文或字母，允许含关键字字样（「输出值」「循环体」「文本A」「我的循环值」都合法，编译器按最长匹配切分，不要为避开关键字而改用无意义名字）
- 命名四条铁律：① 不能与关键字/类型名/内置函数名完全相同（「输出」「长度」「文本」不能当变量名，改写「输出值」「长度值」「文本内容」）；② 名字不得以关键字收尾（「我循环」「值空」会被切碎，改写「我的循环值」「空值」）；③ 名字开头若是关键字，紧接的第二字不能又是关键字（「空文本」会被切成「空」+「文本」，改写「空内容」）；④ 名字内部不能有空格
- 最稳妥的命名习惯：一律用「XX值」「我的XX」「XX结果」收尾，既不会撞关键字，也不会被结构词切断
- 文本不支持 + 拼接，需要拼输出时用逗号分隔多个参数
- 循环变量与函数参数必须使用你自己声明的那个名字，循环体/函数体内必须用完全相同的名字，不要写"变量名""参数名"这类占位词

下面是完整可运行示例（请严格模仿这种写法）：
# 输出 1 到 5 的平方
循环 序 从 1 到 5 步 1
    定义 平方 为 整数 序 * 序
    输出 序, " 的平方是 ", 平方
结束

只输出代码本身，禁止输出解释文字，禁止 Markdown 代码块围栏。"""


def call_ollama(prompt, model, endpoint):
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 1200},
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint.rstrip("/") + "/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("response", "")


def strip_fence(text):
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text.strip())
    text = re.sub(r"```\s*$", "", text.strip())
    return text.strip()


def compile_zhc(zhc_py, src_path, run=False):
    args = [sys.executable, "-X", "utf8", zhc_py, src_path]
    if run:
        args.append("--run")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main():
    ap = argparse.ArgumentParser(description="ZHC 中文编程助手（本地大模型驱动）")
    ap.add_argument("need", help="中文功能需求")
    ap.add_argument("-o", "--output", default="自动生成.zc", help="输出源码路径")
    ap.add_argument("--model", default="qwen2.5:3b", help="Ollama 模型名")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434", help="Ollama 服务地址")
    ap.add_argument("--rounds", type=int, default=3, help="编译失败后的最大修复轮数")
    ap.add_argument("--run", action="store_true", help="编译成功后立即运行")
    ap.add_argument("--zhc", default=None, help="zhc.py 路径，默认取脚本同目录")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    zhc_py = args.zhc or os.path.join(os.path.dirname(here), "zhc.py")
    if not os.path.isfile(zhc_py):
        print(f"[错误] 未找到编译器：{zhc_py}", file=sys.stderr)
        return 1

    out_path = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    prompt = SYNTAX_BRIEF + "\n\n需求：" + args.need
    last_error = ""
    for rnd in range(1, args.rounds + 1):
        print(f"[第 {rnd} 轮] 调用本地模型 {args.model} 生成代码…")
        try:
            raw = call_ollama(prompt, args.model, args.endpoint)
        except urllib.error.URLError as e:
            print(f"[错误] 无法连接 Ollama（{args.endpoint}）：{e}", file=sys.stderr)
            print("请先执行：ollama serve 或 ollama run " + args.model, file=sys.stderr)
            return 2
        code = strip_fence(raw)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(code if code.endswith("\n") else code + "\n")
        print(f"        已写入 {out_path}（{len(code.splitlines())} 行）")

        rc, log = compile_zhc(zhc_py, out_path, run=args.run)
        if rc == 0:
            print("[成功] 编译通过。")
            if args.run:
                print("--- 运行输出 ---")
                print(log)
            return 0

        last_error = log.strip()
        print("[失败] 编译器报错，回灌模型修正：")
        print("        " + last_error.splitlines()[-1] if last_error else "        （无输出）")
        prompt = (SYNTAX_BRIEF
                  + "\n\n需求：" + args.need
                  + "\n\n你上一次生成的代码：\n" + code
                  + "\n\n编译器报错如下，请修正后重新输出完整代码：\n" + last_error[:1200])

    print(f"[放弃] 连续 {args.rounds} 轮仍未通过编译，最后错误：\n{last_error}", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
