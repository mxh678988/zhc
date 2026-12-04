# -*- coding: utf-8 -*-
"""
ZHC 安全工厂 · 签名（纯标准库 Ed25519，RFC 8032）

设计口径：
1. 不依赖任何第三方库（cryptography / pynacl 均不引入），分发环境零依赖即可验签。
2. 私钥只存在于本机工作区，禁止随分发物下发；分发物只携带公钥。
3. 所有对外接口只抛 Mxh_安全_签名错误，不泄露内部状态。

对外接口：
    Mxh_生成密钥对()                -> (私钥hex, 公钥hex)
    Mxh_签名(私钥hex, 字节)          -> 签名字节
    Mxh_验签(公钥hex, 字节, 签名字节) -> bool
    Mxh_签文件(私钥hex, 路径)         -> 签名字节
    Mxh_验文件(公钥hex, 路径, 签名字节) -> bool
    Mxh_文件摘要(路径)               -> sha256 hex（大写）
"""

import os
import sys
import hashlib


class Mxh_安全_签名错误(Exception):
    """签名/验签过程中的一切错误统一收敛到本异常。"""


# ---------------- RFC 8032 曲线常数 ----------------

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493


def _inv(x):
    return pow(x, _P - 2, _P)


_D = -121665 * _inv(121666) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _xrecover(y):
    xx = (y * y - 1) * _inv(_D * y * y + 1)
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if x % 2 != 0:
        x = _P - x
    return x


_By = 4 * _inv(5) % _P
_Bx = _xrecover(_By)
_B = (_Bx % _P, _By % _P, 1, (_Bx * _By) % _P)


def _edwards_add(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % _P
    b = (y1 + x1) * (y2 + x2) % _P
    c = 2 * t1 * t2 * _D % _P
    dd = 2 * z1 * z2 % _P
    e = b - a
    f = dd - c
    g = dd + c
    h = b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _scalarmult(P, e):
    if e == 0:
        return (0, 1, 1, 0)
    Q = _scalarmult(P, e // 2)
    Q = _edwards_add(Q, Q)
    if e & 1:
        Q = _edwards_add(Q, P)
    return Q


def _encodepoint(P):
    x, y, z, t = P
    zi = _inv(z)
    x = x * zi % _P
    y = y * zi % _P
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32))


def _decodepoint(s):
    if len(s) != 32:
        raise Mxh_安全_签名错误("公钥/点编码长度必须为 32 字节")
    y = int.from_bytes(s, "little") & ((1 << 255) - 1)
    if y >= _P:
        raise Mxh_安全_签名错误("点编码超出素数域")
    x = _xrecover(y)
    if x & 1 != (s[31] >> 7) & 1:
        x = _P - x
    P = (x % _P, y % _P, 1, x * y % _P)
    if not _isedwards(P):
        raise Mxh_安全_签名错误("点不在曲线上")
    return P


def _isedwards(P):
    x, y, z, t = P
    return (x * y - z * t) % _P == 0 and (y * y - x * x - z * z - _D * t * t) % _P == 0


def _sha512(data):
    return hashlib.sha512(data).digest()


def _expand(seed):
    if len(seed) != 32:
        raise Mxh_安全_签名错误("私钥种子必须为 32 字节")
    h = _sha512(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def _hint(m):
    return int.from_bytes(_sha512(m), "little") % _L


def _pubkey(seed):
    a, _ = _expand(seed)
    return _encodepoint(_scalarmult(_B, a))


# ---------------- 对外接口 ----------------


def Mxh_生成密钥对():
    """生成 32 字节种子私钥与 32 字节公钥，返回 (私钥hex, 公钥hex)。"""
    seed = os.urandom(32)
    return seed.hex(), _pubkey(seed).hex()


def _hex字节(v, 名称, 长度=32):
    try:
        b = bytes.fromhex(v)
    except (ValueError, TypeError):
        raise Mxh_安全_签名错误(名称 + " 不是合法十六进制")
    if len(b) != 长度:
        raise Mxh_安全_签名错误(名称 + " 长度必须为 %d 字节" % 长度)
    return b


def Mxh_签名(私钥hex, 数据):
    """对 bytes 签名，返回 64 字节签名。"""
    seed = _hex字节(私钥hex, "私钥")
    if not isinstance(数据, (bytes, bytearray)):
        raise Mxh_安全_签名错误("待签名数据必须是 bytes")
    数据 = bytes(数据)
    a, prefix = _expand(seed)
    A = _encodepoint(_scalarmult(_B, a))
    r = _hint(prefix + 数据)
    R = _encodepoint(_scalarmult(_B, r))
    h = _hint(R + A + 数据)
    s = (r + h * a) % _L
    return R + s.to_bytes(32, "little")


def Mxh_验签(公钥hex, 数据, 签名):
    """验签失败返回 False，形态非法抛 Mxh_安全_签名错误。"""
    pk = _hex字节(公钥hex, "公钥")
    if not isinstance(签名, (bytes, bytearray)) or len(签名) != 64:
        raise Mxh_安全_签名错误("签名长度必须为 64 字节")
    if not isinstance(数据, (bytes, bytearray)):
        raise Mxh_安全_签名错误("待验数据必须是 bytes")
    签名 = bytes(签名)
    数据 = bytes(数据)
    try:
        A = _decodepoint(pk)
        R = _decodepoint(签名[:32])
    except Mxh_安全_签名错误:
        return False
    s = int.from_bytes(签名[32:], "little")
    if s >= _L:
        return False
    h = _hint(签名[:32] + pk + 数据)
    # 校验 [s]B == R + [h]A
    左 = _scalarmult(_B, s)
    右 = _edwards_add(R, _scalarmult(A, h))
    return _encodepoint(左) == _encodepoint(右)


def Mxh_文件摘要(路径):
    """返回文件 sha256（大写十六进制），流式读取，避免大文件吃内存。"""
    h = hashlib.sha256()
    try:
        with open(路径, "rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
    except OSError as e:
        raise Mxh_安全_签名错误("读取失败：" + str(路径) + " -> " + str(e))
    return h.hexdigest().upper()


def Mxh_签文件(私钥hex, 路径):
    return Mxh_签名(私钥hex, _读文件字节(路径))


def Mxh_验文件(公钥hex, 路径, 签名):
    return Mxh_验签(公钥hex, _读文件字节(路径), 签名)


def _读文件字节(路径):
    try:
        with open(路径, "rb") as f:
            return f.read()
    except OSError as e:
        raise Mxh_安全_签名错误("读取失败：" + str(路径) + " -> " + str(e))


# ---------------- 自检（RFC 8032 §7.1 TEST 1）----------------

_SELF_SEED = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
_SELF_PK = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
_SELF_SIG = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)


def Mxh_算法自检():
    """返回 (通过, 说明)。在任何自制实现上先跑这一条，避免带病上线。"""
    pk = _pubkey(bytes.fromhex(_SELF_SEED)).hex()
    if pk != _SELF_PK:
        return False, "公钥派生不符 RFC 8032 TEST 1（得到 " + pk + "）"
    sig = Mxh_签名(_SELF_SEED, b"").hex()
    if sig != _SELF_SIG:
        return False, "空消息签名不符 RFC 8032 TEST 1（得到 " + sig + "）"
    if not Mxh_验签(_SELF_PK, b"", bytes.fromhex(_SELF_SIG)):
        return False, "验签未通过"
    if Mxh_验签(_SELF_PK, b"x", bytes.fromhex(_SELF_SIG)):
        return False, "篡改数据后仍验签通过，实现有误"
    return True, "RFC 8032 TEST 1 全通过"


if __name__ == "__main__":
    好, 说 = Mxh_算法自检()
    print(("[通过] " if 好 else "[失败] ") + 说)
    sys.exit(0 if 好 else 1)
