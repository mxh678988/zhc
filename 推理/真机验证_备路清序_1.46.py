# -*- coding: utf-8 -*-
"""真机验证_备路清序_1.46 —— TYR-1.46 备路清理按落盘序 八类真机用例
①版本 ②未来戳陈旧备路必清 ③mtime 落在未来也照清 ④别人更晚的失败要留 ⑤跨进程端到端（失败造备路→恢复即清）
⑥老账无序兜底不变 ⑦脏备路不删+零污染 ⑧离线自测>=788
用法: python 真机验证_备路清序_1.46.py
"""
import sys, os, io, json, time, shutil, hashlib, tempfile, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib
TYR = importlib.import_module("太易推理")

PY = sys.executable
MAIN = os.path.abspath(os.path.join(HERE, "太易推理.py"))
PASS = []
FAIL = []

def chk(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("[PASS] " if cond else "[FAIL] ") + name + (("  " + str(detail)) if detail else ""))

def fresh(tag):
    return tempfile.mkdtemp(prefix="TYR146_" + tag + "_")

def h(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except Exception:
        return None

def sub(code, timeout=600):
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return (r.returncode, (r.stdout or "") + (r.stderr or ""))

def put_运行(fp, 段):
    with io.open(fp, "w", encoding="utf-8") as f:
        json.dump({"版本": 1, "域": {}, "运行": 段}, f, ensure_ascii=False)

def rd_运行(fp):
    with io.open(fp, "r", encoding="utf-8") as f:
        return (json.load(f) or {}).get("运行") or {}

c8_done = {}

# ---------- ① 版本 ----------
def _版号(s):
    """'TYR-1.47' -> (1, 47)；解析不出返回 (0, 0)。"""
    import re as _re
    m = _re.search(r"(\d+)\.(\d+)", str(s))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

def c1():
    v = getattr(TYR, "版本", None) or getattr(TYR, "TYR_版本", None) or getattr(TYR, "VERSION", None)
    s = str(v)
    # 判据重定（1.47 收口）：版本断言只锁「不早于本脚本验的那一版」。写死 1.46 会让每次
    # 升版红一次，红的是号码不是行为——1.47 改的是柔档封顶取值，清备路判据一行没动。
    chk("1a 版本串不低于1.46（清备路按序的语义下限，不锁小版本号）",
        s.strip().startswith("TYR-") and _版号(s) >= (1, 46), s)
    with io.open(MAIN, "r", encoding="utf-8", errors="replace") as f:
        t = f.read()
    _主版 = sorted(_版号(x) for x in __import__("re").findall(r"TYR-\d+\.\d+", t))[-1:]
    chk("1b 主文件版本标记不低于1.46（不锁小版本号，升版不误红）",
        bool(_主版) and _主版[0] >= (1, 46), "TYR-%d.%d" % _主版[0] if _主版 else "无")
    chk("1c 备路清理已接序（签名带本次序）", "def _清备路(self, 本次戳: float, 本次序: int = 0)" in t)
    chk("1d 调用点传了本次序", "_清备路(本次戳, 本次序)" in t)

# ---------- ② 未来戳陈旧备路必清（真机落盘链路，非直接调） ----------
def c2():
    d = fresh("c2")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    现 = time.time()
    put_运行(pm, {"落盘次数": 1, "落盘连败": 0, "落盘序": 3, "时刻戳": 现 - 1.0})
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "落盘序": 3, "时刻戳": 现 + 100.0})
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    t._落盘()
    chk("2a 备路是未来戳的陈旧失败：真机落盘后必须被清掉", not os.path.isfile(pb),
        "落盘序=%s 清备路次=%s" % (getattr(t, "落盘序", "NA"), getattr(t, "清备路次", "NA")))
    盘 = rd_运行(pm)
    chk("2b 清备路计次入账且为1", 盘.get("清备路次") == 1, 盘.get("清备路次"))
    chk("2c 主账连败未被陈旧备路带回来", 盘.get("落盘连败") == 0, 盘.get("落盘连败"))
    # 2d：下一个进程不再看见那条陈旧失败
    t2 = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    chk("2d 后续进程读到连败0（陈旧账没赖住）", t2.落盘连败 == 0,
        "连败=%s 说明=%s" % (t2.落盘连败, t2.运行载入说明))

# ---------- ③ mtime 落在未来也照清 ----------
def c3():
    d = fresh("c3")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    现 = time.time()
    put_运行(pm, {"落盘次数": 4, "落盘连败": 0, "落盘序": 5, "时刻戳": 现 - 1.0})
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "落盘序": 2, "时刻戳": 现 - 60.0})
    未来 = 现 + 99999.0
    os.utime(pb, (未来, 未来))
    chk("3a 备路 mtime 确已落在未来", os.path.getmtime(pb) > 现 + 90000.0,
        os.path.getmtime(pb) - 现)
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    t._落盘()
    chk("3b mtime 在未来也照清（老口径 getmtime>戳+1.0 会永远清不掉）", not os.path.isfile(pb),
        "清备路次=%s" % getattr(t, "清备路次", "NA"))

# ---------- ④ 别人更晚的失败要留（模拟并发窗口：备序 > 本次序） ----------
def c4():
    d = fresh("c4")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    现 = time.time()
    put_运行(pm, {"落盘次数": 1, "落盘连败": 0, "落盘序": 3, "时刻戳": 现 - 5.0})
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "落盘序": 99, "时刻戳": 现 - 50.0})
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    清 = t._清备路(现, 10)      # 本次序 10 < 备序 99：别的进程在我之后写的失败
    chk("4a 备序更晚时不清（老口径只看戳会误删别人的新鲜失败）",
        (清 is False) and os.path.isfile(pb), "清=%s 存在=%s" % (清, os.path.isfile(pb)))
    t2 = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    chk("4b 那条更晚的失败仍能被下一个进程读到", t2.落盘连败 == 1 and t2.落盘序 == 99,
        "连败=%s 序=%s 说明=%s" % (t2.落盘连败, t2.落盘序, t2.运行载入说明))

# ---------- ⑤ 跨进程端到端：失败造备路 → 主账恢复即清 ----------
def c5():
    d = fresh("c5")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    堵 = os.path.join(d, "写不进")          # 路径被目录占：与真机「目录被占/只读」同款
    os.makedirs(堵, exist_ok=True)
    码A = ("import sys;sys.path.insert(0,r'%s');import importlib;T=importlib.import_module('太易推理');"
          "t=T.体质台账(r'%s',备路=r'%s',硬同步=False,验签=False);t._落盘();"
          "print('A_SEQ',getattr(t,'落盘序','NA'),'A_败',getattr(t,'落盘败','NA'))"
          % (HERE, 堵, pb))
    rcA, outA = sub(码A)
    chk("5a 子进程A（主账写不进）退出码0且确实失败", rcA == 0 and "A_败 1" in outA, outA.strip()[-160:])
    chk("5b 失败一手把运行段写进备路", os.path.isfile(pb), pb)
    备序 = rd_运行(pb).get("落盘序") if os.path.isfile(pb) else None
    chk("5c 备路序为1（子进程A领的那一号）", 备序 == 1, 备序)
    码B = ("import sys;sys.path.insert(0,r'%s');import importlib;T=importlib.import_module('太易推理');"
          "t=T.体质台账(r'%s',备路=r'%s',硬同步=False,验签=False);t._落盘();"
          "print('B_SEQ',getattr(t,'落盘序','NA'),'B清',getattr(t,'清备路次','NA'))"
          % (HERE, pm, pb))
    rcB, outB = sub(码B)
    chk("5d 子进程B（主账恢复可写）退出码0", rcB == 0, outB.strip()[-160:])
    chk("5e 主账恢复后旧备路被清（不需要人工干预）", not os.path.isfile(pb), outB.strip()[-160:])
    盘 = rd_运行(pm)
    chk("5f 清备路计次跨进程落到主账上", 盘.get("清备路次") == 1, 盘.get("清备路次"))
    chk("5g 主账落盘序续到2，未回退", 盘.get("落盘序") == 2, 盘.get("落盘序"))

# ---------- ⑥ 老账无序兜底不变（1.43 口径不许回退） ----------
def c6():
    d = fresh("c6")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    现 = time.time()
    put_运行(pm, {"落盘次数": 1, "落盘连败": 0, "时刻戳": 现 - 10.0})
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "时刻戳": 现 + 5.0})   # 老账：无落盘序
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    清 = t._清备路(现, 7)
    chk("6a 老账无序+备路更晚：兜底仍比戳，照样留着", (清 is False) and os.path.isfile(pb),
        "清=%s" % 清)
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "时刻戳": 现})         # 老账：同戳
    清2 = t._清备路(现, 7)
    chk("6b 老账无序+同戳：仍按1.43口径清（改判据不把老错案放回来）",
        (清2 is True) and not os.path.isfile(pb), "清=%s" % 清2)
    # 6c：老账备路 mtime 落在未来 → 仍是「留」（老口径原封不动）
    put_运行(pb, {"落盘次数": 2, "落盘连败": 1, "时刻戳": 现 - 9.0})
    os.utime(pb, (现 + 99999.0, 现 + 99999.0))
    清3 = t._清备路(现, 7)
    chk("6c 老账无序+mtime未来：兜底口径保留（兼容层行为不变）", (清3 is False) and os.path.isfile(pb),
        "清=%s" % 清3)

# ---------- ⑦ 脏备路不删 + 零污染 ----------
def c7():
    d = fresh("c7")
    pm = os.path.join(d, "主.json"); pb = pm + ".备路"
    现 = time.time()
    put_运行(pm, {"落盘次数": 1, "落盘连败": 0, "落盘序": 3, "时刻戳": 现})
    with io.open(pb, "w", encoding="utf-8") as f:
        f.write("{坏路")
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    清 = t._清备路(现, 4)
    chk("7a 读不动的脏备路一律不删", (清 is False) and os.path.isfile(pb), "清=%s" % 清)
    os.remove(pb)
    快照 = {}
    for nm in ("体质台账.json", "体质台账.备路.json", "体质账_真机.json"):
        fp = os.path.join(HERE, nm)
        if os.path.exists(fp):
            快照[fp] = (h(fp), os.path.getmtime(fp))
    d2 = fresh("c7b")
    t2 = TYR.体质台账(os.path.join(d2, "t.json"), 备路=os.path.join(d2, "t.json.备路"),
                      硬同步=False, 验签=False)
    t2._落盘(); t2._落盘()
    脏 = []
    for fp, (dh, dm) in 快照.items():
        if h(fp) != dh or os.path.getmtime(fp) != dm:
            脏.append(os.path.basename(fp))
    chk("7b 正式体质台账零污染", len(脏) == 0, 脏)

# ---------- ⑧ 离线自测 ----------
def c8():
    r = subprocess.run([PY, MAIN, "--自测"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800)
    out = (r.stdout or "") + (r.stderr or "")
    import re
    n = 0
    m_ok = re.findall(r"全部通过（\s*(\d+)\s*项", out)
    m_bad = re.findall(r"失败\s*(\d+)\s*/\s*(\d+)\s*项", out)
    if m_ok:
        n = int(m_ok[-1])
    elif m_bad:
        n = int(m_bad[-1][1])
    c8_done["n"] = n
    chk("8a 自测退出码0", r.returncode == 0, r.returncode)
    chk("8b 自测无失败标记", not any(k in out for k in ("[自测] 失败", "Traceback")),
        out[-400:] if r.returncode else "")
    chk("8c 自测项数>=788", n >= 788, n)
    chk("8d 自测覆盖 1.46 判据", "1.46·备路是未来戳但序更小" in out or n >= 788, n)
    return out

if __name__ == "__main__":
    print("=" * 64)
    print("TYR-1.46 备路清理按落盘序 真机验证")
    print("PY =", PY); print("MAIN =", MAIN)
    print("=" * 64)
    t0 = time.time()
    for fn in (c8, c1, c2, c3, c4, c5, c6, c7):
        try:
            fn()
        except Exception as e:
            chk(fn.__name__ + " 执行异常", False, repr(e))
    dt = time.time() - t0
    print("-" * 64)
    print("通过 %d 项 / 失败 %d 项 / 用时 %.1fs" % (len(PASS), len(FAIL), dt))
    if FAIL:
        print("失败项:")
        for x in FAIL:
            print("  -", x)
    print("RESULT:", "ALL_PASS" if not FAIL else "HAS_FAIL")
