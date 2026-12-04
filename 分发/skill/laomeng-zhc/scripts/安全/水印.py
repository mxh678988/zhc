# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 水印

用途：给源码/分发物嵌入不可见溯源水印，用于「被盗用后追查来源」。
载体：零宽字符（U+200B=0 / U+200C=1 / U+200D=分隔符），肉眼与常规 diff 均不可见，
      但可被本模块精确提取。

载荷结构（24 字节）：
    [8] 分发ID   sha256(渠道+客户+盐)[:8]
    [4] 签发日   自 2020-01-01 起的天数
    [4] 序号     同一渠道内的第几份分发
    [8] 校验     sha256(前16字节 + 盐)[:8]

接口：
    Mxh_生成载荷(渠道, 客户, 序号)          -> bytes24
    Mxh_载荷转零宽(载荷)                    -> str
    Mxh_嵌入文本(文本, 载荷)                 -> str
    Mxh_提取文本(文本)                      -> [bytes24, ...]
    Mxh_嵌入文件(路径, 载荷, 备份=True)      -> 结果说明
    Mxh_校验载荷(载荷, 渠道, 客户, 序号)     -> bool
"""

import os
import io
import sys
import json
import hashlib
import datetime
import shutil

盐 = b"ZHC-SAFE-WATERMARK-1.0"

_零 = "\u200b"
_一 = "\u200c"
_隔 = "\u200d"
_零宽集 = {_零, _一, _隔}
_基日 = datetime.date(2020, 1, 1)


def _h(*段):
    m = hashlib.sha256()
    for s in 段:
        if isinstance(s, str):
            s = s.encode("utf-8")
        m.update(s)
    return m.digest()


def Mxh_生成载荷(渠道, 客户="", 序号=1, 日期=None):
    日期 = 日期 or datetime.date.today()
    天 = (日期 - _基日).days & 0xFFFFFFFF
    头 = _h(渠道, 客户, 盐)[:8] + 天.to_bytes(4, "big") + int(序号).to_bytes(4, "big")
    尾 = _h(头, 盐)[:8]
    return 头 + 尾


def Mxh_校验载荷(载荷, 渠道=None, 客户=None, 序号=None):
    if not isinstance(载荷, (bytes, bytearray)) or len(载荷) != 24:
        return False
    载荷 = bytes(载荷)
    if _h(载荷[:16], 盐)[:8] != 载荷[16:]:
        return False
    if 渠道 is not None and _h(渠道, 客户 or "", 盐)[:8] != 载荷[:8]:
        return False
    if 序号 is not None and int(序号).to_bytes(4, "big") != 载荷[12:16]:
        return False
    return True


def Mxh_解读载荷(载荷):
    if not isinstance(载荷, (bytes, bytearray)) or len(载荷) != 24:
        raise ValueError("载荷必须为 24 字节")
    天 = int.from_bytes(载荷[8:12], "big")
    return {
        "分发ID": bytes(载荷[:8]).hex().upper(),
        "签发日": (_基日 + datetime.timedelta(days=天)).isoformat() if 天 < 36500 else "越界",
        "序号": int.from_bytes(载荷[12:16], "big"),
        "校验": "通过" if Mxh_校验载荷(载荷) else "不通过",
    }


def Mxh_载荷转零宽(载荷):
    位 = "".join(format(b, "08b") for b in 载荷)
    return _隔 + "".join(_一 if c == "1" else _零 for c in 位) + _隔


def Mxh_提取文本(文本):
    """从任意文本中提取全部水印载荷（按出现顺序）。"""
    结果 = []
    当前 = []
    位 = []
    for ch in 文本:
        if ch == _隔:
            if 位:
                s = "".join(位)
                结果.append(_位串转字节(s))
                位 = []
            continue
        if ch in (_零, _一):
            位.append("1" if ch == _一 else "0")
    if 位:
        结果.append(_位串转字节("".join(位)))
    return [x for x in 结果 if x]


def _位串转字节(s):
    s = s[:len(s) // 8 * 8]
    if len(s) < 192:  # 至少 24 字节
        return None
    out = bytearray()
    for i in range(0, len(s), 8):
        out.append(int(s[i:i + 8], 2))
    return bytes(out[:24]) if len(out) >= 24 else None


def Mxh_嵌入文本(文本, 载荷, 位置="末行"):
    """把水印插入文本末尾：纯零宽字符，不改变任何可见内容。"""
    串 = Mxh_载荷转零宽(载荷)
    换 = "\r\n" if "\r\n" in 文本 else "\n"
    if 文本 and not 文本.endswith(("\n", "\r")):
        return 文本 + 换 + 串
    return 文本 + 串


def Mxh_嵌入文件(路径, 载荷, 备份=True):
    if not os.path.isfile(路径):
        raise FileNotFoundError(路径)
    if 备份:
        bak = 路径 + ".wm_bak"
        if not os.path.exists(bak):
            shutil.copy2(路径, bak)
    with open(路径, "rb") as f:
        raw = f.read()
    文本 = raw.decode("utf-8", errors="surrogateescape")
    if Mxh_提取文本(文本):
        return {"路径": 路径, "动作": "跳过", "说明": "已存在水印"}
    新 = Mxh_嵌入文本(文本, 载荷)
    with open(路径, "wb") as f:
        f.write(新.encode("utf-8", errors="surrogateescape"))
    return {"路径": 路径, "动作": "已嵌入", "说明": Mxh_解读载荷(载荷)["分发ID"]}


def Mxh_台账追加(台账路径, 记录):
    """把分发记录写入台账 jsonl（便于被盗用后反查）。"""
    目录 = os.path.dirname(台账路径)
    if 目录 and not os.path.isdir(目录):
        os.makedirs(目录, exist_ok=True)
    with open(台账路径, "a", encoding="utf-8") as f:
        f.write(json.dumps(记录, ensure_ascii=False) + "\n")
    return 台账路径


if __name__ == "__main__":
    载 = Mxh_生成载荷("自检渠道", "自检客户", 1)
    文 = Mxh_嵌入文本("随便一段文本", 载)
    取 = Mxh_提取文本(文)
    ok = len(取) == 1 and 取[0] == 载 and Mxh_校验载荷(取[0], "自检渠道", "自检客户", 1)
    print("[水印自检] " + ("通过" if ok else "失败") + " " + json.dumps(Mxh_解读载荷(载), ensure_ascii=False))
    sys.exit(0 if ok else 1)
