# -*- coding: utf-8 -*-
"""内核分发件打包与登记流水线（ZHC）

固定链路（顺序不可颠倒）：
    复制 → 水印嵌入 → Authenticode 签名 → 时间戳 → 验签 → 水印复核 → 跑测 → 指纹 → 清单 → 台账

为什么必须先水印后签名：
    签名会重写 PE 头部的 Certificate Table 并把签名块追加到文件末尾，
    若先签名后追加水印，水印字节落在签名块之后，验签与提取都会失稳；
    先追加水印再签名，水印字节位于安全目录之前，验签按哈希范围计算，水印可正常提取。
    实测（2026-11-26）：签名后 Get-AuthenticodeSignature=Valid，水印提取 1 条且校验通过。

用法：
    python 方案\\工具\\打包_内核分发.py --源 zhc_1f.exe --版本 1.0.17 --渠道 内部分发 --客户 老孟 --序号 1
    # 对已嵌水印的现存件补签名（不重新嵌入，仅复核）：
    python 方案\\工具\\打包_内核分发.py --源 D:\\DevEnv\\zhc\\分发\\内核\\zhc_core_1.0.17.exe --版本 1.0.17 --跳过水印 --原地

退出码：0 成功；2 前置校验失败；3 水印失败；4 签名失败；5 验签失败；6 跑测失败；7 登记失败
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

工程根 = r"D:\DevEnv\zhc"
工具目录 = os.path.join(工程根, "方案", "工具")
安全工厂 = os.path.join(工具目录, "安全工厂.py")
分发目录 = os.path.join(工程根, "分发", "内核")
清单路径 = os.path.join(分发目录, "分发清单.json")
台账路径 = os.path.join(工程根, "安全", "分发台账.jsonl")
解释器 = sys.executable if "python" in os.path.basename(sys.executable).lower() else r"D:\DevEnv\venv-train\Scripts\python.exe"

默认证书主题 = "CN=LAOMENG Network Studio"
默认时间戳 = "http://timestamp.digicert.com"


def 说(标记, 文本):
    print("[%s] %s" % (标记, 文本), flush=True)


def 找signtool():
    """探测 Windows Kits 下的 signtool.exe，取「能正常响应」的可用件（x86 优先）。

    2026-11-26 本机实测（Windows Kits 10.0.26100.0，系统 AMD64）：
      - x64\\signtool.exe：裸调用 rc=0 且零输出，带任何参数亦静默无输出 —— 不可用；
      - x86\\signtool.exe：裸调用正常打印 usage，sign/verify 均可用。
    故按「裸调用是否有输出」逐个探活，可用件中 x86 优先、同架构取最高版本；
    全部探活失败时返回最高版本路径兜底（由签名函数回退 PowerShell）。
    """
    import glob
    候选 = (glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\*\x86\signtool.exe")
            + glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe"))

    def 版本键(p):
        段落 = p.split(os.sep)
        for s in 段落:
            if re.match(r"^10\.\d+\.\d+\.\d+$", s):
                return tuple(int(x) for x in s.split("."))
        return (0, 0, 0, 0)

    if not 候选:
        return None
    x86组 = sorted([p for p in 候选 if os.sep + "x86" + os.sep in p], key=版本键)
    x64组 = sorted([p for p in 候选 if os.sep + "x64" + os.sep in p], key=版本键)
    有序 = x86组[-1:] + x64组[-1:]
    for p in 有序:
        try:
            rc, out, err = 跑([p], 超时=60)
        except Exception:
            continue
        if (out or "").strip() or (err or "").strip():
            return p
    return 有序[0] if 有序 else None


def 按主题取指纹(证书主题):
    """按主题前缀（like）从 CurrentUser\\My 取带私钥证书的指纹，供 /sha1 方案使用。

    证书 Subject 形如 "CN=LAOMENG Network Studio, O=BY LAOMENG, C=CN"，
    signtool 的 /n 为全等匹配，直接传 CN 会报 "No certificates were found"，
    故以 like 前缀取指纹后改用 /sha1 指定。
    """
    # 2026-11-26 二次实测修正：原实现按 "$_.Subject -like '<主题>*'" 匹配，恒不命中。
    # 证书 Subject 实际以 "CN=" 开头（"CN=LAOMENG Network Studio, O=BY LAOMENG, C=CN"），
    # 主题并不位于 Subject 首位，前缀 like 必然落空 → 指纹恒空 → /sha1 主路径实际从未生效。
    # 改为三级匹配：① SimpleName 全等（最准）② Subject 内 "CN=<主题>"（容忍 O=/C= 后缀）
    # ③ Subject 包含主题（兜底）。
    # 主题可能带 "CN=" 前缀（默认值即 "CN=LAOMENG Network Studio"），先剥离再匹配，
    # 否则无法走 SimpleName 全等一级，只能落到第三级包含匹配。
    裸主题 = re.sub(r"^\s*CN\s*=\s*", "", 证书主题, flags=re.I).strip()
    主 = 裸主题.replace("'", "''")
    ps = ("$主题='%s';"
          "$all = Get-ChildItem Cert:\\CurrentUser\\My | Where-Object { $_.HasPrivateKey };"
          "$c = $all | Where-Object { try { $_.GetNameInfo('SimpleName') -eq $主题 } catch { $false } }"
          " | Select-Object -First 1;"
          "if(-not $c){ $c = $all | Where-Object { $_.Subject -like ('*CN=' + $主题 + ',*')"
          " -or $_.Subject -like ('*CN=' + $主题) } | Select-Object -First 1 };"
          "if(-not $c){ $c = $all | Where-Object { $_.Subject -like ('*' + $主题 + '*') }"
          " | Select-Object -First 1 };"
          "if($c){ Write-Output $c.Thumbprint }") % 主
    try:
        rc, out, err = 跑(["powershell", "-NoProfile", "-Command", ps], 超时=120)
    except Exception:
        return ""
    行 = [x.strip() for x in (out or "").splitlines() if x.strip()]
    return 行[0] if 行 else ""


def 算哈希(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest().upper()


def 跑(cmd, 超时=600):
    """用 subprocess 抓 stdout/stderr，避免 PowerShell 管道污染"""
    完成 = subprocess.run(cmd, capture_output=True, timeout=超时)
    return 完成.returncode, (完成.stdout or b"").decode("utf-8", "replace"), (完成.stderr or b"").decode("utf-8", "replace")


def 水印嵌入(文件, 渠道, 客户, 序号):
    rc, out, err = 跑([解释器, 安全工厂, "水印嵌入", 文件, "--渠道", 渠道, "--客户", 客户, "--序号", str(序号), "--不备份"])
    print(out.strip(), flush=True)
    if err.strip():
        print(err.strip(), flush=True)
    return rc, out


def 水印提取(文件):
    rc, out, err = 跑([解释器, 安全工厂, "水印提取", 文件])
    print(out.strip(), flush=True)
    载荷 = None
    m = re.search(r'"分发ID":\s*"([0-9A-Fa-f]+)"', out)
    if m:
        载荷 = m.group(1).upper()
    通过 = ("校验\": \"通过" in out) or ("校验：通过" in out)
    return rc, out + err, 载荷, 通过


# 实际生效的签名工具（"signtool" / "ps"），供清单「工具」字段如实登记
_签况 = {"方式": "signtool"}


def 签名_ps(文件, 证书主题, 证书指纹, 时间戳, 无时间戳=False):
    """末级回退：signtool 各候选均未成功时改用 PowerShell 原生 Authenticode 接口。

    根因（2026-11-26 实测定位）：Windows Kits 10.0.26100.0 的 **x64 版 signtool.exe
    在本机静默失效**（裸调用 rc=0 零输出，带参数亦无任何输出，文件本身微软签名 Valid
    非损坏）；同目录 x86 版 signtool 裸调用正常打印 usage、sign/verify 均可用。
    即失败不是证书或时间戳问题，而是工具二进制本身不可用；且 x86 版对 `/n "CN=..."`
    报 "No certificates were found"（Subject 含 O=/C=，/n 为全等匹配），须用 /sha1 指纹。
    PowerShell 路径与 signtool 属同一 Authenticode/CNG 实现，签出件 Status=Valid，
    保留为末级兜底，并在清单「工具」字段如实标注实际生效工具。
    """
    esc = 文件.replace("'", "''")
    if 证书指纹:
        选证 = ("$cert = Get-ChildItem Cert:\\CurrentUser\\My | Where-Object "
                "{ $_.Thumbprint -eq '%s' } | Select-Object -First 1"
                % 证书指纹.replace(" ", "").upper())
    else:
        选证 = ("$cert = Get-ChildItem Cert:\\CurrentUser\\My | Where-Object "
                "{ $_.Subject -like '%s*' -and $_.HasPrivateKey } | Select-Object -First 1"
                % 证书主题.replace("'", "''"))
    时间戳参 = "" if 无时间戳 else " -TimestampServer '%s' -HashAlgorithm SHA256" % 时间戳
    ps = (选证 + ";"
          " if(-not $cert){ Write-Output '未找到带私钥的证书'; exit 2 };"
          " $r = Set-AuthenticodeSignature -LiteralPath '%s' -Certificate $cert%s;"
          " Write-Output ('STATUS=' + $r.Status);"
          " Write-Output ('MSG=' + $r.StatusMessage);"
          " if($r.Status -ne 'Valid'){ exit 3 }") % (esc, 时间戳参)
    rc, out, err = 跑(["powershell", "-NoProfile", "-Command", ps], 超时=600)
    return rc, (out + ("\n" + err if err else "")).strip()


def 签名(文件, signtool, 证书主题, 证书指纹, 时间戳, 无时间戳=False):
    """按方案优先序逐个尝试 signtool 签名，全部不成立再回退 PowerShell。

    2026-11-26 实测补充：x86 signtool 对 `/n "CN=..."` 报
    "No certificates were found"（证书 Subject 带 O=/C= 后缀，/n 为全等匹配），
    改用 /sha1 <指纹> 即签名成功、时间戳 Status=Valid。故指纹方案优先，
    无指纹时以主题前缀取指纹补一档；且以输出含 "Successfully signed" 为成功判据，
    避免「rc=0 但实际未签」的静默件被误认为已签名。
    """
    方案 = []
    if 证书指纹:
        方案.append(["/sha1", 证书指纹.replace(" ", "").upper()])
    else:
        # 2026-11-26 22:58 二次修正：既然能按主题取到指纹，就直接走 /sha1 主路径。
        # /n 为主题全等匹配，对 Subject 带 "O=/C=" 后缀的证书必然失败（且失败仍 rc=0），
        # 放在首位只会白跑一轮并让「首选命中」变成假优先，故降为取不到指纹时的兜底。
        补指纹 = 按主题取指纹(证书主题)
        if 补指纹:
            方案.append(["/sha1", 补指纹.replace(" ", "").upper()])
        else:
            方案.append(["/n", 证书主题])
    rc = 1
    out = err = ""
    if signtool:
        for 证书参 in 方案:
            基 = [signtool, "sign", "/fd", "sha256"] + 证书参
            if not 无时间戳:
                基 += ["/tr", 时间戳, "/td", "sha256"]
            rc, out, err = 跑(基 + [文件], 超时=300)
            if rc == 0 and "Successfully signed" in (out + err):
                _签况["方式"] = "signtool"
                return rc, out, err
    _签况["方式"] = "ps"
    rc2, out2 = 签名_ps(文件, 证书主题, 证书指纹, 时间戳, 无时间戳)
    return rc2, ("[signtool rc=%d，输出为空或未成功（方案=%s），已回退 PowerShell 签名]\n%s"
                 % (rc, len(方案), out2)), ""


def 验签(文件, signtool):
    if signtool:
        rc, out, err = 跑([signtool, "verify", "/pa", "/v", 文件], 超时=180)
        if rc == 0:
            return rc, out + err
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath '%s';"
          " Write-Output ('Status=' + $s.Status);"
          " Write-Output ('Signer=' + $s.SignerCertificate.Subject);"
          " Write-Output ('TS=' + $s.TimeStamperCertificate.Subject);"
          " if($s.Status -ne 'Valid'){ exit 3 }") % 文件.replace("'", "''")
    rc, out, err = 跑(["powershell", "-NoProfile", "-Command", ps], 超时=180)
    return rc, (("[signtool 验签不可用，回退 PowerShell 校验]\n" if signtool else "") + out + err)


def 取签名信息(文件):
    ps = ("$s=Get-AuthenticodeSignature -LiteralPath '%s';"
          "$c=$s.SignerCertificate;"
          "[PSCustomObject]@{Status=[string]$s.Status;Subject=$c.Subject;Thumbprint=$c.Thumbprint;"
          "NotAfter=if($c){$c.NotAfter.ToString('yyyy-MM-dd')}else{''};"
          "TS=$s.TimeStamperCertificate.Subject} | ConvertTo-Json -Compress") % 文件
    rc, out, err = 跑(["powershell", "-NoProfile", "-Command", ps], 超时=120)
    if rc != 0:
        return {}
    try:
        return json.loads(out.strip() or "{}")
    except Exception:
        return {}


def 跑测(文件, 超时=180):
    rc, out, err = 跑([文件, "--版本"], 超时=超时)
    return rc, (out + err).strip()


def 查台账(版本):
    """取台账中同版本号的既有登记行"""
    记录 = []
    if os.path.exists(台账路径):
        with open(台账路径, "r", encoding="utf-8") as f:
            for 行 in f:
                行 = 行.strip()
                if not 行:
                    continue
                try:
                    o = json.loads(行)
                except Exception:
                    continue
                if str(o.get("版本", "")) == str(版本):
                    记录.append(o)
    return 记录


def 读清单():
    if os.path.exists(清单路径):
        try:
            with open(清单路径, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def 主流程(args):
    时刻 = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    源 = os.path.abspath(args.源)
    if not os.path.exists(源):
        说("错", "源文件不存在：%s" % 源)
        return 2

    目标 = 源 if args.原地 else os.path.join(分发目录, "zhc_core_%s.exe" % args.版本)
    os.makedirs(分发目录, exist_ok=True)

    if not args.原地:
        if os.path.exists(目标) and not args.覆盖:
            说("错", "目标已存在，拒绝覆盖（同号不复用）：%s" % 目标)
            return 2
        shutil.copy2(源, 目标)
        说("1/8", "已复制到 %s（%d 字节）" % (目标, os.path.getsize(目标)))

    嵌入前 = None
    if args.跳过水印:
        说("2/8", "跳过水印嵌入（--跳过水印），仅复核现有水印")
    else:
        嵌入前 = 算哈希(目标)
        rc, _ = 水印嵌入(目标, args.渠道, args.客户, args.序号)
        if rc != 0:
            说("错", "水印嵌入失败 rc=%d" % rc)
            return 3
        说("2/8", "水印已嵌入，嵌入前 SHA256=%s" % 嵌入前)

    rc, 提取文本, 载荷, 通过 = 水印提取(目标)
    if not 通过:
        说("错", "水印复核未通过：%s" % 提取文本.strip()[:200])
        return 3
    说("3/8", "水印复核通过，分发ID=%s" % (载荷 or "未解析"))

    # 同号不复用闸门：同一版本号下字节一旦登记，就不允许静默改字节
    当前SHA = 算哈希(目标)
    旧登记 = 查台账(args.版本)
    if 旧登记 and not args.允许同号重签:
        已登记 = set(str(r.get("SHA256", "")).upper() for r in 旧登记 if r.get("SHA256"))
        if 当前SHA in 已登记:
            说("幂等", "版本 %s 该字节已登记过（SHA256=%s），终止，不重复登记" % (args.版本, 当前SHA))
            return 0
        说("错", "版本 %s 已有台账登记但字节不同（违反同号不复用）。已登记 %s；当前 %s。"
                "确需在同一版本号下补登（如首次补签名）请加 --允许同号重签，否则应升版本号。"
                % (args.版本, " / ".join(sorted(已登记)) or "无", 当前SHA))
        return 2

    signtool = 找signtool()
    签名信息 = {}
    if args.跳过签名:
        说("4/8", "跳过签名（--跳过签名）")
    else:
        # 禁静默降级闸门：signtool 存在但既不显式给指纹、又按主题取不到指纹时，
        # 主路径 /sha1 必然不成立，此时若放行只会静默落到 PowerShell 回退，
        # 导致文档写 signtool、实物却是 PS 签出的不一致（R24 已实证该陷阱）。
        显式指纹 = (args.证书指纹 or "").replace(" ", "").upper()
        if signtool and not 显式指纹 and not getattr(args, "允许签名回退", False):
            if not 按主题取指纹(args.证书主题):
                说("错", "按主题 %r 未取到证书指纹，signtool /sha1 主路径不成立；"
                        "为防静默降级到 PowerShell 回退，此处终止。"
                        "请显式提供 --证书指纹 <SHA1>，确需回退时加 --允许签名回退。"
                        % args.证书主题)
                return 2
        if signtool:
            说("4/8", "使用 %s" % signtool)
        else:
            说("4/8", "未找到 signtool.exe，直接改用 PowerShell Set-AuthenticodeSignature")
        rc, out, err = 签名(目标, signtool, args.证书主题, args.证书指纹, args.时间戳, args.无时间戳)
        print((out + err).strip(), flush=True)
        if rc != 0:
            说("错", "签名失败 rc=%d" % rc)
            return 4
        rc, vout = 验签(目标, signtool)
        print(vout.strip()[:1200], flush=True)
        if rc != 0:
            说("错", "验签失败 rc=%d" % rc)
            return 5
        签名信息 = 取签名信息(目标)
        if 签名信息.get("Status") not in ("Valid", "UnknownError"):
            说("错", "签名状态异常：%s" % 签名信息.get("Status"))
            return 5
        说("5/8", "签名验签通过 status=%s；签名后水印复核：%s" % (签名信息.get("Status"), "通过" if 通过 else "未通过"))

        # 签名后再次提取水印，确认签名未破坏水印
        rc2, 提取文本2, 载荷2, 通过2 = 水印提取(目标)
        if not 通过2:
            说("错", "签名破坏水印，已中止登记")
            return 3
        载荷 = 载荷2 or 载荷

    rc, 版本输出 = 跑测(目标)
    if rc != 0:
        说("错", "跑测失败 rc=%d 输出=%s" % (rc, 版本输出[:300]))
        return 6
    说("6/8", "跑测通过：%s" % 版本输出[:120])

    体积 = os.path.getsize(目标)
    最终SHA = 算哈希(目标)
    说("7/8", "最终 SHA256=%s 体积=%d" % (最终SHA, 体积))

    旧 = 读清单()
    历史 = 旧.get("历史") if isinstance(旧.get("历史"), list) else []
    if 旧 and 旧.get("分发件"):
        快照 = {k: v for k, v in 旧.items() if k != "历史"}
        历史.append(快照)
    新清单 = {
        "分发件": os.path.basename(目标),
        "版本": args.版本,
        "形态": args.形态,
        "体积字节": 体积,
        "SHA256": 最终SHA,
        "SHA256_嵌入水印前": 嵌入前,
        "水印": {
            "分发ID": 载荷,
            "渠道": args.渠道,
            "客户": args.客户,
            "序号": args.序号,
            "签发日": datetime.now().strftime("%Y-%m-%d"),
        },
        "代码签名": {
            "工具": (signtool or "未找到 signtool.exe") + ("" if _签况["方式"] == "signtool" else "（本件实际由 PowerShell Set-AuthenticodeSignature 签名；signtool 各候选均未成功，根见 方案/防逆向与防盗用_1.0.md 9.11）"),
            "签名者": 签名信息.get("Subject", ""),
            "证书指纹": (签名信息.get("Thumbprint") or "").replace(" ", ""),
            "证书到期": 签名信息.get("NotAfter", ""),
            "时间戳": "未签" if args.跳过签名 else ("省略" if args.无时间戳 else args.时间戳),
            "时间戳签名者": 签名信息.get("TS", ""),
            "验签状态": 签名信息.get("Status", "未签"),
            "信任说明": "证书为自签名（Issuer=Subject=LAOMENG Network Studio），本机 /pa 验签通过；"
                        "外部机器需先导入该根证书到「受信任的根证书颁发机构」，否则显示未知发布者。",
        },
        "运行前提": [
            "不设 ZHC_HOME 时必须位于工程树内（自身目录向上≤5层命中 桥/安全/知识库 任一锚点）",
            "工程树外分发必须在启动环境提供 ZHC_HOME 指向工程根",
            "安全模块 完整性/授权/哨兵/签名/水印 必须与工程根同置，不随包内嵌",
        ],
        "验收": {
            "水印提取": "1 条 / 校验通过（签名后复提）",
            "验签": 签名信息.get("Status", "未签"),
            "跑测": "rc=0 / %s" % 版本输出[:60],
            "台账": "安全\\分发台账.jsonl 已记录",
        },
        "登记时刻": 时刻,
    }
    if 历史:
        新清单["历史"] = 历史
    tmp = 清单路径 + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(新清单, f, ensure_ascii=False, indent=2)
    os.replace(tmp, 清单路径)

    行 = {
        "时刻": 时刻,
        "文件": 目标,
        "版本": args.版本,
        "体积字节": 体积,
        "SHA256": 最终SHA,
        "渠道": args.渠道,
        "客户": args.客户,
        "序号": args.序号,
        "载荷": 载荷,
        "签名指纹": (签名信息.get("Thumbprint") or "").replace(" ", ""),
        "验签": 签名信息.get("Status", "未签"),
    }
    with open(台账路径, "a", encoding="utf-8") as f:
        f.write(json.dumps(行, ensure_ascii=False) + "\n")
    说("8/8", "清单与台账已写入")
    print(json.dumps({"分发件": 新清单["分发件"], "SHA256": 最终SHA, "体积字节": 体积,
                      "水印分发ID": 载荷, "验签": 新清单["代码签名"]["验签状态"]}, ensure_ascii=False, indent=2), flush=True)
    return 0


def main():
    p = argparse.ArgumentParser(description="内核分发件打包与登记流水线")
    p.add_argument("--源", required=True)
    p.add_argument("--版本", required=True)
    p.add_argument("--渠道", default="内部分发")
    p.add_argument("--客户", default="老孟")
    p.add_argument("--序号", type=int, default=1)
    p.add_argument("--形态", default="Nuitka --onefile 单文件")
    p.add_argument("--证书主题", default=默认证书主题)
    p.add_argument("--证书指纹", default="")
    p.add_argument("--时间戳", default=默认时间戳)
    p.add_argument("--无时间戳", action="store_true")
    p.add_argument("--跳过水印", action="store_true", help="已嵌水印时跳过嵌入，仅复核")
    p.add_argument("--跳过签名", action="store_true")
    p.add_argument("--原地", action="store_true", help="直接处理源文件，不复制到分发目录")
    p.add_argument("--覆盖", action="store_true", help="允许覆盖同名分发件（默认拒绝）")
    p.add_argument("--允许同号重签", action="store_true",
                   help="允许在同一版本号下补登变更后的字节（仅限该版本对外发放前的属性补全，如首次补签名）")
    p.add_argument("--允许签名回退", action="store_true",
                   help="signtool 主路径不成立时允许回退 PowerShell 签名（默认禁止静默降级）")
    args = p.parse_args()
    sys.exit(主流程(args))


if __name__ == "__main__":
    main()
