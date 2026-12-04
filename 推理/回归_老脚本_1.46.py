# -*- coding: utf-8 -*-
"""TYR-1.46 收口：老真机脚本回归（1.46 只动备路清理，须证明没伤既有判据）"""
import subprocess, os, sys

d = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(d, "回归_老脚本_1.46_日志.txt")
名单 = ["真机验证_运行段序_1.45.py", "真机验证_运行接续.py",
        "真机验证_预热抽帧.py", "真机验证_抽帧自适应.py", "真机验证_争抢自适应.py"]

with open(LOG, "w", encoding="utf-8") as lg:
    for name in 名单:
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
        print("%-32s rc=%d  %s" % (name, rc,
              [ln for ln in out.splitlines() if ln.startswith("RESULT:") or "通过 " in ln][-1:]))
print("LOG:", LOG)
