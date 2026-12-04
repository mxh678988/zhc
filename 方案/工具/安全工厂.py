# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 命令行总入口

用法（在工程根 D:\\DevEnv\\zhc 下执行）：
    python 方案\\工具\\安全工厂.py 全检
    python 方案\\工具\\安全工厂.py 密钥 [--覆盖]
    python 方案\\工具\\安全工厂.py 构建 [--版本 1.0.15]
    python 方案\\工具\\安全工厂.py 校验 [--json]
    python 方案\\工具\\安全工厂.py 水印嵌入 文件 --渠道 CL --客户 客户名 --序号 1
    python 方案\\工具\\安全工厂.py 水印提取 文件
    python 方案\\工具\\安全工厂.py 机器码
    python 方案\\工具\\安全工厂.py 授权签发 --客户 客户名 --天数 365 [--功能 内核,桥,智能]
    python 方案\\工具\\安全工厂.py 授权校验

退出码：0 正常 / 1 用法错误 / 2 校验未通过（降级）/ 3 拒跑档
"""

import os
import re
import sys
import json
import argparse
import importlib

根 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
安全路径 = os.path.join(根, "安全")
sys.path.insert(0, 安全路径)

import 签名 as 签名模块          # noqa: E402
import 完整性 as 完整性模块      # noqa: E402
import 水印 as 水印模块          # noqa: E402
import 授权 as 授权模块          # noqa: E402


def _重载完整性并写回公钥():
    """首次构建：把 公钥.txt 写回 完整性.py 的内置公钥常量，形成自校验闭环。"""
    公钥p = os.path.join(安全路径, "公钥.txt")
    if 完整性模块.内置公钥 or not os.path.isfile(公钥p):
        return False
    with open(公钥p, "r", encoding="utf-8-sig") as f:
        公钥 = f.read().strip()
    if not 公钥:
        return False
    源p = os.path.join(安全路径, "完整性.py")
    with open(源p, "r", encoding="utf-8") as f:
        源 = f.read()
    新源, n = re.subn(r'内置公钥 = "[^"]*"', '内置公钥 = "%s"' % 公钥, 源, count=1)
    if n != 1:
        return False
    with open(源p, "w", encoding="utf-8", newline="\n") as f:
        f.write(新源)
    importlib.reload(完整性模块)
    return True


def 命令_发行(args):
    """生成/停用发行标记，并重建指纹清单（标记本身在清单内，形成闭环）。"""
    标记p = os.path.join(安全路径, "发行标记.txt")
    if args.清除:
        if os.path.isfile(标记p):
            os.replace(标记p, 标记p + ".off")
            print("[发行] 已停用发行标记 -> " + 标记p + ".off（开发模式，不再要求授权）")
        else:
            print("[发行] 当前无发行标记，已是开发模式")
    else:
        p, 标记 = 完整性模块.Mxh_写发行标记(版本=args.版本, 渠道=args.渠道, 客户=args.客户)
        print("[发行] 已写入 " + p)
        print("       版本 %s / 渠道 %s / 客户 %s" % (标记["版本"], 标记["渠道"], 标记["客户"]))
    清单, 签, 缺失 = 完整性模块.Mxh_构建清单(版本=args.版本)
    完整性模块.Mxh_写清单(清单, 签)
    print("[清单] 已重建（%d 个文件）" % len(清单["文件"]))
    if 缺失:
        print("[缺失] " + "、".join(缺失))
    return 0


def 命令_密钥(args):
    好, 说 = 完整性模块.Mxh_初始化密钥(覆盖=args.覆盖)
    print(("[已生成] " if 好 else "[跳过] ") + 说)
    return 0 if 好 else 1


def 命令_构建(args):
    if _重载完整性并写回公钥():
        print("[公钥] 已写回 安全\\完整性.py 内置公钥")
    清单, 签, 缺失 = 完整性模块.Mxh_构建清单(版本=args.版本)
    p = 完整性模块.Mxh_写清单(清单, 签)
    print("[清单] " + p + "（%d 个文件）" % len(清单["文件"]))
    if 缺失:
        print("[缺失] " + "、".join(缺失))
    for 项 in 清单["文件"]:
        print("       %-28s %-6s %8d  %s" % (项["路径"], 项["角色"], 项["字节"], 项["摘要"][:16] + "…"))
    return 0 if not 缺失 else 2


def 命令_校验(args):
    好, 说 = 签名模块.Mxh_算法自检()
    r = 完整性模块.Mxh_校验()
    r["签名算法自检"] = 说
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("[签名算法] " + ("通过 " if 好 else "失败 ") + 说)
        完整性模块.Mxh_输出报告(r)
    return 0 if r["档位"] <= 1 else (3 if r["档位"] == 3 else 2)


def 命令_水印嵌入(args):
    载 = 水印模块.Mxh_生成载荷(args.渠道, args.客户 or "", args.序号)
    台账 = os.path.join(安全路径, "分发台账.jsonl")
    for p in args.文件:
        r = 水印模块.Mxh_嵌入文件(p, 载, 备份=not args.不备份)
        print("[水印] " + r["路径"] + " -> " + r["动作"] + " " + r["说明"])
        水印模块.Mxh_台账追加(台账, {
            "时刻": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "文件": os.path.abspath(p),
            "渠道": args.渠道,
            "客户": args.客户 or "",
            "序号": args.序号,
            "载荷": 载.hex().upper(),
        })
    print("[台账] " + 台账)
    return 0


def 命令_水印提取(args):
    命中 = 0
    for p in args.文件:
        with open(p, "rb") as f:
            文本 = f.read().decode("utf-8", errors="surrogateescape")
        载s = 水印模块.Mxh_提取文本(文本)
        print("[提取] " + p + " -> %d 条" % len(载s))
        for 载 in 载s:
            print("       " + json.dumps(水印模块.Mxh_解读载荷(载), ensure_ascii=False))
            命中 += 1
    return 0 if 命中 else 2


def 命令_机器码(args):
    print(授权模块.Mxh_机器码())
    if args.明细:
        print(json.dumps(授权模块.Mxh_本机指纹明细(), ensure_ascii=False, indent=2))
    return 0


def 命令_授权签发(args):
    功能 = [x for x in (args.功能 or "内核,桥,智能").split(",") if x]
    授 = 授权模块.Mxh_签发授权(
        完整性模块._读私钥(),
        授权模块.Mxh_机器码(),
        客户=args.客户 or "",
        功能=功能,
        到期日=__import__("datetime").date.today() + __import__("datetime").timedelta(days=args.天数),
        版本上限=args.版本上限 or "",
        序号=args.序号 or "ZHC-0001",
    )
    p = 授权模块.Mxh_写授权(授, args.输出)
    print("[授权] " + p)
    print(json.dumps({k: v for k, v in 授.items() if k != "签名"}, ensure_ascii=False, indent=2))
    return 0


def 命令_授权校验(args):
    st = 授权模块.Mxh_授权状态()
    print(json.dumps(st, ensure_ascii=False, indent=2))
    return 0 if st["有效"] else 2


def 命令_全检(args):
    好, 说 = 签名模块.Mxh_算法自检()
    print("[1/4 签名算法] " + ("通过 " if 好 else "失败 ") + 说)
    r = 完整性模块.Mxh_校验()
    完整性模块.Mxh_输出报告(r)
    印 = 水印模块.Mxh_生成载荷("自检", "自检", 1)
    wm_ok = 水印模块.Mxh_提取文本(水印模块.Mxh_嵌入文本("x", 印)) == [印]
    print("[3/4 水印] " + ("通过" if wm_ok else "失败"))
    st = 授权模块.Mxh_授权状态()
    print("[4/4 授权] " + ("有效 " + st["客户"] + " 到期 " + st["到期日"] if st["有效"] else "未授权（" + "；".join(st["原因"]) + "）"))
    if r["档位"] == 3:
        return 3
    return 0 if (好 and wm_ok and r["档位"] <= 1) else 2


def 主():
    ap = argparse.ArgumentParser(prog="安全工厂", description="ZHC 防破解防逆向工厂")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("全检")
    p.set_defaults(fn=命令_全检)

    p = sub.add_parser("密钥")
    p.add_argument("--覆盖", action="store_true")
    p.set_defaults(fn=命令_密钥)

    p = sub.add_parser("构建")
    p.add_argument("--版本", default="")
    p.set_defaults(fn=命令_构建)

    p = sub.add_parser("校验")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=命令_校验)

    p = sub.add_parser("发行")
    p.add_argument("--清除", action="store_true", help="停用发行标记，回到开发模式")
    p.add_argument("--版本", default="")
    p.add_argument("--渠道", default="")
    p.add_argument("--客户", default="")
    p.set_defaults(fn=命令_发行)

    p = sub.add_parser("水印嵌入")
    p.add_argument("文件", nargs="+")
    p.add_argument("--渠道", default="默认")
    p.add_argument("--客户", default="")
    p.add_argument("--序号", type=int, default=1)
    p.add_argument("--不备份", action="store_true")
    p.set_defaults(fn=命令_水印嵌入)

    p = sub.add_parser("水印提取")
    p.add_argument("文件", nargs="+")
    p.set_defaults(fn=命令_水印提取)

    p = sub.add_parser("机器码")
    p.add_argument("--明细", action="store_true")
    p.set_defaults(fn=命令_机器码)

    p = sub.add_parser("授权签发")
    p.add_argument("--客户", default="")
    p.add_argument("--天数", type=int, default=365)
    p.add_argument("--功能", default="内核,桥,智能")
    p.add_argument("--版本上限", default="")
    p.add_argument("--序号", default="ZHC-0001")
    p.add_argument("--输出", default=None)
    p.set_defaults(fn=命令_授权签发)

    p = sub.add_parser("授权校验")
    p.set_defaults(fn=命令_授权校验)

    args = ap.parse_args()
    if not getattr(args, "fn", None):
        ap.print_help()
        return 1
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(主())
