# -*- coding: utf-8 -*-
# P3j 语法点探针：验证生成器依赖的语法形态，全部以 zhc.py --诊断 ok=true 为准
import subprocess, json, os, sys, tempfile

PY = r"D:\DevEnv\venv-train\Scripts\python.exe"
ZHC = r"D:\DevEnv\zhc\zhc.py"
TMP = r"C:\Users\15266\AppData\Roaming\Tencent\Marvis\User\oAN1i2Rl9l9-Oz2ndrGkoT6RNZhw\workspace\conv_218a0423cfa14b1eb65ee3c1af82487f\temp"

CASES = []

def add(name, code):
    CASES.append((name, code))

add("异或_中缀", """
定义 甲值 为 整数 15
定义 乙值 为 整数 27
设 甲值 为 甲值 位异或 乙值
设 乙值 为 甲值 位异或 乙值
设 甲值 为 甲值 位异或 乙值
输出 甲值, 乙值
""")

add("异或_左移_位与_位或", """
定义 甲值 为 整数 1
定义 乙值 为 整数 0
设 甲值 为 甲值 左移 10
设 乙值 为 甲值 位与 255
设 乙值 为 乙值 位或 3
输出 甲值, 乙值
""")

add("文件读写_文本相同", """
定义 路径 为 文本 "p3j_a.txt"
写文件(路径, "旧内容")
写文件(路径, "新内容")
定义 回读 为 文本 读文件(路径)
如果 文本相同(回读, "新内容") 则
    输出 "已替换"
否则
    输出 "未替换"
结束
释放文本(回读)
""")

add("文件存在_大小", """
定义 路径 为 文本 "p3j_b.txt"
写文件(路径, "abc")
如果 文件存在(路径) 则
    输出 文件大小(路径)
结束
""")

add("写行_连接_转文本", """
定义 路径 为 文本 "p3j_c.txt"
循环 序 从 1 到 3 步 1
    写行(路径, 连接("第 ", 连接(转文本(序), " 行")))
结束
输出 文件大小(路径)
""")

add("参数个数_取参数", """
如果 参数个数() > 1 则
    输出 取参数(1)
结束
""")

add("内存_空判定", """
定义 块 为 指针 申请内存(32)
如果 块 == 空 则
    输出 "失败"
否则
    写双字(块, 0, 123456)
    输出 读双字(块, 0)
    释放内存(块)
结束
""")

add("函数返回逻辑_文本长度", """
函数 过长(正文:文本) 返回 逻辑
    如果 文本长度(正文) > 10 则
        返回 真
    结束
    返回 假
结束

如果 过长("今天天气真不错") 则
    输出 "超长"
否则
    输出 "未超"
结束
""")

def run(name, code):
    p = os.path.join(TMP, "probe.zc")
    with open(p, "w", encoding="utf-8") as f:
        f.write(code.strip() + "\n")
    r = subprocess.run([PY, ZHC, p, "--诊断"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip().splitlines()
    last = out[-1] if out else ""
    try:
        j = json.loads(last)
        ok = j.get("ok")
        msg = j.get("消息") or j.get("消息码") or ""
        cd = j.get("码") or ""
    except Exception:
        ok, msg, cd = None, last[:160], "解析失败"
    return name, ok, cd, msg

if __name__ == "__main__":
    bad = 0
    for name, code in CASES:
        n, ok, cd, msg = run(name, code)
        flag = "OK  " if ok else "FAIL"
        if not ok:
            bad += 1
        print(flag, n, "|", cd, "|", str(msg)[:120])
    print("通过 %d / %d" % (len(CASES) - bad, len(CASES)))
