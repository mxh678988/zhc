# -*- coding: utf-8 -*-
import subprocess, os, sys
d = os.path.dirname(os.path.abspath(__file__))
for name in ["真机验证_预热抽帧.py", "真机验证_争抢自适应.py"]:
    with open(os.path.join(d, "真机_三份回归_1.45_日志.txt"), "a", encoding="utf-8") as lg:
        lg.write("\n\n########## " + name + " ##########\n")
        lg.flush()
        r = subprocess.run([sys.executable, "-X", "utf8", name], cwd=d,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        lg.write(r.stdout.decode("utf-8", "replace"))
        lg.write("\n[rc] %d\n" % r.returncode)
