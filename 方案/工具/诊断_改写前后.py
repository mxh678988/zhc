# -*- coding: utf-8 -*-
"""ZHC 第 2 级门禁 · 自愈改写前后诊断（正式资产）

用途：判定「智能体自愈改写」到底是把代码改好了还是改坏了，用于回答
「净损是不是由语法预处理越界改写造成」这一问题。

方法：每条样本的落盘件 `{i}_L2.zc` 在改写前都有上一版 `{i}_L2.zc.bak`，
      两版各过一次编译器（只编译、不实跑，纯语法面判定），按四象限归类：
        改好  bak 编译不过 → 现件编译通过
        改坏  bak 编译通过 → 现件编译不过
        保持过 / 保持不过
      单轮即定稿（无 .bak）的样本单列，不参与四象限。

口径：编译 rc == 0 即算「语法面通过」，与门禁判定器（编译 + 实跑）不同，
      本诊断只看改写动作对语法面的影响，不代表端到端结论。

用法：
  python 方案/工具/诊断_改写前后.py --臂 关
  python 方案/工具/诊断_改写前后.py --臂 开
  python 方案/工具/诊断_改写前后.py --两臂     一次跑关/开并合并输出
"""
import os
import sys
import json

def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

ZHC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ZHC, "智能"))
import zhc智能体 as AG  # noqa: E402

数据目录 = os.path.join(ZHC, "方案", "门禁数据")
输出 = os.path.join(数据目录, "诊断_改写前后.json")


def 编译过(路):
    rc, log = AG.编译源码(路)
    if rc == 0:
        return True, 0, ""
    末 = [l for l in (log or "").splitlines() if l.strip()]
    return False, rc, (末[-1][:180] if 末 else "编译失败")


def 跑一臂(臂):
    目录 = os.path.join(数据目录, "样本_B" + ("_" + 臂 if 臂 else ""))
    if not os.path.isdir(目录):
        print("缺样本目录：%s" % 目录)
        return None
    明细, 计数 = {}, {"改好": [], "改坏": [], "保持过": [], "保持不过": [], "单轮定稿": []}
    for 名 in sorted(os.listdir(目录), key=lambda x: int(x.split("_")[0]) if x.split("_")[0].isdigit() else 0):
        if not 名.endswith(".zc"):
            continue
        i = 名.split("_")[0]
        现件 = os.path.join(目录, 名)
        旧件 = 现件 + ".bak"
        now_ok, now_rc, now_msg = 编译过(现件)
        if not os.path.exists(旧件):
            计数["单轮定稿"].append(int(i))
            明细[i] = {"现件过": now_ok, "改前": "无备份(单轮定稿)", "归类": "单轮定稿"}
            continue
        old_ok, old_rc, old_msg = 编译过(旧件)
        if old_ok and now_ok:   类 = "保持过"
        elif (not old_ok) and now_ok: 类 = "改好"
        elif old_ok and not now_ok:   类 = "改坏"
        else:                   类 = "保持不过"
        计数[类].append(int(i))
        明细[i] = {"改前过": old_ok, "现件过": now_ok, "改前rc": old_rc, "现件rc": now_rc,
                   "归类": 类, "改前消息": old_msg, "现件消息": now_msg}
        print("[%s %s] %s  改前 rc=%s → 现件 rc=%s" % (臂 or "默认", i, 类, old_rc, now_rc), flush=True)
    汇总 = {k: (len(v) if k != "单轮定稿" else len(v)) for k, v in 计数.items()}
    汇总["改好清单"] = 计数["改好"]
    汇总["改坏清单"] = 计数["改坏"]
    汇总["参与改写样本数"] = sum(len(v) for k, v in 计数.items() if k != "单轮定稿")
    print("[%s] 汇总 %s" % (臂 or "默认", json.dumps({k: v for k, v in 汇总.items() if not k.endswith("清单")}, ensure_ascii=False)))
    return {"臂": 臂 or "默认", "汇总": 汇总, "明细": 明细}


if __name__ == "__main__":
    全 = {"口径": "编译 rc==0 即语法面通过；只看 val: 改写动作对语法面的影响，非端到端判定"}
    if "--两臂" in sys.argv:
        for 臂 in ("关", "开"):
            全[臂] = 跑一臂(臂)
    else:
        臂 = _arg("--臂", "关")
        全[臂] = 跑一臂(臂)
    旧 = {}
    if os.path.exists(输出):
        try:
            旧 = json.load(open(输出, encoding="utf-8"))
        except Exception:
            旧 = {}
    旧.update(全)
    json.dump(旧, open(输出, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写出：%s" % 输出)
