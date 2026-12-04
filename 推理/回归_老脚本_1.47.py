# -*- coding: utf-8 -*-
"""TYR-1.47 收口：老真机脚本回归

1.47 只动「柔档封顶取值」（争抢闸的 超时 从写死 3s 改成 _柔顶() 现算值），
牵动面是 争抢闸/预热让路/抽帧，所以要证明这三条链上的既有判据一条没伤：

  ① 运行段序_1.45  —— 序体系，1.47 一行没动
  ② 备路清序_1.46  —— 同批，版本断言已放宽到「不低于1.46」
  ③ 运行接续 / 预热抽帧 / 抽帧自适应 / 争抢自适应 —— 直接吃 争抢闸 的那几条

任一项 rc!=0 就是回归没守住，不许以「跟本轮改动无关」为由放过。
"""
import subprocess, os, sys, time, json, urllib.request

d = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(d, "回归_老脚本_1.47_日志.txt")
名单 = ["真机验证_运行段序_1.45.py", "真机验证_备路清序_1.46.py",
        "真机验证_运行接续.py", "真机验证_预热抽帧.py",
        "真机验证_抽帧自适应.py", "真机验证_争抢自适应.py"]

def _显存余秒(超时=1.5):
    """问本机 ollama 还有多少秒驻留余量；问不到就返回 None（不当作阻塞理由）。"""
    try:
        r = urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=超时)
        d = json.loads(r.read().decode("utf-8", "replace"))
        ms = [m.get("expires_at") or "" for m in (d.get("models") or [])]
        if not ms:
            return 0.0
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        best = 0.0
        for s2 in ms:
            try:
                t2 = datetime.datetime.fromisoformat(s2.replace("Z", "+00:00"))
                best = max(best, (t2 - now).total_seconds())
            except Exception:
                pass
        return best
    except Exception:
        return None

def _等机器冷(上限=90.0):
    """上一个脚本刚跑完重链，显卡/CPU 未回落时接着跑，端到端耗时会整体上浮。
    这里等它落下来再开下一个，避免把机器余热记成机制回归。"""
    起 = time.time()
    time.sleep(8.0)
    while time.time() - 起 < 上限:
        余 = _显存余秒()
        if 余 is None or 余 <= 0:
            break
        time.sleep(5.0)
    剩 = max(0.0, 12.0 - (time.time() - 起))
    if 剩:
        time.sleep(剩)
    return time.time() - 起

败 = []
with open(LOG, "w", encoding="utf-8") as lg:
    for _i, name in enumerate(名单):
        if _i:
            冷 = _等机器冷()
            print("---- 机器冷却 %.1fs ----" % 冷)
            lg.write("\n---- 机器冷却 %.1fs ----\n" % 冷)
        lg.write("\n\n########## %s ##########\n" % name)
        lg.flush()
        try:
            r = subprocess.run([sys.executable, "-X", "utf8", name], cwd=d,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600)
            out = r.stdout.decode("utf-8", "replace")
            rc = r.returncode
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode("utf-8", "replace") + "\n[超时]"
            rc = -9
        lg.write(out)
        lg.write("\n[rc] %d\n" % rc)
        lg.flush()
        tail = [ln for ln in out.splitlines() if ln.startswith("RESULT:") or "通过 " in ln][-1:]
        print("%-32s rc=%d  %s" % (name, rc, tail))
        if rc != 0:
            败.append(name)
print("LOG:", LOG)
print("==== 1.47 老脚本回归：%d/%d 守住 ====" % (len(名单) - len(败), len(名单)))
if 败:
    print("败项：", 败)
