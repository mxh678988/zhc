# -*- coding: utf-8 -*-
"""组合桥入口 · 扩展件接入点（ZHC-BRIDGE-COMBINED-1.0）

用途：让 ZHC 程序在**保留主桥全部既有方法**的前提下，同时用上 zhc_bridge_ext.py 的扩展方法。
接入方式：运行时把 ZHC_BRIDGE_HOME 指向本文件所在目录即可，内核 C 侧按
「<ZHC_BRIDGE_HOME>\\zhc_bridge.py」启动，无需重编译、无需改内核。

铁律：
  1. 不修改主桥任何字节：本文件只做「按路径载入 + 方法表合并 + 复用主桥事件循环」。
  2. 不放宽安全门禁：启动前仍执行主桥原生 _安全自检入口()，档位 >= 3 一律 exit(3)。
  3. 方法表冲突即拒启（exit 4），绝不静默覆盖主桥既有能力。
"""
import importlib.util
import os
import sys

_本目录 = os.path.dirname(os.path.abspath(__file__))
_桥目录 = os.path.dirname(_本目录)
_根 = os.path.dirname(_桥目录)

if _根 not in sys.path:
    sys.path.insert(0, _根)


def _载入(路径, 名):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[名] = mod
    spec.loader.exec_module(mod)
    return mod


主 = _载入(os.path.join(_桥目录, "zhc_bridge.py"), "zhc_bridge")
扩 = _载入(os.path.join(_桥目录, "zhc_bridge_ext.py"), "zhc_bridge_ext")

自检 = getattr(主, "_安全自检入口", None)
if callable(自检):
    档 = 自检()
    if 档 >= 3:
        sys.stderr.write("[组合桥] 未通过主桥启动校验，拒绝启动（档=%s）\n" % 档)
        sys.exit(3)

_冲突 = sorted(set(主.方法表) & set(扩.方法表))
if _冲突:
    sys.stderr.write("[组合桥] 方法表冲突，拒绝启动：%s\n" % _冲突)
    sys.exit(4)

主.方法表.update(扩.方法表)

if __name__ == "__main__":
    sys.exit(主.main())
