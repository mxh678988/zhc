# -*- coding: utf-8 -*-
"""AGENT-1.0 · C-L 账格式的读写（与决策器分家：决策在 柔轮决策.py，纯函数）。

为什么分开：G1 门禁要求 柔轮决策.py 里没有 open/时钟/随机，
若把读写塞同一文件，"纯函数"就只是口头承诺。这里允许 IO，那里绝不允许。

三条落地纪律：
1. 原子落盘：先写 <账>.tmp，再 os.replace 覆盖——写到一半断电，盘上要么旧账要么新账，不会有半本。
2. 多实例防覆盖：写前读盘上序号，取 max(内存, 盘上) + 1；两个进程同时收尾不会互相抹平。
3. 坏账当无账：解析不了、版本不对、结构不对，一律当没有历史，绝不半信半疑地用。
"""

import contextlib
import json
import os
import time

try:
    import msvcrt
except ImportError:            # 非 Windows
    msvcrt = None
try:
    import fcntl
except ImportError:            # Windows
    fcntl = None

try:
    from .柔轮决策 import 柔轮净样, 柔轮夹, 轮下限, 封顶初值, 样顶
except (ImportError, ValueError):
    from 柔轮决策 import 柔轮净样, 柔轮夹, 轮下限, 封顶初值, 样顶

版本 = "AGENT-LEDGER-1.0"
白名单 = ("版本", "实例", "更新序号", "封顶轮", "样本", "连败", "策略号", "时间")


@contextlib.contextmanager
def _账锁(路, 等秒=10.0):
    """一本账一把排他锁：把"读盘上序号 → 写临时文件 → 原子替换"整段串起来。

    没有这把锁，两个进程会同时读到序号 5、同时写 6，后写的把先写的盖掉——
    盘上序号远小于实际写入笔数，看着像"丢了账"。锁粒度取整本账（不锁单字段），
    因为一次写账本来就要读写同一份 JSON。
    拿不到锁（异常、超时）不阻断主流程：宁可这次只落到内存，也不能把编译流程卡死。
    """
    锁路 = 路 + ".lock"
    句柄 = None
    try:
        句柄 = open(锁路, "a+b")
    except OSError:
        yield False
        return
    拿到 = False
    try:
        if msvcrt is not None:
            截止 = time.time() + float(等秒)
            while True:
                try:
                    句柄.seek(0)
                    msvcrt.locking(句柄.fileno(), msvcrt.LK_NBLCK, 1)
                    拿到 = True
                    break
                except OSError:
                    if time.time() > 截止:
                        break
                    time.sleep(0.003)
        elif fcntl is not None:
            fcntl.flock(句柄.fileno(), fcntl.LOCK_EX)
            拿到 = True
    except OSError:
        拿到 = False
    try:
        yield 拿到
    finally:
        try:
            if 拿到:
                句柄.seek(0)
                if msvcrt is not None:
                    msvcrt.locking(句柄.fileno(), msvcrt.LK_UNLCK, 1)
                elif fcntl is not None:
                    fcntl.flock(句柄.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            句柄.close()
        except Exception:
            pass


def 账默认(实例="", 预算轮=封顶初值):
    上 = float(max(1, int(预算轮)))
    return {"版本": 版本, "实例": str(实例), "更新序号": 0,
            "封顶轮": min(max(轮下限, 封顶初值), 上),
            "样本": [], "连败": 0, "策略号": "D2", "时间": ""}


def 路径(目录, 实例=""):
    """一本一实例一文件，别让两个实例抢同一本账。"""
    名 = "轮账.json" if not 实例 else "轮账_%s.json" % 实例
    return os.path.join(目录, 名)


def 读账(路, 预算轮=封顶初值):
    """返回 (账, 说明)。读不到/坏账 → 返回默认账 + 原因，绝不抛。"""
    默 = 账默认("", 预算轮)
    if not 路 or not os.path.isfile(路):
        return 默, "无账文件（首次运行，起于写死 %.1f 轮）" % 默["封顶轮"]
    try:
        with open(路, "r", encoding="utf-8") as f:
            原 = json.load(f)
    except (OSError, ValueError) as e:
        return 默, "账不可解析（%s：%s），当无账处理" % (type(e).__name__, str(e)[:60])
    if not isinstance(原, dict) or str(原.get("版本") or "") != 版本:
        原版 = 原.get("版本") if isinstance(原, dict) else 原
        return 默, "账版本不符（读得 %r，需 %s），当无账处理" % (str(原版)[:20], 版本)
    账 = 账默认(str(原.get("实例") or ""), 预算轮)
    封 = 柔轮夹(原.get("封顶轮"), 预算轮)
    if 封 is None:
        return 账, "封顶轮不可用（%r），样本一并作废，起于 %.1f 轮" % (原.get("封顶轮"), 账["封顶轮"])
    账["封顶轮"] = round(float(封), 4)
    账["样本"] = 柔轮净样(原.get("样本"), 预算轮)
    try:
        账["连败"] = max(0, int(原.get("连败") or 0))
        账["更新序号"] = max(0, int(原.get("更新序号") or 0))
    except (TypeError, ValueError):
        账["连败"], 账["更新序号"] = 0, 0
    账["时间"] = str(原.get("时间") or "")
    return 账, "读到账：封顶 %.1f 轮 / 样本 %d 笔 / 连败 %d / 序号 %d" % (
        账["封顶轮"], len(账["样本"]), 账["连败"], 账["更新序号"])


def 写账(路, 账, 预算轮=封顶初值):
    """原子落盘，返回 (账, 说明)。序号取 max(内存, 盘上)+1，防多实例互相抹平。

    "读盘上序号 + 写回"必须落在同一把锁里，否则两个进程同读 5 同写 6，
    后写的盖掉先写的，50+50 笔只剩十几笔序号。
    """
    with _账锁(路) as 拿到锁:
        return _写账锁内(路, 账, 预算轮, 拿到锁)


def _写账锁内(路, 账, 预算轮, 拿到锁):
    目录 = os.path.dirname(os.path.abspath(路))
    try:
        os.makedirs(目录, exist_ok=True)
    except OSError as e:
        return dict(账 or {}), "目录不可建（%s），本次不落账" % str(e)[:60]
    盘序 = 0
    if os.path.isfile(路):
        try:
            with open(路, "r", encoding="utf-8") as f:
                盘 = json.load(f)
            if isinstance(盘, dict):
                盘序 = max(0, int(盘.get("更新序号") or 0))
        except (OSError, ValueError, TypeError):
            盘序 = 0
    出 = {}
    for k in 白名单:                     # 白名单外键一律不写：账只认契约里的字段
        if k in (账 or {}):
            出[k] = (账 or {})[k]
    出["版本"] = 版本
    出["封顶轮"] = round(float((账 or {}).get("封顶轮") or 封顶初值), 4)
    出["样本"] = 柔轮净样((账 or {}).get("样本"), 预算轮)
    出["连败"] = max(0, int((账 or {}).get("连败") or 0))
    出["策略号"] = str((账 or {}).get("策略号") or "D2")
    出["时间"] = time.strftime("%Y-%m-%d %H:%M:%S")
    出["更新序号"] = max(int((账 or {}).get("更新序号") or 0), 盘序) + 1
    # 临时文件名带进程号：两个进程同时收尾也不会抢同一个 .tmp（抢了就会一方 replace 落空）
    临 = "%s.tmp.%d" % (路, os.getpid())
    try:
        with open(临, "w", encoding="utf-8") as f:
            json.dump(出, f, ensure_ascii=False, separators=(",", ":"))
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(临, 路)               # 同盘原子替换：不会留半本账
    except OSError as e:
        try:
            if os.path.exists(临):
                os.remove(临)
        except OSError:
            pass
        return 出, "落账失败（%s），本次仅内存生效" % str(e)[:60]
    说 = "已落账：封顶 %.1f 轮 / 样本 %d 笔 / 序号 %d" % (出["封顶轮"], len(出["样本"]), 出["更新序号"])
    if not 拿到锁:
        说 += "（未取到账锁，与其它实例并发时序号可能少记）"
    return 出, 说


def 择新(甲, 甲时, 乙, 乙时):
    """同一本账两份来源择新：先比更新序号，相等再比文件 mtime。"""
    序甲 = int((甲 or {}).get("更新序号") or 0)
    序乙 = int((乙 or {}).get("更新序号") or 0)
    if 序甲 != 序乙:
        return (甲, 乙) if 序甲 > 序乙 else (乙, 甲)
    return (甲, 乙) if float(甲时 or 0) >= float(乙时 or 0) else (乙, 甲)


def _挤账(路, 笔):
    """自测用：模拟另一个实例，读一笔写一笔，压同一本账。模块级函数才能被 spawn 的进程拿到。"""
    for _ in range(笔):
        a, _ = 读账(路, 5)
        写账(路, a, 5)


def _自测(目录=None):
    """全部用例写独立文件名，不删任何文件（自测本身不做破坏动作）。"""
    过, 败 = [], []

    def chk(名, 条件, 附=""):
        (过 if 条件 else 败).append("%s %s" % (名, 附))

    目录 = 目录 or os.path.join(os.getcwd(), "temp", "_账自测")
    os.makedirs(目录, exist_ok=True)
    签 = time.strftime("%Y%m%d_%H%M%S")
    路 = os.path.join(目录, "轮账_自测_%s.json" % 签)

    账, 说 = 读账(路, 5)
    chk("1a 无文件当无账", 账["封顶轮"] == min(max(轮下限, 封顶初值), 5.0) and "无账文件" in 说, 说[:20])

    账["样本"] = [[True, 2], [False, 3]]
    账, 说 = 写账(路, 账, 5)
    chk("2a 写账成功", os.path.isfile(路) and 账["更新序号"] == 1, 说[:24])
    chk("2b 临时文件已被原子消费", not [x for x in os.listdir(目录)
                                        if x.startswith(os.path.basename(路) + ".tmp")],
        os.listdir(目录))
    读, _ = 读账(路, 5)
    chk("2c 回读一致", 读["样本"] == [[True, 2], [False, 3]] and abs(读["封顶轮"] - 账["封顶轮"]) < 1e-9)
    chk("2d 有时间戳", len(读["时间"]) >= 19, 读["时间"])

    读["更新序号"] = 1
    写二, _ = 写账(路, 读, 5)
    chk("3a 序号递增", 写二["更新序号"] == 2, str(写二["更新序号"]))

    旧 = {"版本": 版本, "更新序号": 1, "封顶轮": 2.0}
    新 = {"版本": 版本, "更新序号": 9, "封顶轮": 4.0}
    a, _ = 择新(旧, 100.0, 新, 90.0)
    chk("4a 序号大者胜", a["封顶轮"] == 4.0, str(a["封顶轮"]))
    a2, _ = 择新(旧, 100.0, dict(旧), 90.0)
    chk("4b 同序比 mtime", a2["更新序号"] == 1)

    with open(路, "w", encoding="utf-8") as f:
        f.write("{坏 json")
    坏, 说3 = 读账(路, 5)
    chk("5a 坏 json 当无账", 坏["样本"] == [] and "不可解析" in 说3, 说3[:24])

    with open(路, "w", encoding="utf-8") as f:
        json.dump({"版本": "AGENT-LEDGER-0.9", "封顶轮": 3.0}, f)
    坏2, 说4 = 读账(路, 5)
    chk("5b 版本不符当无账", 坏2["封顶轮"] == 3.0 and "版本不符" in 说4, 说4[:24])

    with open(路, "w", encoding="utf-8") as f:
        json.dump({"版本": 版本, "封顶轮": "NaN", "样本": [[True, 2]], "连败": 4}, f)
    坏3, 说5 = 读账(路, 5)
    chk("5c 脏封顶则样本作废", 坏3["样本"] == [] and "封顶轮不可用" in 说5, 说5[:26])

    with open(路, "w", encoding="utf-8") as f:
        json.dump({"版本": 版本, "封顶轮": 2.0, "样本": [[True, 2], "坏", [True, 99]], "连败": 1}, f)
    净, _ = 读账(路, 5)
    chk("5d 脏样本逐条剔", 净["样本"] == [[True, 2]], str(净["样本"]))

    写三, _ = 写账(路, dict(净, 越权键="不该写"), 5)
    chk("6a 白名单外键不落", "越权键" not in 写三)
    with open(路, "r", encoding="utf-8") as f:
        盘 = json.load(f)
    chk("6b 盘上也只有白名单", set(盘) <= set(白名单), str(sorted(set(盘) - set(白名单))))
    chk("6c 样本不超上限", len(写账(路, dict(净, 样本=[[True, 1]] * 50), 5)[0]["样本"]) == 样顶)

    多 = os.path.join(目录, "轮账_多实例_%s.json" % 签)
    甲 = 账默认("甲", 5)
    甲, _ = 写账(多, 甲, 5)
    乙 = 账默认("甲", 5)                 # 模拟另一个进程：先读到的是旧账
    乙["样本"] = [[True, 2], [False, 2], [True, 2]]
    乙, _ = 写账(多, 乙, 5)
    chk("7a 后写者序号仍递增", 乙["更新序号"] == 2, str(乙["更新序号"]))
    再读, _ = 读账(多, 5)
    chk("7b 后写者内容不被抹", len(再读["样本"]) == 3, str(len(再读["样本"])))

    # 8：真并发。两个进程各写 20 笔，序号必须接近 40——差得多就说明锁没串住读改写。
    并发 = os.path.join(目录, "轮账_并发_%s.json" % 签)
    try:
        from multiprocessing import Process

        丙丁 = [Process(target=_挤账, args=(并发, 20)),
                Process(target=_挤账, args=(并发, 20))]
        for p in 丙丁:
            p.start()
        for p in 丙丁:
            p.join()
        结 = 读账(并发, 5)[0]
        序 = int(结.get("更新序号") or 0)
        chk("8a 两进程各写 20 笔不丢序号", 序 >= 36, "序号 %d（期望 ≥36，共 40 笔）" % 序)
        chk("8b 并发后账仍干净", 结["版本"] == 版本 and len(结["样本"]) <= 样顶, str(len(结["样本"])))
    except (ImportError, OSError) as e:
        chk("8a 并发用例可运行", False, "跳过失败：%s" % e)

    print("==== 柔轮账 自测：%d 过 / %d 败 ====" % (len(过), len(败)))
    for x in 败:
        print("  [败]", x)
    return len(败)


if __name__ == "__main__":
    import sys
    sys.exit(1 if _自测() else 0)
