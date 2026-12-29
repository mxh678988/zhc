# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 授权

用途：把「谁能跑、能跑哪些能力、能跑到哪天」变成可验签的离线授权文件，
防止核心代码被整包复制到其他机器上直接商用（盗用）。

授权文件结构（JSON）：
    {
      "口径": "ZHC-LIC-1.0",
      "客户": "某某工作室",
      "机器码": "XXXX-XXXX-XXXX-XXXX-XXXX-XXXX",
      "功能": ["内核", "桥", "智能"],
      "签发日": "2026-11-25",
      "到期日": "2027-11-25",
      "版本上限": "1.0.15",
      "序号": "ZHC-0001",
      "签名": "十六进制 Ed25519 签名（对去掉签名字段后的规范化 JSON）"
    }

纪律：
- 机器码由本机硬件与系统标识派生，不含任何隐私明文字段。
- 授权只做离线校验，不联网、不上报。
- 到期不做静默续期，超期即判无效。
"""

import os
import sys
import json
import ctypes
import hashlib
import datetime

try:
    from . import 签名 as _签名
except (ImportError, ValueError):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import 签名 as _签名

口径 = "ZHC-LIC-1.0"
_授权名 = "授权.json"


class Mxh_安全_授权错误(Exception):
    pass


# ---------------- 机器码 ----------------


def _注册表值(路径, 名称):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 路径) as k:
            v, _ = winreg.QueryValueEx(k, 名称)
            return str(v)
    except Exception:  # noqa: BLE001 采集失败按缺失处理
        return ""


def _系统卷序列(盘符="C:\\"):
    try:
        kernel32 = ctypes.windll.kernel32
        卷序列 = ctypes.c_uint(0)
        最长 = ctypes.c_uint(0)
        标志 = ctypes.c_uint(0)
        ok = kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(盘符), None, 0,
            ctypes.byref(卷序列), ctypes.byref(最长),
            ctypes.byref(标志), None, 0)
        if ok:
            return "%08X" % (卷序列.value & 0xFFFFFFFF)
    except Exception:  # noqa: BLE001
        pass
    return ""


def _计算机名():
    """取本机计算机名：注册表优先，其次主机名，最后环境变量。

    原实现只读 os.environ["COMPUTERNAME"]，从非登录 shell 或服务方式启动的进程里该变量
    可能缺失，取到空串会让机器码漂移、已签发的授权被判为「与当前机器不匹配」。
    """
    v = _注册表值(r"SYSTEM\CurrentControlSet\Control\ComputerName\ComputerName", "ComputerName")
    if v:
        return v
    try:
        import socket
        v = socket.gethostname()
        if v:
            return v
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get("COMPUTERNAME", "")


def Mxh_本机指纹明细():
    """返回参与机器码计算的原始项（仅用于排障，不写日志）。"""
    系统盘 = os.environ.get("SystemDrive", "C:") + "\\"
    return {
        "MachineGuid": _注册表值(r"SOFTWARE\Microsoft\Cryptography", "MachineGuid"),
        "系统卷序列": _系统卷序列(系统盘),
        "产品号": _注册表值(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductId"),
        "计算机名": _计算机名(),
    }


def Mxh_机器码(明细=None):
    """返回形如 A1B2-C3D4-E5F6-0718-291A-3B4C 的机器码（24 位十六进制）。"""
    明细 = 明细 or Mxh_本机指纹明细()
    # 计算机名与产品号可被随意更改，不参与主键；仅做弱绑定
    主 = [明细.get("MachineGuid", ""), 明细.get("系统卷序列", "")]
    弱 = [明细.get("产品号", ""), 明细.get("计算机名", "")]
    原 = ("ZHC-MACHINE-1.0|" + "|".join(主) + "|" + "|".join(弱)).encode("utf-8")
    h = hashlib.sha256(原).hexdigest().upper()[:24]
    return "-".join(h[i:i + 4] for i in range(0, 24, 4))


# ---------------- 授权签发与校验 ----------------


def _规范化(授权):
    d = {k: v for k, v in 授权.items() if k != "签名"}
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def Mxh_签发授权(私钥hex, 机器码, 客户="", 功能=None, 到期日=None, 版本上限="", 序号="ZHC-0001", 签发日=None):
    签发日 = 签发日 or datetime.date.today()
    到期日 = 到期日 or (签发日 + datetime.timedelta(days=365))
    授权 = {
        "口径": 口径,
        "客户": 客户,
        "机器码": 机器码,
        "功能": 功能 or ["内核", "桥", "智能"],
        "签发日": 签发日.isoformat() if isinstance(签发日, datetime.date) else str(签发日),
        "到期日": 到期日.isoformat() if isinstance(到期日, datetime.date) else str(到期日),
        "版本上限": 版本上限,
        "序号": 序号,
    }
    授权["签名"] = _签名.Mxh_签名(私钥hex, _规范化(授权)).hex()
    return 授权


def Mxh_写授权(授权, 路径=None):
    路径 = 路径 or os.path.join(os.path.dirname(os.path.abspath(__file__)), _授权名)
    with open(路径, "w", encoding="utf-8") as f:
        json.dump(授权, f, ensure_ascii=False, indent=2, sort_keys=True)
    return 路径


def Mxh_读授权(路径=None):
    路径 = 路径 or os.path.join(os.path.dirname(os.path.abspath(__file__)), _授权名)
    if not os.path.isfile(路径):
        return None
    try:
        with open(路径, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise Mxh_安全_授权错误("授权文件读取失败：" + str(e))


def Mxh_校验授权(授权, 公钥hex=None, 需要功能=None, 今天=None, 机器码=None):
    """返回 (是否有效, 原因列表)。任何一项不过即无效。"""
    原因 = []
    if not isinstance(授权, dict):
        return False, ["授权缺失"]
    if 授权.get("口径") != 口径:
        原因.append("授权口径不符：%s" % 授权.get("口径"))

    公钥 = 公钥hex or _签名公钥()
    if not 公钥:
        return False, ["缺少验签公钥"]

    签 = 授权.get("签名", "")
    try:
        好 = _签名.Mxh_验签(公钥, _规范化(授权), bytes.fromhex(签))
    except (ValueError, _签名.Mxh_安全_签名错误) as e:
        return False, ["授权签名格式非法：" + str(e)]
    if not 好:
        原因.append("授权签名无效（文件被改动或非本机签发）")

    本机 = (机器码 or Mxh_机器码()).upper()
    if 授权.get("机器码", "").upper() != 本机:
        原因.append("授权与当前机器不匹配（授权 %s / 本机 %s）" % (授权.get("机器码", "?"), 本机))

    今天 = 今天 or datetime.date.today()
    try:
        到期 = datetime.date.fromisoformat(str(授权.get("到期日")))
        if 今天 > 到期:
            原因.append("授权已于 %s 到期" % 到期.isoformat())
    except ValueError:
        原因.append("到期日格式非法：" + str(授权.get("到期日")))

    功能 = set(授权.get("功能", []))
    if 需要功能:
        缺 = [f for f in 需要功能 if f not in 功能]
        if 缺:
            原因.append("授权未包含功能：" + "、".join(缺))

    return (len(原因) == 0), 原因


def _签名公钥():
    try:
        from . import 完整性 as _完整
    except (ImportError, ValueError):
        import 完整性 as _完整
    return _完整._有效公钥()


def Mxh_授权状态(需要功能=None, 路径=None):
    """当前机器的授权结论，供入口自检与界面展示。"""
    授权 = Mxh_读授权(路径)
    if 授权 is None:
        return {"有效": False, "原因": ["未找到授权文件"], "客户": "", "到期日": "", "功能": []}
    好, 原因 = Mxh_校验授权(授权, 需要功能=需要功能)
    return {
        "有效": 好,
        "原因": 原因 if not 好 else ["授权有效"],
        "客户": 授权.get("客户", ""),
        "到期日": 授权.get("到期日", ""),
        "功能": 授权.get("功能", []),
        "序号": 授权.get("序号", ""),
    }


if __name__ == "__main__":
    码 = Mxh_机器码()
    print("[机器码] " + 码)
    print("[指纹项] " + json.dumps(Mxh_本机指纹明细(), ensure_ascii=False))
    私, 公 = _签名.Mxh_生成密钥对()
    授 = Mxh_签发授权(私, 码, 客户="自检客户", 版本上限="1.0.15")
    好, 因 = Mxh_校验授权(授, 公钥hex=公, 需要功能=["内核"])
    坏, 因2 = Mxh_校验授权(dict(授, 到期日="2000-01-01"), 公钥hex=公)
    ok = 好 and not 坏 and any("到期" in x for x in 因2)
    print("[授权自检] " + ("通过" if ok else "失败") + " 有效原因=" + str(因) + " 失效原因=" + str(因2))
    sys.exit(0 if ok else 1)
