# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 哨兵（SENTINEL 1.0）

用途：为「校验器自身」提供第二条独立校验通道。

为什么要它：
    原来的防护是单点结构 —— 完整性.py 既是执行校验的代码，又是被校验的对象之一，
    但检查它自己的那一行代码本身并不受任何第三方约束。攻击者只要把
    Mxh_业务自检 改成 `return 0`，或把 Mxh_校验 里的比对循环删掉，整条链就静默失效，
    之后还能用现成的清单自洽通过。等价于：门锁和钥匙放在同一个抽屉里。

本模块的纪律（刻意保持极简，便于人眼复核）：
    - 不 import 完整性 / 签名 / 授权，不调用工程内任何其它模块；只用标准库。
    - 只读，不写盘，不联网，不改环境变量。
    - 指纹锚是本文件里的字面量常量，不读 指纹清单.json —— 清单可被改写，常量不可。
    - 任一不符、任一文件缺失、任一异常，一律返回 档_拒跑（3），没有"放过"分支。

三层互锁关系（任一环被动过都会在另一环暴露）：
    zhc.py 入口 --(校验本文件自身 sha256)--> 哨兵.py
    哨兵.py   --(校验摘要锚)--------------> 完整性.py / 桥 / 签名 / 水印 / 授权 / 知识库 / 桌面壳
    zhc.py   --(内置公钥 sha256 字面量)---> 完整性.py 的 内置公钥
    指纹清单 --(Ed25519 签名，需私钥)-----> 全部文件

口径：ZHC-SENTINEL-1.0
"""

import hashlib
import os
import re
import sys

_口径 = "ZHC-SENTINEL-1.0"

档_通过 = 0
档_拒跑 = 3

# 摘要锚：角色, 相对路径, sha256(大写)。任何一条不符即拒跑。
# 注意：本表刻意不收录 zhc.py —— zhc.py 会写入本文件的自身摘要，收录会形成循环依赖。
# 说明：本表不收录 桥/zhc_bridge.py。桥要单向锚住本文件的摘要（见 zhc_bridge.py 的
# _哨兵摘要 常量），若本表再锚桥，即形成「桥摘要←哨兵←桥摘要」的循环，任何一次修订
# 都无法收敛。桥的完整性由 指纹清单.json + Ed25519 签名 承担（改桥必须持有私钥重签）。
_锚 = [
    ("完整性", "安全/完整性.py", "943A173B996D3AEB1D138451EB953AA48AB6D3E7AAB151C54D38AA1B53F71A0D"),
    ("签名", "安全/签名.py", "76DBDA9F3E98B3622FFC1951BDA364E1EE4E4482FD7D1C50CB59914AF89BC4DB"),
    ("知识库", "知识库/知识库.py", "C307D116C972ED8C0250988B444428948B9D540436307BA2EC13222FE212E550"),
    ("水印", "安全/水印.py", "DEF648E191480439ACBC26C43BA5F9F4E899CB38D4DC52AA88F1E565C35046DA"),
    ("授权", "安全/授权.py", "AA871B0F687C50BF866C122DB2E16EEA111E952D7806D305FF4E5D65B9202805"),
    ("桌面壳", "桌面壳/src/main.rs", "CE56FD8A8C95C3D34885E56BE37472999E271A3346F52DB6D9BF0D83A3E6A108"),
]

# 完整性.py 内置公钥的 sha256。防止「替换公钥 + 用自己私钥重签清单」这条绕过链。
_公钥锚 = "23B3C6981E07F469EEE200761F30FA77068E1BAABF8FD426BE573BFD773CF19B"

_公钥正则 = re.compile(r'内置公钥\s*=\s*"([0-9a-fA-F]{64})"')


def _摘要(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def _根(根=None):
    if 根:
        return 根
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _自身文件():
    """定位本模块的实际磁盘文件。源码态返回 .py；Nuitka/PyInstaller 编译态返回 .pyd/.so。

    编译态下 __file__ 仍是「哨兵.py」字样，但该文件并不落盘，直接读取会抛异常。
    """
    p = os.path.abspath(__file__)
    if os.path.isfile(p):
        return p
    主干 = os.path.splitext(p)[0]
    候选 = []
    import glob
    候选.extend(glob.glob(主干 + ".*.pyd"))
    候选.extend(glob.glob(主干 + ".pyd"))
    候选.extend(glob.glob(主干 + ".*.so"))
    候选.extend(glob.glob(主干 + ".so"))
    for 项 in 候选:
        if os.path.isfile(项):
            return 项
    return None


def Mxh_哨兵指纹():
    """锚表 + 公钥锚的确定性指纹，源码态与编译态取值相同。

    用途：编译产物（.pyd/单文件 exe）下无法再用文件 sha256 锚定自身，改由 zhc.py
    持有本指纹的期望常量做比对——只要锚表或公钥锚被改动，指纹即变，仍然拒跑。
    """
    h = hashlib.sha256()
    for 角色, 相对, 期望 in _锚:
        h.update(("%s|%s|%s\n" % (角色, 相对, 期望)).encode("utf-8"))
    h.update(("pubkey|%s" % _公钥锚).encode("utf-8"))
    return h.hexdigest().upper()


def Mxh_哨兵校验(根=None, 自身摘要=None):
    """
    独立校验，返回 0（通过）或 3（拒跑）。绝不返回 1/2 —— 本模块不做宽恕。
    自身摘要：由 zhc.py 传入的本文件期望 sha256，用于发现「哨兵自己被改写」。
    """
    try:
        根 = _根(根)
        if 自身摘要:
            路径 = _自身文件()
            if 路径 is None:
                return 档_拒跑
            # 源码态：比对 .py 的 sha256。
            # 编译态：文件是二进制产物，必然与源码摘要不符，此处只确认产物存在，
            # 自身完整性改由调用方用 Mxh_哨兵指纹() 与期望常量比对来把关。
            if 路径.lower().endswith(".py"):
                if _摘要(路径) != str(自身摘要).strip().upper():
                    return 档_拒跑
        for _角色, 相对, 期望 in _锚:
            绝对 = os.path.join(根, 相对.replace("/", os.sep))
            if not os.path.isfile(绝对):
                return 档_拒跑
            if _摘要(绝对) != 期望:
                return 档_拒跑
        # 公钥锁：读源码字面量而不是 import，避免攻击者用「改模块属性」绕开
        p = os.path.join(根, "安全", "完整性.py")
        if not os.path.isfile(p):
            return 档_拒跑
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            源码 = f.read()
        命中 = _公钥正则.search(源码)
        if not 命中:
            return 档_拒跑
        if hashlib.sha256(命中.group(1).encode("utf-8")).hexdigest().upper() != _公钥锚:
            return 档_拒跑
        return 档_通过
    except Exception:  # noqa: BLE001 任何异常都不放行
        return 档_拒跑


def Mxh_哨兵报告(根=None):
    """给人看的明细，供命令行与排障使用。"""
    明细 = []
    try:
        根 = _根(根)
        for 角色, 相对, 期望 in _锚:
            绝对 = os.path.join(根, 相对.replace("/", os.sep))
            if not os.path.isfile(绝对):
                明细.append([角色, 相对, "缺失", "拒跑"])
                continue
            实际 = _摘要(绝对)
            明细.append([角色, 相对, "一致" if 实际 == 期望 else "不符", "通过" if 实际 == 期望 else "拒跑"])
    except Exception as e:  # noqa: BLE001
        明细.append(["-", "-", "异常:" + str(e), "拒跑"])
    return 明细


if __name__ == "__main__":
    for 行 in Mxh_哨兵报告():
        print(" | ".join(行))
    rc = Mxh_哨兵校验()
    print("[哨兵] 结论 " + ("通过" if rc == 0 else "拒跑"))
    sys.exit(0 if rc == 0 else 2)
