# -*- coding: utf-8 -*-
"""真机验证_柔顶自长_1.47 —— TYR-1.47 柔档封顶按首帧实测自长

验的不是"多了几个常数"，而是三件真事：
  ① 真 ffmpeg 抽首帧，真闸盯真文件：本机首帧到底几秒，写死 3s 到底等不等得到；
  ② 封顶自长不是纸面算术：同一台机器上连跑若干轮，封顶是否真的往上抬、
     抬到越过真首帧那一刻是否真的开始命中（这才是这闸存在的意义）；
  ③ 空手不白丢：等不到也记一笔下界样本——只收命中样本就等于只认乐观值，
     3s 空手的机器永远涨不上去，1.45 的错案就会原地复现。

素材：ffmpeg 现造 60s 1080p；抽帧走真 ffmpeg，分「快档/慢档」两种真实解码代价，耗时不造假。
只读本地磁盘与本地进程，不联网、不读密钥；收尾清掉临时目录。
用法：python 真机验证_柔顶自长_1.47.py
"""
import sys, os, io, json, time, shutil, tempfile, threading, subprocess, importlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TYR = importlib.import_module("太易推理")

PY = sys.executable
MAIN = os.path.abspath(os.path.join(HERE, "太易推理.py"))
FF = shutil.which("ffmpeg") or r"D:\Program Files\ffmpeg-master-latest-win64-gpl-shared\bin\ffmpeg.exe"

PASS, FAIL = [], []
数据 = {}


def chk(名, 条件, 附=""):
    (PASS if 条件 else FAIL).append(名)
    print(("[过] " if 条件 else "[败] ") + 名 + (("  " + str(附)) if 附 else ""))


def sub(code, timeout=900):
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout,
                       cwd=HERE)
    return (r.returncode, (r.stdout or "") + (r.stderr or ""))


工作 = os.path.join(tempfile.gettempdir(), "TYR147_真机")
shutil.rmtree(工作, ignore_errors=True)
os.makedirs(工作, exist_ok=True)
素 = os.path.join(工作, "素材47.mp4")

# 死视：端口不通的 ollama，只用来喂推理器把流程走完，绝不冒充真实推理
死视 = TYR.后端("死视", "ollama", 0, "土", ("*",),
                "http://127.0.0.1:1/v1/chat/completions", "qwen2.5vl:7b",
                "", 0.0, 30.0, True)

自测数 = {}


# ---------- ① 版本与落地痕迹 ----------
def c1():
    s = str(getattr(TYR, "版本", ""))
    chk("1a 版本串不低于 TYR-1.47（升版不失效，1.48 起仍照本脚本口径验）",
        s.strip().startswith("TYR-1.") and int(s.strip().split("TYR-1.")[1] or 0) >= 47, s)
    with io.open(MAIN, "r", encoding="utf-8", errors="replace") as f:
        t = f.read()
    chk("1b 主文件里柔顶四件套齐全（算/记/清/说）",
        all(x in t for x in ("def _柔顶算(", "def _柔顶记(", "def _柔顶清(", "def _柔顶说(")))
    chk("1c 柔档取现算值而非写死常数（这是本轮唯一的行为改动点）",
        "if 档 == \"柔\":\n        return _柔顶()" in t)
    chk("1d 跑预热里真的回喂（不是只在自测里调）",
        "_柔顶记(中, 秒, 闸.超时)" in t)


# ---------- ② 真 ffmpeg 抽首帧：本机首帧到底几秒 ----------
def _造素材():
    if os.path.isfile(素) and os.path.getsize(素) > 10000:
        return True
    r = subprocess.run([FF, "-y", "-f", "lavfi",
                        "-i", "testsrc=size=1920x1080:rate=30:duration=60",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                        素], capture_output=True, timeout=300)
    数据["造素材返回"] = r.returncode
    return os.path.isfile(素) and os.path.getsize(素) > 10000


def _抽首帧(根, 序, 慢=False, 钉=None):
    """快档：开播位置直接出图（0.3s 量级）；慢档：解到片尾再放大四倍（3.5~5.7s 量级）。

    两个档都是真 ffmpeg 真解码，不许 sleep 造假——慢档代价来自解码工作量，
    正好对应 1.45 判读里"本机首帧 3.5~5.4s"那一档真实体感。
    """
    目 = os.path.join(根, "帧_%d" % 序)
    os.makedirs(目, exist_ok=True)
    出 = os.path.join(目, "首.jpg")
    参 = (["-ss", "58", "-vf", "scale=5120:-1:flags=lanczos"] if 慢
          else ["-ss", "0"])

    def 跑():
        """真耗时分两个口径，别混：
        · 落盘时刻 —— jpg 第一次出现在磁盘上的时刻，闸看的就是它，用户体感也是它；
        · 进程耗时 —— ffmpeg 跑完收尾退出的时刻，含编码器 flush 与退出开销，系统性偏大。
        拿进程耗时冒充"首帧耗时"就会把封顶抬过头，这里两个都记，判读时才不会被骗。
        """
        if 钉:
            time.sleep(float(钉))
        起 = time.time()
        落 = None
        进 = subprocess.Popen([FF, "-y", "-i", 素] + 参 + ["-frames:v", "1", "-q:v", "2", 出],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while 进.poll() is None:
                if 落 is None:
                    try:
                        if os.path.getsize(出) > 0:
                            落 = time.time() - 起
                    except OSError:
                        pass
                time.sleep(0.005)
        finally:
            try:
                进.wait(timeout=300)
            except Exception:  # noqa: BLE001
                进.kill()
            数据.setdefault("落盘实耗", []).append(round(落, 3) if 落 is not None else None)
            数据.setdefault("抽帧实耗", []).append(round(time.time() - 起, 3))
    th = threading.Thread(target=跑, name="tyr-抽帧47", daemon=True)
    th.start()
    return th


def _一轮(序, 档次="柔", 慢=False, 钉=None):
    """真流程走一遍：建闸 → 真 ffmpeg 抽帧 → 闸等 → 预热交出 → 回喂样本。"""
    根 = os.path.join(工作, "根_%02d" % 序)
    os.makedirs(根, exist_ok=True)
    推 = TYR.太易推理器(后端表=[死视], 通道=TYR.桩通道(延迟=0.01), 争抢档=档次, 缓存根=根)
    闸, 轨 = 推._建闸(["v.mp4"])
    封顶 = float(闸.超时) if 闸 is not None else 0.0
    线 = _抽首帧(根, 序, 慢=慢, 钉=钉)
    线预热, 盒 = 推._起预热(死视, 0.0, 闸=闸, 档=档次)
    try:
        线预热.join(8.0)
    except Exception:  # noqa: BLE001
        pass
    线.join(300)
    return {"序": 序, "慢": bool(慢), "封顶": 封顶, "命中": bool(盒.get("命中")),
            "落盘": (数据.get("落盘实耗") or [None])[-1],
            "进程": (数据.get("抽帧实耗") or [None])[-1],
            "等信": round(float(盒.get("等信") or 0.0), 3),
            "回喂后封顶": round(TYR._柔顶(), 3),
            "轨迹": (轨 or [""])[0][:120]}


def c2():
    chk("2a 素材造得出来（裸 ffmpeg 现造 60s 1080p，不依赖本机已有文件）", _造素材(),
        "返回 %s 大小 %s" % (数据.get("造素材返回"), os.path.getsize(素) if os.path.isfile(素) else 0))

    # 快档：开播位置直接出图。3s 封顶对这类机器不是"小"，是"大"——白等 2.7s
    TYR._柔顶清()
    快 = _一轮(0, 慢=False)
    快秒 = 快["落盘"] or 数据["抽帧实耗"][-1]
    数据["快档"] = {"落盘": 快["落盘"], "进程": 快["进程"], "命中": 快["命中"], "等信": 快["等信"]}
    chk("2b 快档：裸 ffmpeg 真抽出了 jpg（闸看的不是假文件）",
        os.path.isfile(os.path.join(工作, "根_00", "帧_0", "首.jpg")), "落盘 %.2fs" % 快秒)

    # 慢档：解到片尾再放大四倍，真解码代价上到秒级
    TYR._柔顶清()
    慢 = _一轮(1, 慢=True)
    慢秒 = 慢["落盘"] or 数据["抽帧实耗"][-1]
    数据["慢档"] = {"落盘": 慢["落盘"], "进程": 慢["进程"], "命中": 慢["命中"], "等信": 慢["等信"]}
    chk("2c 慢档：真解码真出图，首帧落盘确实上到秒级（不是 sleep 假造）",
        os.path.isfile(os.path.join(工作, "根_01", "帧_1", "首.jpg")) and 慢秒 >= 2.0, "落盘 %.2fs" % 慢秒)
    chk("2d 同一台机器两个口径差一个数量级——写死 3s 一头白等、一头空手，这就是要自长的理由",
        慢秒 - 快秒 >= 2.0,
        "快 %.2fs（%s）／慢 %.2fs（%s）" %
        (快秒, "等到" if 快["命中"] else "空手", 慢秒, "等到" if 慢["命中"] else "空手"))
    数据["真首帧秒"] = 慢秒
    高估 = (慢["进程"] or 0) - (慢["落盘"] or 0)
    数据["进程高估"] = round(高估, 3)
    chk("2e 两个口径分开记且落盘不晚于进程（拿进程耗时冒充首帧就会抬过头）",
        (慢["落盘"] or 0) > 0 and (慢["落盘"] or 0) <= (慢["进程"] or 0) + 0.05,
        "落盘 %.2fs / 进程 %.2fs（差 +%.2fs）" %
        (慢["落盘"] or 0, 慢["进程"] or 0, 高估))


# ---------- ③ 慢机画像连跑：3s 空手 → 封顶抬升 → 抬过首帧才命中 ----------
def c3():
    """本机真解码耗时方差极大（同一配置实测 2.2s~8.0s，见 2d），拿它当判据会时过时不过。

    所以这一场把「慢」这个前提钉成常量：抽帧线程先按真时钟等 钉 秒，再用真 ffmpeg 真出图。
    被验证的部分全是真的——真线程、真文件落盘、真闸盯盘、真等、真回喂；
    只有"首帧几秒"这个自变量由构造定死，才能判"空手→抬升→命中"这条因果到底成不成立。
    """
    钉 = 4.0
    TYR._柔顶清()
    记录 = []
    for i in range(20, 32):
        轮 = _一轮(i, 钉=钉)
        记录.append(轮)
        if 轮["命中"]:
            break
    数据["连跑"] = 记录
    数据["钉"] = 钉
    起封 = 记录[0]["封顶"]
    止封 = TYR._柔顶()
    前3 = 记录[:3]
    chk("3a 写死 3s 那一档：前三轮全部空手（1.45 的错案在本机原地复现）",
        all(not r["命中"] for r in 前3), ["%.2f/%s" % (r["封顶"], "中" if r["命中"] else "空") for r in 前3])
    封顶们 = [r["封顶"] for r in 记录]
    chk("3b 封顶单调不降（自长只往上抬，不来回抖）",
        all(封顶们[i + 1] >= 封顶们[i] - 1e-9 for i in range(len(封顶们) - 1)),
        [round(x, 2) for x in 封顶们])
    chk("3c 空手没白等：一路空手也把封顶抬离写死值（挂空手下界样本才有的效果）",
        止封 > 起封 + 1e-9, "起 %.2f → 止 %.2f（%d 轮）" % (起封, 止封, len(记录)))
    命中轮 = next((r for r in 记录 if r["命中"]), None)
    chk("3d 封顶抬过首帧之后真的开始命中（这闸才第一次派上用场）",
        命中轮 is not None,
        ("本场第 %d 次（序 %d）、封顶 %.2f、等信 %.2fs"
         % (记录.index(命中轮) + 1, 命中轮["序"], 命中轮["封顶"], 命中轮["等信"]))
        if 命中轮 else "12 轮内未命中")
    if 命中轮 is not None:
        chk("3e 命中那轮封顶盖得住首帧（盖得住才等得到，盖不住就是白抬）",
            命中轮["封顶"] >= 钉, "封顶 %.2f vs 首帧 %.2f" % (命中轮["封顶"], 钉))
        真落 = 钉 + float(命中轮.get("落盘") or 0)
        chk("3f 命中那轮的等信秒贴着该轮真落盘（钉的那段 + ffmpeg 自己那截），闸测得准",
            abs(float(命中轮["等信"]) - 真落) <= 0.5,
            "等信 %.2fs vs 真落盘 %.2fs（钉 %g + ffmpeg %s）" %
            (float(命中轮["等信"]), 真落, 钉, 命中轮.get("落盘")))
        chk("3g 命中之后封顶不再按空手下界往上冲（只留命中值×余量的那一档）",
            TYR._柔顶() <= float(命中轮["等信"]) * TYR.柔争倍 + 0.01,
            "现 %.2f vs 命中 %.2fs×%g=%.2f" %
            (TYR._柔顶(), float(命中轮["等信"]), TYR.柔争倍,
             float(命中轮["等信"]) * TYR.柔争倍))
    chk("3h 样本池只留最近八笔、没撑爆（老样本不赖着不放）",
        0 < len(TYR._柔顶样) <= TYR.柔样顶, "%d 笔" % len(TYR._柔顶样))


# ---------- ④ 快机画像：首帧很快的机器，封顶要往下收到下限 ----------
def c4():
    TYR._柔顶清()
    根 = os.path.join(工作, "快机")
    os.makedirs(根, exist_ok=True)
    目 = os.path.join(根, "帧_快")
    os.makedirs(目, exist_ok=True)
    for i in range(3):
        闸 = TYR.争抢闸(根, 基时=time.time() - 0.05, 超时=TYR._柔顶(), 扫秒=0.02,
                        源名="首帧").起()
        time.sleep(0.15)
        with open(os.path.join(目, "首%d.jpg" % i), "wb") as f:
            f.write(b"\xff\xd8\xff\xd9")
        中, 秒 = 闸.等()
        闸.停()
        TYR._柔顶记(中, 秒, 闸.超时)
    值 = TYR._柔顶()
    数据["快机封顶"] = 值
    chk("4a 首帧很快的机器封顶往下收（等 3s 对快机同样是白等）",
        值 < TYR.柔争秒 - 1e-9, "%.2fs" % 值)
    chk("4b 收到下限就收住，不会收到 0（低于下限就不叫让路）",
        值 >= TYR.柔争下限 - 1e-9, "%.2fs vs 下限 %.2fs" % (值, TYR.柔争下限))


# ---------- ⑤ 并发与状态：多线程记账不串，状态能读出来历 ----------
def c5():
    TYR._柔顶清()
    错 = []

    def 记():
        try:
            for _ in range(3):
                TYR._柔顶记(True, 4.0, TYR.柔争秒)
        except Exception as e:  # noqa: BLE001
            错.append(repr(e))
    线们 = [threading.Thread(target=记) for _ in range(8)]
    [t.start() for t in 线们]
    [t.join(20) for t in 线们]
    chk("5a 八线程同时记样本不炸不串（锁是真在护）", not 错, str(错)[:120])
    chk("5b 并发后池不超上限、值有限", 0 < len(TYR._柔顶样) <= TYR.柔样顶
        and 0 < TYR._柔顶() <= TYR.严争秒, "%d 笔 %.2fs" % (len(TYR._柔顶样), TYR._柔顶()))

    根 = os.path.join(工作, "态")
    os.makedirs(根, exist_ok=True)
    推 = TYR.太易推理器(后端表=[死视], 通道=TYR.桩通道(), 争抢档="柔", 缓存根=根)
    态 = 推.状态()
    chk("5c 状态露柔封顶现值/样本数/来历三件",
        abs(float(态.get("柔封顶现") or 0) - TYR._柔顶()) < 1e-9
        and 态.get("柔封顶样") == len(TYR._柔顶样) and bool(态.get("柔封顶说")),
        str(态.get("柔封顶说"))[:70])
    闸, 轨 = 推._建闸(["v.mp4"])
    说 = (轨 or [""])[0]
    闸.停() if 闸 is not None else None
    chk("5d 轨迹里交代封顶来历（判读时不靠猜）", "柔档封顶" in 说, 说[:110])


# ---------- ⑥ 跨进程：这份自长活在进程里，重启就归零（如实报，不粉饰） ----------
def c6():
    TYR._柔顶清()
    for _ in range(3):
        TYR._柔顶记(False, TYR.柔争秒, TYR.柔争秒)
    本进 = TYR._柔顶()
    code = ("import sys,importlib;sys.path.insert(0,%r);T=importlib.import_module('太易推理');"
            "print('值',T._柔顶());print('样',len(T._柔顶样))" % HERE)
    rc, out = sub(code)
    chk("6a 本进程内已抬到 %.2fs（自长确实落在内存态里）" % 本进, 本进 > TYR.柔争秒 + 1e-9,
        "%.2fs" % 本进)
    chk("6b 新进程回来还是写死值（1.47 不跨进程，重启要重新学几轮）",
        rc == 0 and ("值 %s" % TYR.柔争秒) in out and "样 0" in out, out.strip()[:80])


# ---------- ⑦ 离线自测与零污染 ----------
def c7():
    rc, out = sub("import importlib,sys;sys.path.insert(0,%r);"
                  "T=importlib.import_module('太易推理');print('版本',T.版本)" % HERE)
    chk("7a 主文件能被新进程干净导入", rc == 0 and "TYR-1." in out, out.strip()[:80])
    r = subprocess.run([PY, MAIN, "--自测"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800, cwd=HERE)
    尾 = (r.stdout or "") + (r.stderr or "")
    行 = [x for x in 尾.splitlines() if "自测" in x and ("项" in x)]
    数 = 0
    for x in 行:
        import re as _re
        m = _re.search(r"(\d+)\s*项", x)
        if m:
            数 = int(m.group(1))
    自测数["n"] = 数
    数据["自测尾"] = 尾.strip().splitlines()[-1] if 尾.strip() else ""
    chk("7b 离线自测全过且项数不低于 795（1.47 新增项已计入）",
        r.returncode == 0 and 数 >= 795 and "全部通过" in 尾, 数据["自测尾"])


def c8():
    # 收尾清理：抽帧与素材都写在自己的临时目录里，不往系统别处赖
    留 = [p for p in (素,) if os.path.isfile(p)]
    shutil.rmtree(工作, ignore_errors=True)
    chk("8a 零污染：临时目录已清干净", not os.path.exists(工作), 工作)
    chk("8b 结论字段齐（真首帧/连跑/快机/自测项数）",
        all(k in 数据 for k in ("真首帧秒", "连跑", "快机封顶", "自测尾")),
        str(sorted(数据.keys()))[:160])


def main():
    for f in (c1, c2, c3, c4, c5, c6, c7, c8):
        try:
            f()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            chk("%s 段异常" % f.__name__, False, repr(e))
    总 = len(PASS) + len(FAIL)
    print("\n==== 真机_柔顶自长_1.47：%d/%d 过，%d 败 ====" % (len(PASS), 总, len(FAIL)))
    if FAIL:
        print("败项：" + "；".join(FAIL))
    with io.open(os.path.join(HERE, "真机_柔顶自长_1.47_结果.json"), "w", encoding="utf-8") as f:
        json.dump({"版本": getattr(TYR, "版本", ""), "过": PASS, "败": FAIL, "数据": 数据},
                  f, ensure_ascii=False, indent=2, default=str)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
