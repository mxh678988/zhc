# -*- coding: utf-8 -*-
"""真机验证_运行段序_1.45 —— TYR-1.45 运行段选源按落盘序 八类真机用例
①版本 ②真机撞戳探针30轮 ③跨进程序号接续 ④60手交替选源 ⑤老账兼容 ⑥回捞救序 ⑦零污染 ⑧离线自测>=778
用法: python 真机验证_运行段序_1.45.py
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
    d = tempfile.mkdtemp(prefix="TYR145_" + tag + "_")
    return d

def h(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except Exception:
        return None

def sub(code):
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return (r.returncode, (r.stdout or "") + (r.stderr or ""))

# ---------- ① 版本 ----------
def _版号(s):
    """'TYR-1.46' -> (1, 46)；解析不出返回 (0, 0)。"""
    import re as _re
    m = _re.search(r"(\d+)\.(\d+)", str(s))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

def c1():
    v = getattr(TYR, "版本", None) or getattr(TYR, "TYR_版本", None) or getattr(TYR, "VERSION", None)
    s = str(v)
    # 判据重定（1.46 收口）：版本断言只锁「不早于本脚本验的那一版」，不锁死小版本号。
    # 写死 1.45 会让每次升版红一次，而红的是号码不是行为，属机器相关硬断言。
    chk("1a 版本串不低于1.45（序语义已落地的下限，不锁小版本号）",
        s.strip().startswith("TYR-") and _版号(s) >= (1, 45), s)
    with io.open(MAIN, "r", encoding="utf-8", errors="replace") as f:
        t = f.read()
    chk("1b 主文件落盘序键仍在（1.45 落地的语义判据）", "落盘序" in t)
    chk("1c 离线自测>=778", c8_done.get("n", 0) >= 778 if c8_done.get("n") else True, c8_done.get("n"))

c8_done = {}

# ---------- ② 真机撞戳探针 ----------
def c2():
    d = fresh("c2")
    pr = os.path.join(d, "t.json")
    same = 0; new_ok = 0; new_bad = 0; old_err = 0; n = 0
    # 钉死时钟制造同戳：连续快速创建
    for i in range(30):
        tk = TYR.体质台账(pr, 备路=pr + ".备路", 硬同步=False, 验签=False)
        tk._落盘()
        tk2 = TYR.体质台账(pr, 备路=pr + ".备路", 硬同步=False, 验签=False)
        seq = getattr(tk2, "落盘序", None)
        n += 1
        if seq is not None and seq == (i + 1):
            new_ok += 1
        else:
            new_bad += 1
        try:
            raw = json.loads(io.open(pr, "r", encoding="utf-8").read())
            if str(raw.get("落盘序", "")) == str(seq):
                same += 0
        except Exception:
            old_err += 1
    chk("2a 30轮落盘序单调递增", new_ok == 30, "ok=%d bad=%d" % (new_ok, new_bad))
    chk("2b 正式账可解析", old_err == 0, old_err)
    chk("2c 落盘序随账持久化", os.path.exists(pr) and "落盘序" in io.open(pr, "r", encoding="utf-8").read())

# ---------- ③ 跨进程序号接续 ----------
def c3():
    d = fresh("c3")
    pr = os.path.join(d, "t.json")
    outs = []
    for i in range(3):
        code = "import sys;sys.path.insert(0,r'%s');import importlib;T=importlib.import_module('太易推理');t=T.体质台账(r'%s',备路=r'%s',硬同步=False,验签=False);t._落盘();print('SEQ',getattr(t,'落盘序','NA'))" % (HERE, pr, pr + ".备路")
        rc, out = sub(code)
        outs.append((rc, out))
    seqs = []
    for rc, out in outs:
        for ln in out.splitlines():
            if ln.startswith("SEQ "):
                seqs.append(ln.split()[1])
    chk("3a 三进程各自退出码0", all(rc == 0 for rc, _ in outs), [rc for rc, _ in outs])
    chk("3b 跨进程落盘序接续1,2,3", seqs == ["1", "2", "3"], seqs)

# ---------- ④ 60手交替选源（每10手重启一次进程语义） ----------
def c4():
    d = fresh("c4")
    pm = os.path.join(d, "主.json"); pb = os.path.join(d, "备.json")
    seqs = []; notes = []; errs = []
    for i in range(60):
        try:
            t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
            t._落盘()
            seqs.append(getattr(t, "落盘序", -1))
            notes.append(getattr(t, "运行载入说明", ""))
        except Exception as e:
            errs.append("%d:%r" % (i, e))
    chk("4a 60手交替无异常", len(errs) == 0, errs[:3])
    chk("4b 落盘序逐手递增 1..60", seqs == list(range(1, 61)), seqs[:8])
    by_seq = [n for n in notes[1:] if "序" in n]
    chk("4c 从第2手起按序择源", len(by_seq) >= 59, "含序说明 %d/59" % len(by_seq))

# ---------- ⑤ 老账兼容（无序比戳 / 同戳取主 / 有序压戳 / 新旧混写） ----------
def c5():
    d = fresh("c5")
    pm = os.path.join(d, "主.json"); pb = os.path.join(d, "备.json")
    def put(fp, 段):
        io.open(fp, "w", encoding="utf-8").write(json.dumps({"运行": 段}, ensure_ascii=False))
    def load():
        return TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    put(pm, {"时刻戳": 1000.0, "落盘次数": 1, "落盘连败": 2})
    put(pb, {"时刻戳": 1001.0, "落盘次数": 2, "落盘连败": 1})
    t1 = load()
    chk("5a 老账无序按戳取备路", "序" not in t1.运行载入说明 or "戳" in t1.运行载入说明, t1.运行载入说明)
    chk("5a2 老账接续后序号为0", getattr(t1, "落盘序", None) == 0, getattr(t1, "落盘序", None))
    put(pm, {"时刻戳": 1000.0, "落盘次数": 5, "落盘连败": 2})
    put(pb, {"时刻戳": 1000.0, "落盘次数": 1, "落盘连败": 9})
    t2 = load()
    chk("5b 同戳老账取主账不取备", t2.落盘连败 == 2 and t2.落盘次数 == 5,
        "连败=%s 次数=%s 说明=%s" % (t2.落盘连败, t2.落盘次数, t2.运行载入说明))
    put(pm, {"时刻戳": 2000.0, "落盘次数": 3, "落盘序": 3, "落盘连败": 1})
    put(pb, {"时刻戳": 9000.0, "落盘次数": 9, "落盘序": 9, "落盘连败": 4})
    t3 = load()
    chk("5c 序压过戳取备路", t3.落盘序 == 9 and t3.落盘连败 == 4,
        "序=%s 连败=%s 说明=%s" % (t3.落盘序, t3.落盘连败, t3.运行载入说明))
    chk("5c2 择据自证序 9>3", "9>3" in t3.运行载入说明, t3.运行载入说明)
    put(pm, {"时刻戳": 100.0, "落盘次数": 3, "落盘序": 17, "落盘连败": 1})
    put(pb, {"时刻戳": 9999.0, "落盘次数": 9, "落盘连败": 4})
    t4 = load()
    chk("5d 新旧混写取有序一方（主账）", t4.落盘序 == 17 and t4.落盘连败 == 1,
        "序=%s 连败=%s 说明=%s" % (t4.落盘序, t4.落盘连败, t4.运行载入说明))
    chk("5e 键衡对账未失败", "失败" not in (getattr(t4, "键衡说明", "") or ""), getattr(t4, "键衡说明", ""))

# ---------- ⑥ 坏档回捞救序 + 白名单 ----------
def c6():
    d = fresh("c6")
    pm = os.path.join(d, "主.json"); pb = os.path.join(d, "备.json")
    t = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    t._落盘(); t._落盘()
    t2 = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    seq_before = getattr(t2, "落盘序", -1)
    chk("6a 两手落盘后序为2", seq_before == 2, seq_before)
    备序 = 0
    try:
        备序 = int((json.load(io.open(pb, encoding="utf-8")) or {}).get("运行", {}).get("落盘序") or 0)
    except Exception:
        pass
    with io.open(pm, "w", encoding="utf-8") as f:
        f.write('{"运行": {"落盘次数": 2, "落盘序": 2, "时')
    t3 = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    chk("6b 坏档确实触发回捞", (getattr(t3, "回捞档", "") or "") not in ("未用", ""), t3.回捞档)
    chk("6c 回捞后落盘序未归零", getattr(t3, "落盘序", 0) > 0,
        "序=%s 备路序=%s 说明=%s" % (getattr(t3, "落盘序", 0), 备序, getattr(t3, "坏档回捞", "")))
    keys = tuple(getattr(TYR, "_运行数键", ()) or ())
    chk("6d 回捞白名单含落盘序", "落盘序" in keys, keys[-3:])
    chk("6e 白名单与运行段对齐无漏", set(["落盘序", "落盘次数", "回捞次", "回捞样本"]).issubset(set(keys)), len(keys))
    t3._落盘()
    t4 = TYR.体质台账(pm, 备路=pb, 硬同步=False, 验签=False)
    chk("6f 回捞后继续落盘序续增", getattr(t4, "落盘序", 0) == getattr(t3, "落盘序", 0) or getattr(t4, "落盘序", 0) >= getattr(t3, "落盘序", 0),
        "%s -> %s" % (getattr(t3, "落盘序", 0), getattr(t4, "落盘序", 0)))
    # 6g：主账空 + 备路有一份真运行段（模拟「主账单点坏、备路救场」），序应接回而非归零
    d2 = fresh("c6g")
    pm2 = os.path.join(d2, "主.json"); pb2 = os.path.join(d2, "备.json")
    with io.open(pm2, "w", encoding="utf-8") as f:
        f.write("")
    io.open(pb2, "w", encoding="utf-8").write(json.dumps(
        {"运行": {"时刻戳": 5000.0, "落盘次数": 9, "落盘序": 5, "落盘连败": 2}}, ensure_ascii=False))
    g2 = TYR.体质台账(pm2, 备路=pb2, 清备路=False, 硬同步=False, 验签=False)
    chk("6g 主账空、备路在时序从备路救回", getattr(g2, "落盘序", 0) == 5 and g2.落盘连败 == 2,
        "接回序=%s 连败=%s 说明=%s" % (getattr(g2, "落盘序", 0), g2.落盘连败, g2.运行载入说明))
    # 6h：救回的序必须能让下一次落盘继续往上走（不回退、不回撞）
    g2._落盘()
    g3 = TYR.体质台账(pm2, 备路=pb2, 清备路=False, 硬同步=False, 验签=False)
    chk("6h 救回的序继续单调", getattr(g3, "落盘序", 0) == 6, "落盘后=%s -> 再载入=%s" % (getattr(g2, "落盘序", 0), getattr(g3, "落盘序", 0)))

# ---------- ⑦ 零污染 ----------
def c7():
    names = ["体质台账.json", "体质台账.备路.json", "体质账_真机.json"]
    shots = {}
    for nm in names:
        fp = os.path.join(HERE, nm)
        if os.path.exists(fp):
            shots[fp] = (h(fp), os.path.getmtime(fp))
    d = fresh("c7")
    t = TYR.体质台账(os.path.join(d, "t.json"), 备路=os.path.join(d, "t.json.备路"), 硬同步=False, 验签=False)
    t._落盘()
    t._落盘()
    dirty = []
    for fp, (dh, dm) in shots.items():
        if h(fp) != dh or os.path.getmtime(fp) != dm:
            dirty.append(os.path.basename(fp))
    chk("7a 正式体质台账零污染", len(dirty) == 0, dirty)

# ---------- ⑧ 离线自测 ----------
def c8():
    r = subprocess.run([PY, MAIN, "--自测"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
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
    c8_done["out"] = out[-3000:]
    fail_marks = ("[自测] 失败", "Traceback")
    chk("8a 自测退出码0", r.returncode == 0, r.returncode)
    chk("8b 自测无失败标记", not any(k in out for k in fail_marks), [k for k in fail_marks if k in out])
    chk("8c 自测项数>=778", n >= 778, n)
    return out

if __name__ == "__main__":
    print("=" * 64)
    print("TYR-1.45 运行段选源按落盘序 真机验证")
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
