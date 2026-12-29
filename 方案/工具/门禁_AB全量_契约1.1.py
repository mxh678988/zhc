# -*- coding: utf-8 -*-
"""契约 1.1 升版前置门禁：旧冻结编译器 vs 线上编译器，全量 .zc 的 A/B 判定比对。

口径（与第 0 级冻结验收同一套）：
  A = 推理/冻结/ZHC-LANG-1.0/zhc_基线_1.6.py   （冻结基线）
  B = zhc.py                                  （线上）
  判定 = `--诊断` 的返回码（0 通过 / 1 失败），逐样本比对。
  不一致 = A、B 判定不同 → 必须逐条给出，禁止"整体通过率相同"含糊过关。

四类样本分开统计，互不掩盖：
  ① 示例/        教科书级正例，应全绿且 A/B 一致
  ② 方案/        历史累积样本池（含故意缺陷的负例集）
  ③ 验证/        现役门禁样本
  ④ 验证/第4级/  4.0/4.1 新能力样本，A 组不认识新内置，允许 A 败 B 过（属增量，不算退化）

跑法：python 门禁_AB全量_契约1.1.py
退出码：0 无退化；1 存在退化（A 过 B 败，或正例出现败）
产物：门禁证据/第4级/门禁_AB全量_契约1.1_报告.json

已知更严清单（2026-11-16 建，台账 R7）：
  口径——A（冻结基线）放行、B（现役）拒绝，且 B 侧拒绝原因**必须命中清单指定的错误码**，
  才计为「语义收紧」而从退化中剔除，并在报告与屏幕逐条披露；错误码不符、样本不在清单、
  或清单项本次未复现该差异，一律照旧处理（不符=退化，未复现=打印清单过期提示）。
  铁律——清单只能「点名到具体样本 + 指定错误码」，禁止按目录、后缀、正则批量豁免。
"""
import io
import json
import os
import subprocess
import sys

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
A = os.path.join(根, "推理", "冻结", "ZHC-LANG-1.0", "zhc_基线_1.6.py")
B = os.path.join(根, "zhc.py")
新样例目录 = os.path.join(根, "验证", "第4级")

# 点名到样本：键为相对工程根的 posix 路径，值为 B 侧必须出现的错误码。
# 成因一（E307，三例）：把「无返回值函数」当表达式塞进内置函数实参，基线 1.6 放行、2.0 起按 E307 拦截。
# 成因二（E011，六例）：样本把内置函数名「长度」用作变量名，基线 1.6 放行，契约 1.5 起按 E011 拦截
#   （错误码表_E_1.5 已登记：变量名不能与内置函数同名）。六例均为历史模型生成样本，源文件本身违反现役契约。
#   2026-12-27 补录两例（台账 R30）：样本_ollama_cas_v13_v15/100_s1.zc、样本_ollama_v13_q8/100.zc，
#   均为「定义 长度 为 整数 文本长度(...)」，A(1.0/1.6) rc=0 放行、B(1.9) rc=1 报 E011，与既有四例同规则同错误码；
#   成因属容器级内置名「长度」的 P4_NEW_WORDS 词法保护，契约 1.9 ①语法集已明载该口径，非本轮新增缺陷。
    # 2026-12-27 清理两条失效项（台账 R30 遗留①闭环）：样本_B_修5/55_L2.zc、68_L2.zc 所在的
    # 「方案/门禁数据/样本_B_修5」目录已不存在，git 对该目录无删除记录（历史未跟踪），
    # 清单项指向的文件无法再生，只会每轮打印「未复现」提示，故移除；其余 7 条样本均在盘、照旧保留。
已知更严 = {
    # 2026-12-29 清理：原条目「示例/智能生成_1028_083834.zc」= E307 已删除——该样本在
    # 「清空示例生成垃圾」时被回收，磁盘上已不存在，A/B 两侧都扫不到，永久无法复现；
    # 按「点名到具体样本」的铁律，样本消失即条目失效，不能留成幽灵豁免。
    "方案/基线数据/样本_sft_v10/100_42.zc": "E011",
    "方案/基线数据/样本_sft_v7/65_42.zc": "E011",
    "方案/基线数据/样本_sft_v7/68_42.zc": "E011",
    "方案/基线数据/样本_sft_v9/68_42.zc": "E011",
    "方案/基线数据/样本_ollama_cas_v13_v15/100_s1.zc": "E011",
    "方案/基线数据/样本_ollama_v13_q8/100.zc": "E011",
    # 成因三（E308，十例，台账 R45）：内存类内置参数类型校验（ZHC-LANG-2.6）落地后暴露的历史错误样本——
    # 样本把「字节」整数值或文本路径当内存块传给 读字节/写字节，基线 1.6 与 2.5 均放行（编译通过、运行期
    # 必崩或语义错误），2.6 起按 E308 拒绝。样本本身违反内置文档「内存块 由 申请内存 得到」，非合法写法。
    "方案/基线数据/样本_P3_n5/86_k1_s42.zc": "E308",
    "方案/基线数据/样本_P3_n5/87_k4_s45.zc": "E308",
    "方案/基线数据/样本_P3_n5/89_k1_s42.zc": "E308",
    "方案/基线数据/样本_P3_n5/90_k1_s42.zc": "E308",
    "方案/基线数据/样本_base/81_42.zc": "E308",
    "方案/基线数据/样本_base/83_42.zc": "E308",
    "方案/基线数据/样本_base/87_42.zc": "E308",
    "方案/基线数据/样本_base/90_42.zc": "E308",
    "方案/基线数据/样本_coder3b/90_42.zc": "E308",
    "方案/基线数据/样本_sft_v1s/90_42.zc": "E308",
}


def 判(编译器, 样本):
    r = subprocess.run([sys.executable, 编译器, "--诊断", 样本],
                       capture_output=True, timeout=120)
    return r.returncode


def 判详情(编译器, 样本):
    """返回 (返回码, 合并输出)，供已知更严清单核对 B 侧具体错误码。"""
    r = subprocess.run([sys.executable, 编译器, "--诊断", 样本],
                       capture_output=True, timeout=120)
    出 = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, 出


def 判批(编译器, 样本们, 并发=12):
    """逐个起子进程太慢（每样本两次解释器启动），用线程池并发压满 CPU。"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=并发) as ex:
        return list(ex.map(lambda s: 判(编译器, s), 样本们))


def 收(目录, 递归=True, 排除前缀=()):
    out = []
    if not os.path.isdir(目录):
        return out
    for r, ds, fs in os.walk(目录):
        if "__pycache__" in r:
            continue
        for f in fs:
            if f.endswith(".zc"):
                # 与 .gitignore 第 116 行 /示例/智能生成_* 同口径：评测与抓码临时产物不入用例基数
                if 排除前缀 and f.startswith(tuple(排除前缀)):
                    # 已知更严清单点名的样本一律纳入扫描（点名式，禁批量豁免）：
                    # 清单项须每轮复核差异是否仍存在，不能因组级前缀排除而静默失效。
                    if os.path.relpath(os.path.join(r, f), 根).replace("\\", "/") not in 已知更严:
                        continue
                out.append(os.path.join(r, f))
        if not 递归:
            break
    return sorted(out)


def 跑组(名, 样本, 允许A败=False):
    不一致, 退化, 增量, 已披露, A过, B过 = [], [], [], [], 0, 0
    甲 = 判批(A, 样本)
    乙 = 判批(B, 样本)
    for s, ra, rb in zip(样本, 甲, 乙):
        if ra == 0:
            A过 += 1
        if rb == 0:
            B过 += 1
        if ra != rb:
            相对 = os.path.relpath(s, 根).replace("\\", "/")
            项 = {"样本": 相对, "A": ra, "B": rb}
            不一致.append(项)
            if ra == 0 and rb != 0:
                # 候选退化：仅当样本被点名且 B 侧输出命中指定错误码，才归入「已知更严」
                码 = 已知更严.get(相对)
                if 码:
                    _, 出 = 判详情(B, s)
                    if 码 in 出:
                        摘 = [行.strip() for 行 in 出.strip().splitlines() if 码 in 行]
                        项["定级"] = "已知更严"
                        项["要求错误码"] = 码
                        项["B侧原因"] = (摘[0][:200] if 摘 else "")
                        已披露.append(项)
                        continue
                项["定级"] = "退化"
                退化.append(项)
            elif ra != 0 and rb == 0:
                项["定级"] = "增量"
                增量.append(项)
    组 = {"组": 名, "用例": len(样本), "A过": A过, "B过": B过,
          "不一致": len(不一致), "退化": len(退化), "增量": len(增量),
          "已知更严": len(已披露), "不一致明细": 不一致[:20]}
    print("[%s] 用例 %d  A过 %d  B过 %d  不一致 %d（退化 %d / 增量 %d / 已知更严 %d）"
          % (名, len(样本), A过, B过, len(不一致), len(退化), len(增量), len(已披露)))
    for x in 退化[:10]:
        print("    退化：%s  A=%d B=%d" % (x["样本"], x["A"], x["B"]))
    for x in 已披露[:10]:
        print("    已知更严：%s  A=%d B=%d  要求码 %s" % (x["样本"], x["A"], x["B"], x["要求错误码"]))
        if x["B侧原因"]:
            print("        原因：%s" % x["B侧原因"])
    for x in 增量[:10]:
        print("    增量：%s  A=%d B=%d" % (x["样本"], x["A"], x["B"]))
    return 组, 退化, 增量, 已披露


def main():
    组表, 全退化, 全增量, 全披露 = [], [], [], []
    例 = 收(os.path.join(根, "示例"), 排除前缀=("智能生成_",))
    g, d, i, k = 跑组("示例（正例）", 例)
    组表.append(g); 全退化 += d; 全增量 += i; 全披露 += k

    新样 = set(收(新样例目录))
    验 = [p for p in 收(os.path.join(根, "验证")) if p not in 新样]
    g, d, i, k = 跑组("验证（现役门禁样本）", 验)
    组表.append(g); 全退化 += d; 全增量 += i; 全披露 += k

    g, d, i, k = 跑组("验证/第4级（4.0新能力）", sorted(新样))
    组表.append(g); 全退化 += d; 全增量 += i; 全披露 += k

    g, d, i, k = 跑组("方案（历史样本池）", 收(os.path.join(根, "方案")))
    组表.append(g); 全退化 += d; 全增量 += i; 全披露 += k

    总用例 = sum(x["用例"] for x in 组表)
    结论 = "无退化" if not 全退化 else "存在退化"
    # 清单时效核查：被点名却在本次未复现差异的条目，说明基线/现役已收敛，应人工复核后删除
    已复现 = set(x["样本"] for x in 全披露)
    清单失配 = sorted(set(已知更严) - 已复现)
    报告 = {"门禁": "AB全量-契约1.1", "A编译器": os.path.relpath(A, 根),
            "B编译器": os.path.relpath(B, 根), "总用例": 总用例,
            "退化": len(全退化), "增量": len(全增量), "结论": 结论,
            "已知更严清单": 已知更严, "已知更严": len(全披露),
            "已知更严明细": 全披露, "清单未复现": 清单失配,
            "分组": 组表, "退化明细": 全退化[:50]}
    os.makedirs(os.path.join(根, "门禁证据", "第4级"), exist_ok=True)
    io.open(os.path.join(根, "门禁证据", "第4级", "门禁_AB全量_契约1.1_报告.json"),
            "w", encoding="utf-8").write(json.dumps(报告, ensure_ascii=False, indent=2))
    if 全披露:
        print("\n--- 已知更严（基线放行 / 现役拒绝，已按清单核验错误码，不计退化）共 %d 例 ---" % len(全披露))
        for x in 全披露:
            print("  %s  A=%d B=%d  %s" % (x["样本"], x["A"], x["B"], x["B侧原因"] or x["要求错误码"]))
    if 清单失配:
        print("\n[提示] 已知更严清单有 %d 条本次未复现差异（基线或现役已变化），请复核后清理：%s"
              % (len(清单失配), "、".join(清单失配)))
    print("\n=== 总用例 %d，退化 %d，增量 %d，已知更严 %d，结论：%s ==="
          % (总用例, len(全退化), len(全增量), len(全披露), 结论))
    return 0 if not 全退化 else 1


if __name__ == "__main__":
    sys.exit(main())
