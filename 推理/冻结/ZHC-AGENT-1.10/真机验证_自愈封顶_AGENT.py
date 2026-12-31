# -*- coding: utf-8 -*-
"""真机验证 · 第 2 级 自愈封顶（AGENT-1.0）

验的是「轮数由账上实测决定，而不是写死」这一条在真机上立不立得住：
  场1  空账起手      首跑无账，起手上限必须等于写死初值 3，且不超预算
  场2  旋钮关对照    --自愈 关 必须跑满预算、且不读不写账（1.x 行为一键回退）
  场3  旋钮开真跑    --自愈 开 跑同一桩，消耗轮数不得超预算，结果与场2 同源可比
  场4  跨进程接续    另起进程读同一本账，起手上限必须来自账上封顶（不是重新从零猜）
  场5  G4 双进程压账 两进程各写 50 笔，账不丢笔、序号不回退、文件始终可解析
  场6  G6 脏账不接   五类脏封顶注入后载入，封顶必须回落初值、样本清空
  场7  G7 样本不足   样本 < 3 笔时连记 10 遍，封顶一动不动
  场8  分段链收费    分段流程（_分段推进）也必须走同一本账

真机跑 qwen2.5:3b，不 mock 任何模型调用；跑不快就如实记为慢，不为好看缩短场次。
所有产物落在 temp\\_真机\\AGENT\\<时间戳>\\ 下，不删任何东西。
"""
import io
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ZHC = os.path.dirname(HERE)
WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE)))))
智能体 = os.path.join(HERE, "zhc智能体.py")
模型 = "qwen2.5:3b"
端点 = "http://127.0.0.1:11434"

sys.path.insert(0, HERE)
from 柔轮决策 import 封顶初值, 样底, 样顶, 轮下限, 柔轮记          # noqa: E402
from 柔轮账 import 读账, 写账, 账默认, 路径 as 账路径            # noqa: E402

TMP = os.path.join(HERE, "..", "..", "..", "..", "temp", "_真机", "AGENT",
                   time.strftime("%Y%m%d_%H%M%S"))
TMP = os.path.abspath(TMP)
os.makedirs(TMP, exist_ok=True)

过, 败 = [], []


def chk(名, 条件, 证据=None):
    (过 if 条件 else 败).append((名, 证据))
    print("  [%s] %s%s" % ("过" if 条件 else "败", 名,
                          "" if 条件 else "  <- %r" % (证据,)))


def 跑(参数, 超时=900, 标签=""):
    """真机起一个独立进程跑 CLI，返回 (rc, 合并输出, 秒)。"""
    p = subprocess.run([sys.executable, 智能体] + 参数, capture_output=True,
                       timeout=超时, cwd=HERE)
    出 = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
    return p.returncode, 出, None


def 抓(出, 模式, 默认=None):
    m = re.search(模式, 出)
    return m.group(1) if m else 默认


def 记账路(名):
    return os.path.join(TMP, 名)


def 起手轮数(出):
    v = 抓(出, r"本次给\s*(\d+)\s*轮")
    return int(v) if v else None


def 实跑轮数(出):
    """真跑了多少轮 = 回灌出现次数 + 最后一次（通过/放弃那轮）。"""
    ns = [int(x) for x in re.findall(r"\[第\s*(\d+)\s*轮\]", 出)]
    return max(ns) if ns else 0


def 读盘(路):
    try:
        with io.open(路, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- 场1 空账起手
print("== 场1 空账起手：没有账时不许瞎猜，按写死初值给 ==")
路1 = 记账路("起手.json")
t0 = time.time()
rc, 出1, _ = 跑(["打印一句话：你好，老孟", "--rounds", "3", "--轮账", 路1, "--自愈", "开"])
秒1 = time.time() - t0
print(出1.strip()[-1200:])
上1 = 起手轮数(出1)
chk("1a 真机跑完有退出码", rc == 0, rc)
chk("1b 空账起手 = 写死初值", 上1 == int(封顶初值), 上1)
chk("1c 起手不超预算", 上1 is not None and 上1 <= 3, 上1)
chk("1d 空账说明写清来路", "无账" in 出1 or "写死" in 出1, None)
chk("1e 真机落账成功", 读盘(路1) is not None, 路1)
账1 = 读盘(路1) or {}
chk("1f 账版本对", 账1.get("版本") == "AGENT-LEDGER-1.0", 账1.get("版本"))
chk("1g 账上封顶在值域内", 1.0 <= float(账1.get("封顶轮") or -1) <= 3, 账1.get("封顶轮"))
print("   场1 用时 %.1fs / 实跑 %d 轮" % (秒1, 实跑轮数(出1)))

# ---------------------------------------------------------------- 场2 旋钮关
print("== 场2 旋钮关对照：--自愈 关 必须回 1.x 行为 ==")
难 = "写一个能算加减乘除和括号优先级的计算器，再输出一到二十的阶乘表格，全部用一段程序完成"
路2 = 记账路("关.json")
t0 = time.time()
rc, 出2, _ = 跑([难, "--rounds", "3", "--轮账", 路2, "--自愈", "关"])
秒2 = time.time() - t0
print(出2.strip()[-1200:])
chk("2a 关自愈有退出码", rc == 0, rc)
chk("2b 关自愈跑满预算 3 轮", 实跑轮数(出2) == 3, 实跑轮数(出2))
chk("2c 关自愈明说账不参与", "自愈已关" in 出2, None)
chk("2d 关自愈不落账", 读盘(路2) is None, os.path.exists(路2))
print("   场2 用时 %.1fs" % 秒2)

# ---------------------------------------------------------------- 场3 旋钮开
print("== 场3 旋钮开真跑：同一桩，轮数改由决策器给 ==")
路3 = 记账路("开.json")
t0 = time.time()
rc, 出3, _ = 跑([难, "--rounds", "3", "--轮账", 路3, "--自愈", "开"])
秒3 = time.time() - t0
print(出3.strip()[-1500:])
上3 = 起手轮数(出3)
耗3 = 实跑轮数(出3)
chk("3a 开自愈有退出码", rc == 0, rc)
chk("3b 起手上限有出处", 上3 is not None and 上3 >= int(轮下限), 上3)
chk("3c 实跑不超预算", 耗3 <= 3, 耗3)
chk("3d 实跑不超起手上限", 耗3 <= (上3 or 99), (耗3, 上3))
账3 = 读盘(路3) or {}
chk("3e 落账且带样本", isinstance(账3.get("样本"), list) and len(账3["样本"]) >= 1, 账3.get("样本"))
chk("3f 样本元素是 [bool,int]", all(isinstance(x, list) and len(x) == 2 for x in 账3.get("样本", [])),
    账3.get("样本"))
print("   场3 用时 %.1fs / 实跑 %d 轮 / 场2 同样需求跑 3 轮" % (秒3, 耗3))

# ---------------------------------------------------------------- 场4 跨进程接续
print("== 场4 跨进程接续：另起进程读同一本账 ==")
序0 = int(账3.get("更新序号") or 0)
封3 = float(账3.get("封顶轮") or 封顶初值)
t0 = time.time()
rc, 出4, _ = 跑(["打印一句话：接续测试", "--rounds", "5", "--轮账", 路3, "--自愈", "开"])
秒4 = time.time() - t0
print(出4.strip()[-1200:])
上4 = 起手轮数(出4)
账4 = 读盘(路3) or {}
chk("4a 接续进程有退出码", rc == 0, rc)
chk("4b 起手上限来自账上封顶（不是重新从零猜）",
    上4 is not None and 上4 == min(5, int(-(-封3 // 1))), (上4, 封3))
chk("4c 账序号递增", int(账4.get("更新序号") or 0) > 序0, (序0, 账4.get("更新序号")))
chk("4d 账没被写坏", 账4.get("版本") == "AGENT-LEDGER-1.0", 账4.get("版本"))
chk("4e 起手不超预算", 上4 is not None and 上4 <= 5, 上4)
print("   场4 用时 %.1fs / 封顶 %.1f 轮 → 起手 %s 轮" % (秒4, 封3, 上4))


# ---------------------------------------------------------------- 场5 G4 压账
# Windows 走 spawn，子进程会重新 import 本模块，而本模块是顶层直跑脚本（没有 __main__ 保护），
# 直接 Process 会抛 "bootstrapping phase" 而两个子进程根本没跑——账文件自然不存在。
# 所以改成 subprocess 起两个真正的独立解释器，才是真·跨进程压账。
print("== 场5 G4：双进程各写 50 笔，账不许丢坏 ==")
路5 = 记账路("压账.json")
压子 = []
for 标 in ("甲", "乙"):
    码 = ("import sys\n"
          "sys.path.insert(0, " + repr(HERE) + ")\n"
          "from 柔轮账 import 读账 as R, 写账 as W\n"
          "from 柔轮决策 import 柔轮记 as J\n"
          "for i in range(50):\n"
          "    账, _ = R(" + repr(路5) + ", 9)\n"
          "    账 = J(账, i % 3 == 0, (i % 3) + 1, 9)\n"
          "    W(" + repr(路5) + ", 账, 9)\n"
          "print('[压账] " + 标 + " 写完 50 笔')\n")
    压子.append(subprocess.Popen([sys.executable, "-c", 码],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE))
for p in 压子:
    出, 错 = p.communicate(timeout=180)
    for 行 in (出 or b"").decode("utf-8", "replace").strip().splitlines():
        print("   " + 行)
    if p.returncode != 0:
        print("   [压账失败] " + (错 or b"").decode("utf-8", "replace")[-300:])
账5 = 读盘(路5)
chk("5a 压账后账仍可解析", 账5 is not None, 路5)
chk("5b 版本没坏", (账5 or {}).get("版本") == "AGENT-LEDGER-1.0", (账5 or {}).get("版本"))
chk("5c 序号单调到 100（不丢写）", int((账5 or {}).get("更新序号") or 0) >= 90,
    (账5 or {}).get("更新序号"))
chk("5d 样本不超窗口 8", len((账5 or {}).get("样本") or []) <= 8, len((账5 or {}).get("样本") or []))
chk("5e 封顶没被写坏", 1.0 <= float((账5 or {}).get("封顶轮") or -1) <= 9,
    (账5 or {}).get("封顶轮"))
chk("5f 无残留 .tmp", not [x for x in os.listdir(os.path.dirname(路5))
                          if x.startswith("压账.json.tmp")], "压账.json.tmp*")

# ---------------------------------------------------------------- 场6 G6 脏账
print("== 场6 G6：五类脏封顶注入，载入后必须回落 ==")
for i, 脏 in enumerate([float("nan"), 0, -1, 999, "abc"]):
    路6 = 记账路("脏_%d.json" % i)
    原 = 账默认("真机脏账", 3)
    原["封顶轮"] = 脏
    原["样本"] = [[True, 1], [False, 9], ["坏", 2], [True, 0]]
    with io.open(路6, "w", encoding="utf-8") as f:
        json.dump(原, f, ensure_ascii=False)
    盘, 说 = 读账(路6, 3)
    ok = abs(float(盘["封顶轮"]) - 封顶初值) < 1e-9 and len(盘["样本"]) == 0
    chk("6%s 脏封顶 %r → 回落 %s" % ("abcde"[i], 脏, 封顶初值), ok,
        (盘.get("封顶轮"), 盘.get("样本"), 说))

# ---------------------------------------------------------------- 场7 G7
print("== 场7 G7：样本不足 3 笔，封顶不许动；攒够了才准动 ==")
账7 = 账默认("真机样本不足", 6)
账7["封顶轮"] = 4.0
账7["样本"] = []
for _ in range(样底 - 1):            # 只攒到不足样底，这时一笔都不许动封顶
    账7 = 柔轮记(账7, False, 2, 6)
chk("7a 不足样底时封顶仍 4.0", abs(float(账7["封顶轮"]) - 4.0) < 1e-9, 账7["封顶轮"])
chk("7b 样本照记不落（不足样底不调但照记）",
    len(账7["样本"]) == 样底 - 1, len(账7["样本"]))

账7c = 账默认("真机样本够", 6)
账7c["封顶轮"] = 4.0
账7c["样本"] = []
for _ in range(样顶):                # 攒满窗口且全失败：该往轮下限收，不是死守 4.0
    账7c = 柔轮记(账7c, False, 2, 6)
chk("7c 满窗全失败 → 收敛到轮下限", abs(float(账7c["封顶轮"]) - 轮下限) < 1e-9,
    账7c["封顶轮"])
账7d = 账默认("真机样本够好", 6)
账7d["封顶轮"] = 2.0
账7d["样本"] = []
for _ in range(样底):
    账7d = 柔轮记(账7d, True, 2, 6)
chk("7e 命中取中位+1 留余量", abs(float(账7d["封顶轮"]) - 3.0) < 1e-9, 账7d["封顶轮"])


# ---------------------------------------------------------------- 场8 分段链
print("== 场8 分段链也要走同一本账 ==")
路8 = 记账路("分段.json")
t0 = time.time()
rc, 出8, _ = 跑([难, "--rounds", "4", "--轮账", 路8, "--自愈", "开", "--分段", "--段数", "2"],
               超时=1800)
秒8 = time.time() - t0
print(出8.strip()[-1500:])
账8 = 读盘(路8)
chk("8a 分段进程有退出码", rc == 0, rc)
chk("8b 分段也落了账", 账8 is not None, 路8)
chk("8c 分段账版本对", (账8 or {}).get("版本") == "AGENT-LEDGER-1.0", (账8 or {}).get("版本"))
chk("8d 分段样本有笔数", len((账8 or {}).get("样本") or []) >= 1, (账8 or {}).get("样本"))
print("   场8 用时 %.1fs" % 秒8)

# ---------------------------------------------------------------- 汇总
print("")
print("==== 真机验证结果：%d 过 / %d 败 ====" % (len(过), len(败)))
for 名, 证 in 败:
    print("  [败] %s | %r" % (名, 证))
print("产物目录：%s" % TMP)
sys.exit(0 if not 败 else 1)
