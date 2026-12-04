# -*- coding: utf-8 -*-
"""真机验证_柔顶接续_1.48 —— TYR-1.48 柔档封顶跨进程接续

验的不是"多了几个函数"，而是四件真事：
  ① 真落盘、真退出、真新进程：上一进程学到的封顶与首帧样本，新进程能不能接回来
     （这是 1.47 缺的那一环——重启就从 3.0s 重新学，前几轮白等）；
  ② 接回来的封顶真进了闸：新进程第一轮建闸就用它，不等学几轮就直接命中；
  ③ 脏账不害人：手改 999 / 写成"坏" / 样本全是垃圾，一律接不住也不炸（先验后用）；
  ④ 锁序不成环：落盘持 self._锁 时又调 _柔顶取 取 _柔顶锁，并发压一遍不许自锁。

分工声明（哪段真、哪段构造）：
  · 真：真 json 文件、真 os.replace、真子进程（subprocess 起真 python）、真 ffmpeg 出图、
        真争抢闸盯真文件、真线程并发；
  · 构造：①「本机首帧几秒」这串空手样本值由脚本给定（同 1.47 c3 用钉的哲学——被验的
        是跨进程接续，不是 ffmpeg 快慢；ffmpeg 快慢 1.47 已单独验过）。
只读本地磁盘与本地进程，不联网、不读密钥；收尾清掉临时目录。
用法：python 真机验证_柔顶接续_1.48.py
"""
import sys, os, io, json, time, shutil, tempfile, textwrap, subprocess, importlib
import threading, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TYR = importlib.import_module("太易推理")
柔顶段键 = TYR.柔顶段键
柔顶样键 = TYR.柔顶样键

PY = sys.executable
MAIN = os.path.abspath(os.path.join(HERE, "太易推理.py"))
FF = shutil.which("ffmpeg") or r"D:\Program Files\ffmpeg-master-latest-win64-gpl-shared\bin\ffmpeg.exe"

PASS, FAIL = [], []
数据 = {}


def chk(名, 条件, 附=""):
    (PASS if 条件 else FAIL).append(名)
    print(("[过] " if 条件 else "[败] ") + 名 + (("  " + str(附)) if 附 else ""))


def hash文件(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""


工作 = os.path.join(tempfile.gettempdir(), "TYR148_真机")
shutil.rmtree(工作, ignore_errors=True)
os.makedirs(工作, exist_ok=True)
素 = os.path.join(工作, "素材48.mp4")

# 真机子进程模板：模式="学" 记样本后落盘退出；模式="接" 载入接续后建闸真抽帧
子模板 = textwrap.dedent('''
    # -*- coding: utf-8 -*-
    import sys, os, json, time, threading, subprocess, importlib
    HERE = {HERE!r}
    素 = {素!r}
    FF = {FF!r}
    账 = {账!r}
    根 = {根!r}
    模式 = {模式!r}
    钉 = {钉!r}
    sys.path.insert(0, HERE)
    T = importlib.import_module("太易推理")
    台 = T.体质台账(账, 备路=账 + "_备路", 硬同步=False, 验签=False)
    接说 = str(getattr(台, "柔顶接续", ""))
    载说 = str(getattr(台, "运行载入说明", ""))
    起值 = round(float(T._柔顶()), 4)
    if 模式 == "学":
        T._柔顶清()
        for v in (5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0):
            T._柔顶记(False, v, v)
        值 = round(float(T._柔顶()), 4)
        成 = bool(台._落盘())
        print("RES", json.dumps({{"模式": 模式, "起值": 起值, "值": 值, "样": len(T._柔顶样),
                                 "落盘成": 成, "接说": 接说, "载说": 载说}}, ensure_ascii=False))
        raise SystemExit(0)
    os.makedirs(根, exist_ok=True)
    死 = T.后端("死视", "ollama", 0, "土", ("*",),
                "http://127.0.0.1:1/v1/chat/completions", "qwen2.5vl:7b", "", 0.0, 30.0, True)
    推 = T.太易推理器(后端表=[死], 通道=T.桩通道(延迟=0.01), 争抢档="柔", 缓存根=根)
    闸, 轨 = 推._建闸(["v.mp4"])
    封 = round(float(闸.超时), 4) if 闸 is not None else 0.0
    目 = os.path.join(根, "帧_0")
    os.makedirs(目, exist_ok=True)
    出 = os.path.join(目, "首.jpg")
    try:
        os.remove(出)
    except OSError:
        pass
    落 = [None]
    def 跑():
        time.sleep(钉)
        起 = time.time()
        p = subprocess.Popen([FF, "-y", "-i", 素, "-ss", "0", "-frames:v", "1",
                              "-q:v", "2", 出],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while p.poll() is None:
                if 落[0] is None:
                    try:
                        if os.path.getsize(出) > 0:
                            落[0] = round(time.time() - 起, 3)
                    except OSError:
                        pass
                time.sleep(0.005)
        finally:
            try:
                p.wait(timeout=300)
            except Exception:
                p.kill()
    th = threading.Thread(target=跑, daemon=True)
    th.start()
    线, 盒 = 推._起预热(死, 0.0, 闸=闸, 档="柔")
    try:
        线.join(10.0)
    except Exception:
        pass
    th.join(300)
    if 闸 is not None:
        闸.停()
    print("RES", json.dumps({{"模式": 模式, "起值": 起值, "封": 封, "命中": bool(盒.get("命中")),
                             "等信": round(float(盒.get("等信") or 0.0), 3), "落": 落[0],
                             "接说": 接说, "载说": 载说, "轨": (轨 or [""])[0][:120]}},
                           ensure_ascii=False))
''')


def 跑子(模式, 账, 根, 钉=0.0, timeout=300):
    """真起一个 python 子进程跑模板，返回 (rc, 解析出的 dict, 原始输出)。"""
    码 = 子模板.format(HERE=HERE, 素=素, FF=FF, 账=账, 根=根, 模式=模式, 钉=float(钉))
    路 = os.path.join(工作, "子_%s_%d.py" % (模式, int(time.time() * 1000) % 100000))
    with io.open(路, "w", encoding="utf-8") as f:
        f.write(码)
    r = subprocess.run([PY, 路], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, cwd=HERE)
    尾 = (r.stdout or "") + (r.stderr or "")
    出 = {}
    for 行 in 尾.splitlines():
        if 行.startswith("RES "):
            try:
                出 = json.loads(行[4:])
            except ValueError:
                出 = {}
    return r.returncode, 出, 尾


# ---------- ① 落地痕迹：代码里真接上了 ----------
def c1():
    s = str(getattr(TYR, "版本", ""))
    chk("1a 版本串为 TYR-1.48", s.strip().endswith("1.48"), s)
    with io.open(MAIN, "r", encoding="utf-8", errors="replace") as f:
        t = f.read()
    chk("1b 柔顶接续三件套齐全（取/续/入段）",
        all(x in t for x in ("def _柔顶取(", "def _柔顶续(", "def _柔顶入段(", "def _柔顶夹(")))
    chk("1c 运行段真并入了封顶（不是另开一本会漂移的账）", "**_柔顶入段()," in t)
    chk("1d 载入时真按运行段的源接续（主账/备路/回捞同一判据）",
        "_柔顶续(源.get(柔顶段键), 源.get(柔顶样键))" in t)
    chk("1e 状态露封顶来源（接回来的值不许冒充本次实测）", '"柔封顶源"' in t)
    chk("1f 坏档回捞认得封顶（数值救、样本不救）",
        柔顶段键 in t and "柔顶样键)" in t and "_不救键 = (\"" in t)


# ---------- ② 真跨进程：落盘 → 退出 → 新进程接回来并直接命中 ----------
def c2():
    if not (os.path.isfile(素) and os.path.getsize(素) > 10000):
        r = subprocess.run([FF, "-y", "-f", "lavfi",
                            "-i", "testsrc=size=1920x1080:rate=30:duration=60",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                            素], capture_output=True, timeout=300)
        数据["造素材返回"] = r.returncode
    chk("2a 素材造得出来（裸 ffmpeg 现造 60s 1080p，不靠本机已有文件）",
        os.path.isfile(素) and os.path.getsize(素) > 10000,
        "返回 %s 大小 %s" % (数据.get("造素材返回"), os.path.getsize(素) if os.path.isfile(素) else 0))

    账 = os.path.join(工作, "账48", "体质台账.json")
    os.makedirs(os.path.dirname(账), exist_ok=True)

    # 进程一：真记账、真落盘、然后退出（内存态随进程消失）
    rcA, A, 尾A = 跑子("学", 账, os.path.join(工作, "根A"))
    数据["子A"] = A
    chk("2b 子进程一跑完就退（真进程边界，不是清个变量冒充）", rcA == 0 and bool(A), 尾A.strip()[:100])
    chk("2c 进程一里封顶真抬离写死值（学得快慢不论，抬了才有得接）",
        A.get("值", 0) > TYR.柔争秒 + 1e-9, "起 %.2fs → 止 %.2fs（%d 笔）"
        % (float(A.get("起值") or 0), float(A.get("值") or 0), int(A.get("样") or 0)))
    盘 = {}
    try:
        with io.open(账, "r", encoding="utf-8") as f:
            盘 = (json.load(f) or {}).get("运行") or {}
    except Exception as e:  # noqa: BLE001
        数据["读账异常"] = repr(e)
    数据["账柔顶"] = 盘.get(柔顶段键)
    数据["账柔顶样"] = len(盘.get(柔顶样键) or [])
    chk("2d 封顶与样本真写进了盘上的运行段（不是只在内存里打了个转）",
        bool(A.get("落盘成")) and abs(float(盘.get(柔顶段键) or 0) - float(A.get("值") or 0)) < 1e-9
        and len(盘.get(柔顶样键) or []) == int(A.get("样") or 0),
        "账上封顶 %s、样本 %s 笔" % (盘.get(柔顶段键), len(盘.get(柔顶样键) or [])))

    # 进程二：全新进程，载入即接续，第一轮就用接回来的封顶建闸并真抽帧
    钉 = 3.5
    rcB, B, 尾B = 跑子("接", 账, os.path.join(工作, "根B"), 钉=钉)
    数据["子B"] = B
    数据["钉"] = 钉
    chk("2e 新进程把封顶接回来了（等于上一个进程学到的值，不是写死 3s）",
        rcB == 0 and abs(float(B.get("起值") or 0) - float(A.get("值") or 0)) < 1e-9,
        "新进程起值 %.2fs vs 旧进程止值 %.2fs" % (float(B.get("起值") or 0), float(A.get("值") or 0)))
    chk("2f 接续说明写得清「是接回来的」（判读不会把老值当本次实测）",
        "接续" in str(B.get("接说") or ""), str(B.get("接说"))[:90])
    chk("2g 新进程第一轮建闸就用接回值（不再从写死 3s 起）",
        abs(float(B.get("封") or 0) - float(B.get("起值") or 0)) < 1e-6,
        "闸超时 %.2fs" % float(B.get("封") or 0))
    chk("2h 新进程第一轮就真等到首帧（重启不再白等前几轮——1.47 的病根被拔掉）",
        bool(B.get("命中")), "命中 %s、等信 %.2fs、ffmpeg %.2fs、封顶 %.2fs"
        % (B.get("命中"), float(B.get("等信") or 0), float(B.get("落") or 0), float(B.get("封") or 0)))
    chk("2i 等信贴着该轮真落盘（闸测的是真文件真时刻，不是估的）",
        bool(B.get("命中")) and abs(float(B.get("等信") or 0) - (钉 + float(B.get("落") or 0))) <= 0.6,
        "等信 %.2fs vs 钉 %g + ffmpeg %s" % (float(B.get("等信") or 0), 钉, B.get("落")))


# ---------- ③ 脏账不害人：手改 / 写坏 / 全是垃圾 ----------
def c3():
    账 = os.path.join(工作, "账48", "体质台账.json")
    with io.open(账, "r", encoding="utf-8") as f:
        原 = json.load(f)
    坏 = json.loads(json.dumps(原))
    坏["运行"][柔顶段键] = 999
    坏["运行"][柔顶样键] = [[True, 30.0], ["坏"], [True, "x"]]
    路坏 = os.path.join(工作, "账48", "手改999.json")
    with io.open(路坏, "w", encoding="utf-8") as f:
        json.dump(坏, f, ensure_ascii=False)
    TYR._柔顶清()
    台 = TYR.体质台账(路坏, 备路="", 硬同步=False, 验签=False)
    chk("3a 手改成 999s 不许接（否则此后每轮干等 999s）",
        abs(TYR._柔顶() - TYR.严争秒) < 1e-9, "接回 %.2fs（严档上限 %.2fs）"
        % (TYR._柔顶(), TYR.严争秒))
    chk("3b 手改成 999 时的样本也夹回上限（30s 的样本会顶到严档，不许原样进池）",
        len(TYR._柔顶样) == 1 and abs(float(TYR._柔顶样[0][1]) - TYR.严争秒) < 1e-9,
        str(TYR._柔顶样))

    坏2 = json.loads(json.dumps(原))
    坏2["运行"][柔顶段键] = "坏"
    路坏2 = os.path.join(工作, "账48", "手改坏.json")
    with io.open(路坏2, "w", encoding="utf-8") as f:
        json.dump(坏2, f, ensure_ascii=False)
    TYR._柔顶清()
    台2 = TYR.体质台账(路坏2, 备路="", 硬同步=False, 验签=False)
    chk("3c 写成「坏」就等于没有：起于写死值、样本不接、说明写明不可用",
        abs(TYR._柔顶() - TYR.柔争秒) < 1e-9 and len(TYR._柔顶样) == 0
        and "不可用" in str(台2.柔顶接续), str(台2.柔顶接续)[:80])

    TYR._柔顶清()
    台2._落盘()
    with io.open(路坏2, "r", encoding="utf-8") as f:
        回 = (json.load(f) or {}).get("运行") or {}
    chk("3d 脏账能自愈：下一次落盘把合法封顶写回去（不必人工干预）",
        abs(float(回.get(柔顶段键) or 0) - TYR.柔争秒) < 1e-9,
        "账上 %s" % 回.get(柔顶段键))


# ---------- ④ 主账写不进：封顶随备路走 ----------
def c4():
    堵 = os.path.join(工作, "主账写不进48")
    os.makedirs(堵, exist_ok=True)
    备 = os.path.join(工作, "备路48.json")
    TYR._柔顶清()
    for v in (5.0, 5.0, 5.0, 5.0, 5.0, 5.0):
        TYR._柔顶记(False, v, v)
    真值 = round(TYR._柔顶(), 4)
    台 = TYR.体质台账(堵, 备路=备, 硬同步=False, 验签=False)
    成 = 台._落盘()
    with io.open(备, "r", encoding="utf-8") as f:
        备段 = (json.load(f) or {}).get("运行") or {}
    数据["备路封顶"] = 备段.get(柔顶段键)
    chk("4a 主账真写不进（路径给的是目录，物理上不可能成）", not 成, "落盘成=%s" % 成)
    chk("4b 备路里带着封顶（「只剩备路」那条路不许白白丢掉这台机器的首帧手感）",
        abs(float(备段.get(柔顶段键) or 0) - 真值) < 1e-9, "备路 %s vs 内存 %.2f"
        % (备段.get(柔顶段键), 真值))
    TYR._柔顶清()
    台2 = TYR.体质台账(堵, 备路=备, 硬同步=False, 验签=False)
    chk("4c 新进程（主账仍坏）从备路接回封顶（接续不挑账的贵贱）",
        abs(TYR._柔顶() - 真值) < 1e-9, "接回 %.2fs vs 原 %.2fs" % (TYR._柔顶(), 真值))


# ---------- ⑤ 首启与老账：没有这两键也得照常过日子 ----------
def c5():
    空 = os.path.join(工作, "首启48", "体质台账.json")
    os.makedirs(os.path.dirname(空), exist_ok=True)
    TYR._柔顶清()
    台 = TYR.体质台账(空, 备路=空 + ".备路", 硬同步=False, 验签=False)
    chk("5a 首启（什么账都没有）：封顶起于写死值，说明写明无账可接",
        abs(TYR._柔顶() - TYR.柔争秒) < 1e-9 and "无运行账可接续" in str(台.柔顶接续),
        str(台.柔顶接续)[:70])

    老 = os.path.join(工作, "老账48.json")
    with io.open(老, "w", encoding="utf-8") as f:
        json.dump({"版本": 1, "运行": {"落盘次数": 5, "落盘序": 3, "时刻戳": time.time()},
                   "域": {}}, f, ensure_ascii=False)
    TYR._柔顶清()
    台2 = TYR.体质台账(老, 备路="", 硬同步=False, 验签=False)
    chk("5b 老账（没有柔顶两键）不炸、计数照读、封顶不被瞎动",
        abs(TYR._柔顶() - TYR.柔争秒) < 1e-9 and 台2.落盘次数 == 5
        and "不可用" in str(台2.柔顶接续),
        "落盘次 %s / %s" % (台2.落盘次数, str(台2.柔顶接续)[:50]))
    台2._落盘()
    with io.open(老, "r", encoding="utf-8") as f:
        老段 = (json.load(f) or {}).get("运行") or {}
    chk("5c 老账落一次盘就把柔顶两键补上（升版后自动补齐，不用迁移脚本）",
        abs(float(老段.get(柔顶段键) or 0) - TYR.柔争秒) < 1e-9 and 柔顶样键 in 老段,
        "补上 %s=%s、%s %d 笔" % (柔顶段键, 老段.get(柔顶段键), 柔顶样键,
                                 len(老段.get(柔顶样键) or [])))


# ---------- ⑥ 锁序不成环：落盘取 self._锁 时又要取 _柔顶锁 ----------
def c6():
    账 = os.path.join(工作, "并发48", "体质台账.json")
    os.makedirs(os.path.dirname(账), exist_ok=True)
    TYR._柔顶清()
    台 = TYR.体质台账(账, 备路=账 + ".备路", 硬同步=False, 验签=False)
    错 = []
    停 = threading.Event()

    def 记():
        try:
            while not 停.is_set():
                TYR._柔顶记(True, 4.5, TYR.柔争秒)
        except Exception as e:  # noqa: BLE001
            错.append(repr(e))

    def 滑():
        try:
            for _ in range(20):
                台._落盘()
        except Exception as e:  # noqa: BLE001
            错.append(repr(e))

    线们 = [threading.Thread(target=记, daemon=True) for _ in range(8)]
    线们.append(threading.Thread(target=滑, daemon=True))
    [t.start() for t in 线们]
    线们[-1].join(90)          # 落盘那路跑完；自锁的话这里就超时
    卡 = 线们[-1].is_alive()
    停.set()
    [t.join(20) for t in 线们]
    数据["并发"] = {"卡死": 卡, "错": 错[:3], "落盘次": 台.落盘次数}
    chk("6a 八路记样本与落盘并行不死锁（锁序成环的话这里会挂住 90s）", not 卡,
        "落盘 %d 次" % 台.落盘次数)
    chk("6b 并发下不炸不错（两把锁真在护各自的账）", not 错, str(错)[:120])
    with io.open(账, "r", encoding="utf-8") as f:
        段 = (json.load(f) or {}).get("运行") or {}
    chk("6c 并发落盘的账里封顶与样本没撕裂（值是数、样是表、样数不超上限）",
        isinstance(段.get(柔顶段键), (int, float))
        and isinstance(段.get(柔顶样键), list) and len(段.get(柔顶样键) or []) <= TYR.柔样顶
        and 0 < float(段.get(柔顶段键) or 0) <= TYR.严争秒,
        "账上 %s / %d 笔" % (段.get(柔顶段键), len(段.get(柔顶样键) or [])))


# ---------- ⑦ 离线自测不写正式账 + 零污染 ----------
def c7():
    正式 = os.path.join(HERE, "体质台账.json")
    前 = hash文件(正式)
    r = subprocess.run([PY, MAIN, "--自测"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800, cwd=HERE)
    尾 = (r.stdout or "") + (r.stderr or "")
    数 = 0
    import re as _re
    for x in 尾.splitlines():
        m = _re.search(r"(\d+)\s*项", x)
        if m and "自测" in x:
            数 = int(m.group(1))
    数据["自测尾"] = 尾.strip().splitlines()[-1] if 尾.strip() else ""
    chk("7a 离线自测全过且 1.48 新增项已计入（≥810 项）",
        r.returncode == 0 and 数 >= 810 and "全部通过" in 尾, 数据["自测尾"])
    chk("7b 自测没动正式 体质台账.json（哈希前后一致）", hash文件(正式) == 前,
        "前 %s 后 %s" % (前[:12], hash文件(正式)[:12]))


def c8():
    shutil.rmtree(工作, ignore_errors=True)
    chk("8a 零污染：临时目录已清干净", not os.path.exists(工作), 工作)
    chk("8b 结论字段齐（子A/子B/账柔顶/钉/自测尾）",
        all(k in 数据 for k in ("子A", "子B", "账柔顶", "钉", "自测尾")),
        str(sorted(数据.keys()))[:170])


def main():
    for f in (c1, c2, c3, c4, c5, c6, c7, c8):
        try:
            f()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            chk("%s 段异常" % f.__name__, False, repr(e))
    总 = len(PASS) + len(FAIL)
    print("\n==== 真机_柔顶接续_1.48：%d/%d 过，%d 败 ====" % (len(PASS), 总, len(FAIL)))
    if FAIL:
        print("败项：" + "；".join(FAIL))
    with io.open(os.path.join(HERE, "真机_柔顶接续_1.48_结果.json"), "w", encoding="utf-8") as f:
        json.dump({"版本": getattr(TYR, "版本", ""), "过": PASS, "败": FAIL, "数据": 数据},
                  f, ensure_ascii=False, indent=2, default=str)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
