# -*- coding: utf-8 -*-
"""ZHC JSON 桥 · 能力扩展后端 BRIDGE-EXT-1.14

定位：主桥 zhc_bridge.py 的**并列扩展件**，不覆盖、不改写主桥任何字节。
协议与主桥完全同构（BRIDGE-1.0）：
  stdin  每行一个请求 JSON：{"版本":"1.0","模块":"安全","方法":"口令评估","参数":{...}}
  stdout 每行一个响应 JSON：{"成功":true,"结果":...} 或 {"成功":false,"错误":{"码":"B003","信息":"..."}}

四条铁律（与主桥一致，外加两条本件专属）：
  1. 只做「结构化 IR 落地」，不参与编译，不影响 .zc → exe 链路。
  2. 零第三方依赖，仅标准库；缺依赖不算崩溃，按 B003 回错。
  3. 写盘必须过白名单：系统目录、凭据目录一律拒绝。
  4. **安全方向只做防御侧**：口令强度与散列、日志异常识别、配置基线、依赖版本核查。
     本件不生成、不执行、不回显任何攻击载荷或利用代码。

1.2 增量（只增不改：12 个既有方法签名/参数语义/返回字段/错误码一律不动）：
  · 安全.依赖核查_清单 —— 新方法，一步读应用清单并核依赖（免两次调用串接）
  · 页面.导出交互 —— 新增可选参数 列类型；**不传时产出与 1.1 逐字节一致**
  · 应用.重打包比对 —— 新方法，纯 Python 解析 PE 安全目录，暴露重打包后签名失效
  方法数 12 → 14。

1.3 增量（只增可选参数，既有字段与错误码一律不动；方法数仍 14）：
  · 安全.依赖核查_清单 —— 新增 目录 自动模式（清单 / 路径 / 目录 三选一，只读扫描）
  · 页面.导出交互 —— 新增可选参数 列宽、冻结首行；**不传时产出与 1.1 逐字节一致**
  · 应用.重打包比对 —— 新增可选参数 基线asar、差异上限，给出 asar 头文件级差异

1.7 增量（取数精度收敛，C6：不动方法表/参数/字段/错误码/规则表，方法数仍 14）：
  · yarn.lock —— 段头进入时重置别名集（防上一段无 version 时残留污染下一段）；段名解析兼容
    @scope/pkg@npm:range；版本行兼容 v1 引号式与 Yarn Berry 冒号式；跳过 __metadata 段
  · Cargo.lock / poetry.lock —— 改段级累积，name 与 version 顺序无关、不要求相邻两行
  · dll —— 新增同名版本文件优先（<主名>.version / <主名>.ver），目录级退化口径与计数不变

1.8 增量（C3+C5 合并升契约 6.4，既有 15 项方法体/签名/参数/错误码一律不动）：
  · C5 命中项补建议字段 —— 规则元组扩为 (名, 版本正则, 风险, 建议版本, 建议动作)，
    命中项追加 建议版本 / 建议动作；旧 3 元组规则按空串退化，不抛错；方法体零改动
  · C3 规则表自检 —— 新方法 安全.规则表自检，只读暴露规则表加载态（来源/条数/路径/
    文件指纹/缺建议条数/与内置副本一致性），参数忽略；方法数 14 → 15

1.11 增量（缺陷修正版，C5 + C6 + C9 合并升契约 6.7；方法表/参数/错误码/规则集一律不动）：
  · C5 建议字段可缺省 —— _校验规则表 放开建议非空强校验，缺省或空白按空串退化并被采纳，
    缺建议数真实计数；此前该强校验使 缺建议条数 / 建议齐全 两字段恒为 0 / true（死字段）
  · C6 缺建议量单一来源 —— 安全.规则表自检 不再从表重算，改读加载态「缺建议条数」；
    去掉对 5 元组恒假的 len(r) < 5 判据
  · C9 自述同步 —— docstring 首行旧版号滞后值同步为实况版本

1.12 增量（缺陷修正版，C10 单条升契约 6.8；方法表/参数/错误码/规则集/采纳口径一律不动）：
  · C10 数据件口径运行期可观测 —— _加载规则表 状态新增「数据件口径」「口径匹配」两键，
    _安全.规则表自检 同步暴露两字段；口径不一致（滞后 / 缺省 / 乱填）此前被静默采纳，
    运行期与自检均无从发现，只能靠台账人工同步（C-4/C-9 已因此复发两次）
  · 判定口径 —— 口径匹配 三态：true=一致、false=已采纳但不一致（含缺省空串）、
    null=数据件未采纳（降级态，无法判定）；**采纳行为、条数、缺建议数、原因、错误码零变更**

1.13 增量（缺陷修正版，C8 + C64 合并升契约 6.9；方法表/参数/错误码/规则集/采纳口径一律不动）：
  · C8 读盘上限语义拆分 —— 新增 _规则表上限，规则表加载只认它，_读盘上限 只留给业务读文件
    （B004）；二者取值均为 8 MiB，行为逐字不变，后续调任一阈值不再互相牵连
  · C64 规则表先判后读 —— _加载规则表 改 os.path.getsize 前置判上限，超限直接降级且
    文件字节 报磁盘真实字节（此前记的是已读字节数 8388609，与文件实况不符）；
    read(上限+1) 保留为 getsize 后文件增长竞态兜底，命中时原因串标注「读取中增长」

1.14 增量（能力面扩展 C8-1，单条升契约 6.10；方法表 15 项/参数/错误码/采纳口径/降级语义一律不动）：
  · C8-1 规则集扩容 —— 高危版本样例规则集 8 → 12 条，新增 commons-text / spring-core /
    jackson-databind / django 四条；_漏洞规则内建 与 数据/漏洞规则.json 同步扩容且保持
    逐条同值同序（内建仍为唯一权威兜底）；扩容只加条目不改结构：五元组形态、包名唯一、
    正则全可编译、建议字段齐全、整体回落口径与 缺建议 退化语义零变更

1.15 增量（C8-3 结构收敛版，单条升契约 6.11；方法表/参数/错误码/规则集/采纳口径一律不动）：
  · C8-3 依赖核查结论组装单点 —— 新增 _规则说明 / _结论 两个模块级纯函数，
    安全_依赖核查_清单 的清单模式与目录模式两处组装点改为单点调用；键名键序零变更，
    规则说明文案与既有取值逐字等价（消除原三处结论三元 + 三处文案的字面重复）
  · 结论三态口径 —— 判定顺序：命中非空 → 需升级；命中为空且规则外依赖非空 → 未覆盖；
    两者皆空 → 无命中。修复『规则集未覆盖』与『确实安全』同值输出『无命中』的
    不可区分缺陷（1.16 预研缺口组 8 依赖全部落入规则外依赖却输出无命中即为实证）
  · 冻结边界 —— 安全_依赖核查 属 1.1 既定方法，其函数体切片受基线硬守卫锁定，
    本版逐字不动，二元结论（需升级/无命中）为冻结态已声明行为，不在本版修正范围；
    运行口径常量沿用 1.14（先例：1.4 内部结构收敛版保 1.3）

1.16 增量（能力面扩展 C1/C2/C3，单条升契约 6.12；方法表 15 项/参数/错误码/采纳口径/降级语义一律不动）：
  · C1 规则元数据旁挂层 —— 新增 _规则元字段（生态/来源/公告/备注）四可选字段、
    _漏洞规则元内建 21 条内置副本与 _规则元 运行期快照；新增模块级纯函数 _校验规则元，
    四字段缺省补空串、出现则必须是字符串，任一非字符串即整表回落（不做部分采纳）；
    _加载规则表 每次加载先复位快照再整体采纳，状态新增「数据件口径」「口径匹配」两键。
    _校验规则表 的 5 元组口径与返回值结构逐字不动，可选键仅由 _校验规则元 放行
  · C2 规则集扩容 —— 高危版本样例规则集 12 → 21 条，按来源优先级尾追加 9 条
    （npm 3：minimist / axios / node-fetch；go 3：github.com/gin-gonic/gin /
    golang.org/x/text / github.com/dgrijalva/jwt-go；nuget 3：newtonsoft.json /
    log4net / icsharpcode.sharpziplib），存量 12 条逐字不动且顺序不变；
    生态分布 maven:6 npm:5 pypi:3 go:3 nuget:3 c:1，消除 gomod 与 dll 两类零覆盖空转；
    每条新规则附公告 ID 与一句话风险描述，禁止无出处规则
  · C3 规则集覆盖校验门 —— 新增 验证\第6级\校验_1.7_规则集覆盖.py（45 断言，rc=0 全 PASS），
    断言口径四同、双写同值同序、存量零回归、包名唯一、正则可编译、必填非空、
    生态分布、出处格式与公告域名白名单、顶层键集、整表回落、语义自洽
  · 已知限制 —— .NET 条目仅在「文件名含版本号」或「同目录版本文件」前提下可判；
    存量 12 条未登记公告 ID（备注已标注）

1.17 增量（依赖取数精度补强，单条升契约 6.13；方法表 15 项/参数/错误码/规则集/采纳口径一律不动）：
  · C1 dll 版本三级取数链路 —— 同名版本文件（.version/.ver）→ 同目录版本文件（仅单 dll 目录退化）→
    PE 资源 RT_VERSION 静态解析（StringFileInfo.FileVersion 优先，回落 VS_FIXEDFILEINFO 固定版本段），
    解除 1.16 挂账缺陷「dll 仅取文件名不解析 PE 版本」
  · C2 只读静态解析 —— 不加载、不执行、不校验证书链与时间戳；单件受 _PE版本读上限 约束，
    任何结构异常一律回落空串（不抛异常、不改调用方语义），文本口径优先不变
  · C3 计数口径零变更 —— 拓展来源计数六键名与语义不变（PE 命中仍计入 version 键），
    1.5 六键齐备、1.7 文本口径优先与目录级退化断言全部保持
  · 已知限制 —— PE 版本取资源版本，与运行期清单/side-by-side 实际加载版本可能不一致；
    未写版本资源的 dll 仍判为空版本（不臆造版本号）

1.18 增量（规则元消费方展示 + 未知字段前向兼容，C16-2/C16-3 合并升契约 6.14；
方法表 15 项/参数/错误码/规则集/采纳口径/降级语义一律不动）：
  · C18-1 元数据消费方三键 —— _加载规则表 状态字典尾追加「元条数」「元齐全条数」
    「元未知字段数」三键（既有 9 键语义与键序不动），安全_规则表自检 同步透出三字段；
    元齐全条数 按四字段全部非空计（存量 12 条未登记公告，长期为 9），
    元条数 取采纳后的元表行数（回落态取内置副本 21 行），元未知字段数 为未登记键去重数。
    此前元数据仅存模块级快照、消费方零可见（1.16/1.17 契约挂账项 C16-2 确为空账）
  · C18-2 未登记键前向兼容 —— 新增模块级常量 _规则主字段（五元组键名），与 _规则元字段
    合并构成已登记键全集；_校验规则元 不再静默丢弃未登记键，按源键名排序挂入该行
    「未知」子字典（原值透传，含嵌套与非字符串），无未登记键的行不产生该键；
    未知键不参与四键取值、不触发整表回落、不进入 安全.规则表自检 的元明细输出
  · 冻结边界 —— _校验规则表 五元组口径与返回值结构逐字不动，数据件（10190 B / 21 条 /
    口径 ZHC-BRIDGE-EXT-1.16）本版零改动；.manifest dll 外挂清单与 .version / PE 版本
    不一致告警两项按拍板继续挂账，不并入本版

1.19 增量（dll 取数第四级回落，C19-1 立项 + C19-2 取向关闭，升契约 6.15；
方法表 15 项/参数/错误码/规则集/采纳口径/写盘守卫一律不动）：
  · C19-1 外挂清单第四级回落 —— 新增 _dll清单版本 与五个模块级常量（_清单读上限
    _清单串长上限 _清单身份正则 _清单版本正则 _清单从属标记），dll 取版本链路
    由三级扩为四级：同名 <主名>.version/.ver → 同目录 VERSION/version.txt/.version
    → PE 资源 RT_VERSION → 外挂清单 <dll名>.manifest / <主名>.manifest 的
    assemblyIdentity/@version。**仅前三级全空时生效**，命中仍计入 version 计数键
  · C19-1 解析边界 —— 只读文件头 64 KiB、纯正则取标签（不构建 XML DOM、不做实体展开），
    UTF-16 BOM 自动识别；优先非从属程序集（标签内无 dependencyType 属性），
    其次任一匹配；缺文件/OSError/无 version 一律回落空串，绝不抛异常
  · C19-1 边界声明 —— 只认外挂 .manifest 文件，**不解析 dll 内嵌 RT_MANIFEST 资源**
    （本轮不入取数链，另立挂账 C19-3）
  · C19-2 同名版本与 PE 版本不一致告警（原 C18-4）—— 取向定为**不加告警**：
    四级链路优先级已固定且确定唯一取值，冲突属构建侧产物自身不一致，本件为体检器
    而非合规裁决器，不为此新增状态键、不改判定逻辑；该项由本版关闭挂账，代码零改动

合规边界：本件输出为「体检报告」，定为辅助结论，不替代专业渗透测试与正式 SCA 工具。
"""

import hashlib
import hmac
import io
import json
import os
import re
import struct
import sys
import time
import traceback

版本 = "1.0"
协议版本 = "1.0"
口径 = "ZHC-BRIDGE-EXT-1.16"

# 写盘禁区（Windows 系统核心路径，与外壳安全约束同源）
_禁区前缀 = [r"C:\Windows", r"C:\Program Files", r"C:\Program Files (x86)", r"C:\ProgramData"]
# 凭据类目录，禁止作为导出目标
_凭据片段 = [os.sep + ".ssh", os.sep + ".aws", os.sep + ".kube", os.sep + ".gnupg"]
# 业务读文件上限（_读文本 → B004），语义单一
_读盘上限 = 8 * 1024 * 1024
# 规则表加载上限，与业务读文件上限解耦（1.13 C8）；当前取值相等，两语义独立演进
_规则表上限 = 8 * 1024 * 1024

# 1.19 新增（C19-1）：dll 外挂 .manifest 清单取数边界
# 只读文件头 64 KiB、纯正则取 assemblyIdentity 标签（不构建 XML DOM、不做实体展开），
# 不解析 dll 内嵌 RT_MANIFEST 资源；标签扫描窗 2048 字符，版本串截 64 字符
_清单读上限 = 64 * 1024
_清单串长上限 = 64
_清单身份正则 = re.compile(r"<assemblyIdentity\b[^>]{0,2048}>", re.I)
_清单版本正则 = re.compile(r"\bversion\s*=\s*[\"']([^\"']{1,128})[\"']", re.I)
_清单从属标记 = re.compile(r"\bdependencyType\s*=", re.I)


# ---------------- 响应构造（与主桥同构） ----------------
def ok(结果):
    return {"成功": True, "结果": 结果}


def err(码, 信息):
    return {"成功": False, "错误": {"码": 码, "信息": 信息}}


# ---------------- 路径守卫 ----------------
def _查可写(路径):
    try:
        路径 = os.path.abspath(str(路径))
    except Exception:
        return None, err("B004", "参数校验失败：路径非法")
    小写 = 路径.lower()
    for 前缀 in _禁区前缀:
        if 小写 == 前缀.lower() or 小写.startswith(前缀.lower() + os.sep):
            return None, err("B006", "越权写盘：目标位于系统保护区（%s）" % 前缀)
    for 片段 in _凭据片段:
        if 片段.lower() in 小写:
            return None, err("B006", "越权写盘：目标位于凭据目录")
    return 路径, None


def _取路径(参数, 默认后缀=".json"):
    路径 = 参数.get("路径")
    if not 路径:
        return None, err("B004", "参数校验失败：缺少 路径")
    路径, 错误 = _查可写(路径)
    if 错误:
        return None, 错误
    if not os.path.splitext(路径)[1]:
        路径 += 默认后缀
    目录 = os.path.dirname(路径)
    if 目录 and not os.path.isdir(目录):
        try:
            os.makedirs(目录, exist_ok=True)
        except OSError as e:
            return None, err("B005", "写盘失败：目录不可创建（%s）" % e)
    return 路径, None


def _写文本(路径, 文本):
    try:
        with io.open(路径, "w", encoding="utf-8", newline="\n") as f:
            f.write(文本)
    except OSError as e:
        return err("B005", "写盘失败：%s" % e)
    return None


def _读文本(路径):
    路径, 错误 = _查可写(路径)
    if 错误:
        return None, 错误
    if not os.path.isfile(路径):
        return None, err("B004", "参数校验失败：文件不存在（%s）" % 路径)
    if os.path.getsize(路径) > _读盘上限:
        return None, err("B004", "参数校验失败：文件超过 %d 字节上限" % _读盘上限)
    for 编码 in ("utf-8-sig", "gbk"):
        try:
            with io.open(路径, "r", encoding=编码) as f:
                return f.read(), None
        except (UnicodeDecodeError, OSError):
            continue
    return None, err("B003", "依赖缺失：文本编码无法识别")


# ---------------- 表 IR 校验（与主桥同构） ----------------
def _取表(参数):
    表 = 参数.get("表")
    if not isinstance(表, dict):
        return None, err("B004", "参数校验失败：缺少 表")
    列 = 表.get("列")
    行 = 表.get("行")
    if not isinstance(列, list) or not isinstance(行, list):
        return None, err("B004", "参数校验失败：表 必须含 列 与 行 两个数组")
    列名 = []
    for c in 列:
        if isinstance(c, dict):
            if "名" not in c:
                return None, err("B004", "参数校验失败：列元素必须含 名")
            列名.append(str(c["名"]))
        else:
            列名.append(str(c))
    for r in 行:
        if not isinstance(r, list):
            return None, err("B004", "参数校验失败：行元素必须是数组")
        if len(r) != len(列名):
            return None, err("B004", "参数校验失败：某行元素个数与列数不一致")
    return (列名, 行), None


def _数(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _json_safe(v):
    if isinstance(v, float) and v == int(v):
        return int(v)
    return v


# ================= 一、网络安全维护与攻防支持（防御侧） =================

_类别集 = [
    ("小写字母", re.compile(r"[a-z]")),
    ("大写字母", re.compile(r"[A-Z]")),
    ("数字", re.compile(r"[0-9]")),
    ("符号", re.compile(r"[^\w\s]")),
]
_弱口令词表 = ["password", "123456", "qwerty", "admin", "letmein", "welcome",
               "iloveyou", "abc123", "666666", "888888", "111111", "zhc", "laomeng"]


def 安全_口令评估(参数):
    口令 = 参数.get("口令")
    if not isinstance(口令, str) or 口令 == "":
        return err("B004", "参数校验失败：缺少 口令")
    长度 = len(口令)
    类别 = [名 for 名, 正则 in _类别集 if 正则.search(口令)]
    池 = 0
    if "小写字母" in 类别:
        池 += 26
    if "大写字母" in 类别:
        池 += 26
    if "数字" in 类别:
        池 += 10
    if "符号" in 类别:
        池 += 33
    import math
    熵 = round(长度 * math.log2(池), 2) if 池 > 1 else 0.0
    问题 = []
    if 长度 < 8:
        问题.append("长度不足 8 位")
    if len(类别) < 3:
        问题.append("字符类别少于 3 类")
    if re.search(r"(.)\1{2,}", 口令):
        问题.append("存在连续重复字符")
    if re.search(r"(012|123|234|345|456|567|678|789|890|abc|qwe|asd)", 口令.lower()):
        问题.append("存在键盘或数字顺子")
    低 = 口令.lower()
    for 词 in _弱口令词表:
        if 词 in 低:
            问题.append("命中常见弱口令词（%s）" % 词)
            break
    if 熵 >= 80 and not 问题:
        等级 = "强"
    elif 熵 >= 50 and len(问题) <= 1:
        等级 = "中"
    else:
        等级 = "弱"
    return ok({"长度": 长度, "类别": 类别, "熵位": 熵, "等级": 等级,
               "问题": 问题, "清空回显": True})


def _派生(口令, 盐, 轮数):
    return hashlib.pbkdf2_hmac("sha256", 口令.encode("utf-8"), bytes.fromhex(盐), 轮数)


def 安全_口令散列(参数):
    口令 = 参数.get("口令")
    if not isinstance(口令, str) or 口令 == "":
        return err("B004", "参数校验失败：缺少 口令")
    轮数 = 参数.get("轮数")
    if 轮数 is None:
        轮数 = 120000
    try:
        轮数 = int(轮数)
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：轮数必须是整数")
    if 轮数 < 10000 or 轮数 > 600000:
        return err("B004", "参数校验失败：轮数须在 10000~600000 之间")
    盐 = 参数.get("盐")
    if 盐:
        if not re.fullmatch(r"[0-9a-fA-F]{16,128}", str(盐)) or len(str(盐)) % 2:
            return err("B004", "参数校验失败：盐必须是 16~128 位偶数长度十六进制")
        盐 = str(盐).lower()
    else:
        盐 = os.urandom(16).hex()
    散列 = _派生(口令, 盐, 轮数).hex().upper()
    return ok({"算法": "PBKDF2-HMAC-SHA256", "盐": 盐, "轮数": 轮数,
               "散列": 散列, "散列位数": len(散列) * 4, "明文落盘": False})


def 安全_口令核验(参数):
    口令 = 参数.get("口令")
    盐 = 参数.get("盐")
    散列 = 参数.get("散列")
    if not isinstance(口令, str) or not 盐 or not 散列:
        return err("B004", "参数校验失败：需要 口令 / 盐 / 散列")
    轮数 = 参数.get("轮数")
    if 轮数 is None:
        轮数 = 120000
    try:
        轮数 = int(轮数)
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：轮数必须是整数")
    if 轮数 < 10000 or 轮数 > 600000:
        return err("B004", "参数校验失败：轮数须在 10000~600000 之间")
    try:
        算得 = _派生(口令, str(盐), 轮数).hex().upper()
    except ValueError as e:
        return err("B004", "参数校验失败：盐不是合法十六进制（%s）" % e)
    一致 = hmac.compare_digest(算得, str(散列).upper())
    return ok({"一致": 一致, "比对方式": "常量时间"})


# 日志审计规则：只识别「防御侧可见的异常形态」，不含任何攻击构造
_日志规则 = [
    # 登录失败：既认显式文案，也认「认证类路径 + 401/403」这一日志里更常见的客观形态，
    # 否则只写状态码的访问日志会整类漏报（首轮门禁实测漏报即源于此）。
    ("登录失败", re.compile(r"(?i)(failed login|login failed|authentication fail|auth failed|登录失败|认证失败"
                          r"|\"(?:GET|POST|PUT)\s+[^\"]*(?:login|signin|sign-in|auth|token)[^\"]*\"\s+40[13])")),
    ("路径遍历", re.compile(r"(\.\./|\.\.\\|%2e%2e|%252e)")),
    ("注入特征", re.compile(r"(?i)(union\s+select|\bor\s+1=1|sleep\(\s*\d+\s*\)|information_schema|'\s*or\s*')")),
    ("脚本注入", re.compile(r"(?i)(<script|onerror\s*=|javascript:|%3cscript)")),
    ("提权动作", re.compile(r"(?i)(sudo\s+su|runas|/etc/shadow|net\s+localgroup\s+administrators|提权)")),
    ("敏感文件", re.compile(r"(?i)(\.git/config|\.env\b|id_rsa|web\.config|\.htpasswd)")),
    ("扫描探针", re.compile(r"(?i)(nmap|nikto|sqlmap|masscan|acunetix|awvs)")),
]


def 安全_日志审计(参数):
    行们 = 参数.get("行")
    if 行们 is None:
        路径 = 参数.get("路径")
        if not 路径:
            return err("B004", "参数校验失败：需要 行 或 路径")
        文本, 错误 = _读文本(路径)
        if 错误:
            return 错误
        行们 = 文本.splitlines()
    if not isinstance(行们, list):
        return err("B004", "参数校验失败：行 必须是数组")
    阈值 = 参数.get("阈值")
    if 阈值 is None:
        阈值 = 3
    try:
        阈值 = int(阈值)
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：阈值必须是整数")
    if 阈值 < 1 or 阈值 > 1000:
        return err("B004", "参数校验失败：阈值须在 1~1000 之间")
    计数 = {}
    样例 = []
    for i, 行 in enumerate(行们, 1):
        s = str(行)
        for 规则, 正则 in _日志规则:
            if 正则.search(s):
                计数[规则] = 计数.get(规则, 0) + 1
                if len(样例) < 20:
                    样例.append({"行号": i, "规则": 规则, "摘要": s[:160]})
    告警 = sorted([{"规则": k, "次数": v} for k, v in 计数.items() if v >= 阈值],
                  key=lambda x: -x["次数"])
    return ok({"总行数": len(行们), "命中数": sum(计数.values()), "规则计数": 计数,
               "超阈值规则": 告警, "样例": 样例, "阈值": 阈值,
               "定级": "需处置" if 告警 else ("需关注" if 计数 else "无异常")})


_基线项 = [
    ("调试开关", lambda c: not c.get("调试模式"), "生产环境必须关闭调试模式"),
    ("默认口令", lambda c: not c.get("默认口令"), "禁止保留出厂默认口令"),
    ("明文密钥", lambda c: not c.get("明文密钥"), "密钥必须来自环境变量或密钥库，不得明文入库"),
    ("目录列举", lambda c: not c.get("目录列举"), "禁止开启目录浏览"),
    ("跨域通配", lambda c: c.get("允许来源") not in ("*", "any"), "CORS 不得使用通配来源"),
    ("传输加密", lambda c: str(c.get("最低TLS") or "") in ("1.2", "1.3"), "最低 TLS 版本须为 1.2 或 1.3"),
    ("日志留存", lambda c: int(c.get("日志留存天") or 0) >= 30, "安全日志留存不少于 30 天"),
    ("最小权限", lambda c: bool(c.get("最小权限")), "运行账号须遵循最小权限"),
]


def 安全_配置基线(参数):
    配置 = 参数.get("配置")
    if not isinstance(配置, dict):
        return err("B004", "参数校验失败：缺少 配置")
    检查 = []
    for 名称, 判定, 说明 in _基线项:
        try:
            通过 = bool(判定(配置))
        except (TypeError, ValueError):
            通过 = False
        检查.append({"项": 名称, "通过": 通过, "要求": 说明})
    失败 = [c["项"] for c in 检查 if not c["通过"]]
    结论 = "通过" if not 失败 else ("失败" if len(失败) >= 3 else "告警")
    return ok({"检查": 检查, "未通过": 失败, "结论": 结论,
               "检查项数": len(检查)})


# 已知高危版本样例规则：仅作演示与自检，不构成完整漏洞库；1.6 C1 起本副本为唯一权威兜底，1.8 C5 起与数据件同为 5 元组（含 建议版本 / 建议动作）；1.14 C8-1 起 8 → 12 条，仍须与数据件逐条同值同序
_漏洞规则内建 = [
    ("log4j-core", r"^2\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14)(\.\d+)?$", "Log4Shell 类远程代码执行风险", "2.17.2", "升级到 2.17.2 及以上；无法升级则移除 JndiLookup 类并禁用 JNDI"),
    ("fastjson", r"^1\.2\.(2[0-4]|4[0-7])$", "反序列化远程代码执行风险", "1.2.83", "升级到 1.2.83 及以上；关闭 autoType 并启用安全模式"),
    ("struts2-core", r"^2\.(3|5)\.", "OGNL 表达式注入风险", "6.4.0", "升级到 6.4.0 及以上；无法升级则下线暴露的 OGNL 入口"),
    ("jquery", r"^(1\.|2\.|3\.[0-4]\.)", "DOM 型跨站脚本风险", "3.7.1", "升级到 3.7.1 及以上；同步复核 .html() 与 $() 的 HTML 拼接点"),
    ("lodash", r"^(4\.17\.(0|1[0-9]|20))$", "原型污染风险", "4.17.21", "升级到 4.17.21 及以上；复核 merge/defaultsDeep 的输入来源"),
    ("openssl", r"^1\.0\.", "已停止维护的加密库版本", "1.1.1w 或 3.x LTS", "升级到受维护分支；同步替换绑定旧 ABI 的二进制依赖"),
    ("pyyaml", r"^5\.[0-3]", "不安全反序列化风险", "6.0.2", "升级到 6.0.2 及以上；一律改用 safe_load"),
    ("requests", r"^(2\.[0-9]|2\.1[0-9])\.", "证书校验历史缺陷", "2.32.3", "升级到 2.32.3 及以上；显式传入 verify 与超时"),
    ("commons-text", r"^1\.(5|6|7|8|9)(\.\d+)?$", "StringSubstitutor 脚本前缀注入风险", "1.10.0", "升级到 1.10.0 及以上；禁用不受信输入的脚本前缀插值"),
    ("spring-core", r"^5\.(2\.([0-9]|1[0-9])|3\.([0-9]|1[0-7]))(\.\d+)?$", "数据绑定路径远程代码执行风险", "5.3.18", "升级到 5.3.18 或 5.2.20 及以上；无法升级则改用字段白名单绑定"),
    ("jackson-databind", r"^2\.(9|1[0-2])(\.\d+)?$", "多态反序列化远程代码执行风险", "2.13.2.1", "升级到 2.13.2.1 及以上；关闭 enableDefaultTyping 与不受信多态基类"),
    ("django", r"^((1|2|3)\.|4\.0\.[0-6]$|4\.1\.0$)", "查询表达式注入风险", "4.1.1", "升级到 4.1.1 / 4.0.7 / 3.2.15 及以上；复核 Trunc 与 Extract 的入参来源"),
    # 1.16 C2：按来源优先级尾追加 9 条（npm 3 / go 3 / nuget 3），存量 12 条逐字不动
    ("minimist", r"^(0\.2\.[0-3]|1\.2\.[0-5])$", "原型污染风险", "1.2.6", "升级到 1.2.6（0.x 分支 0.2.4）及以上；复核 argv 解析入口的入参来源"),
    ("axios", r"^0\.(0\.\d+|1\d\.\d+|2[01]\.[01])$", "正则复杂度拒绝服务风险", "0.21.2", "升级到 0.21.2 及以上（建议直接进入受维护的 1.x）；复核自定义 URL 正则的入参"),
    ("node-fetch", r"^(2\.([0-5]\.\d+|6\.[0-6])|3\.(0\.\d+|1\.0))$", "重定向时泄漏敏感请求头风险", "2.6.7 或 3.1.1", "升级到 2.6.7 / 3.1.1 及以上；重定向场景显式设置 redirect 与 headers 白名单"),
    ("github.com/gin-gonic/gin", r"^1\.[0-8](\.[0-9]+)?$", "X-Forwarded-Prefix 输入校验不当风险", "1.9.0", "升级到 1.9.0 及以上；无法升级则不得直接信任 X-Forwarded-Prefix 头"),
    ("golang.org/x/text", r"^(0\.[0-2]\.\d+|0\.3\.[0-7])$", "Accept-Language 解析拒绝服务风险", "0.3.8", "升级到 0.3.8 及以上；对不可信 Accept-Language 头做长度与格式预校验"),
    ("github.com/dgrijalva/jwt-go", r"^(2\.\d+\.\d+|3\.[0-2]\.\d+)$", "aud 声明校验绕过风险", "golang-jwt/jwt 3.2.1+", "该库无官方补丁，迁移到 golang-jwt/jwt 3.2.1 及以上；不得依赖 aud 类型断言"),
    ("newtonsoft.json", r"^(?:[0-9]|1[0-2])\.\d+\.\d+$", "深嵌套 JSON 拒绝服务风险", "13.0.1", "升级到 13.0.1 及以上；显式设置 MaxDepth 并限制不可信 JSON 嵌套层级"),
    ("log4net", r"^(1\.\d+\.\d+|2\.0\.[0-9])$", "配置文件解析 XXE 风险", "2.0.10", "升级到 2.0.10 及以上；配置文件不得取自不可信来源，禁用外部实体解析"),
    ("icsharpcode.sharpziplib", r"^1\.[0-2]\.\d+$|^1\.3\.[0-2]$", "解压目录穿越风险", "1.3.3", "升级到 1.3.3 及以上；解压目标路径须以分隔符结尾并做规范化校验"),
]


# ---------------- 1.16 C1：规则元数据旁挂层 ----------------
# 口径：主表 _漏洞规则内建 与 数据件 规则 仍是 5 元组，结构与语义零变更；生态 / 来源 / 公告 / 备注
# 四个可选字段旁挂在本副本中，与数据件逐条同值同序（双写）。四字段一律可选，缺省按空串；
# 缺省不报错，出现则必须是字符串，任何一条非字符串即整体回落内置（N4 不做部分采纳）。
# 旧读取逻辑（_校验规则表 / _比对已规范 / 安全_规则表自检）对元数据零感知。
_规则元字段 = ("生态", "来源", "公告", "备注")

# 1.18 C18-2：规则表主字段（_校验规则表 读取的 5 元组键名）。与 _规则元字段 合并构成
# 数据件已登记键全集，二者之外的键视为「未登记键」，按取向1 保留透传、不导致回落。
_规则主字段 = ("名", "版本正则", "风险", "建议版本", "建议动作")

_漏洞规则元内建 = [
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "npm", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "npm", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "c", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "pypi", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "pypi", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "maven", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "pypi", "来源": "", "公告": "", "备注": "1.16 前存量条目，未登记公告 ID"},
    {"生态": "npm", "来源": "CVE-2021-44906 / GHSA-xvch-5gv4-984h",
     "公告": "https://github.com/advisories/GHSA-xvch-5gv4-984h",
     "备注": "minimist 1.2.6 以下原型污染；0.x 分支修于 0.2.4"},
    {"生态": "npm", "来源": "CVE-2021-3749 / GHSA-cph5-m8f7-6c5x",
     "公告": "https://github.com/advisories/GHSA-cph5-m8f7-6c5x",
     "备注": "axios 0.21.2 以下正则复杂度拒绝服务"},
    {"生态": "npm", "来源": "CVE-2022-0235 / GHSA-r683-j2x4-v87g",
     "公告": "https://github.com/advisories/GHSA-r683-j2x4-v87g",
     "备注": "node-fetch 2.6.7 / 3.1.1 以下重定向时泄漏敏感请求头"},
    {"生态": "go", "来源": "CVE-2023-26125 / GHSA-3vp4-m3rf-835h",
     "公告": "https://github.com/advisories/GHSA-3vp4-m3rf-835h",
     "备注": "gin 1.9.0 以下 X-Forwarded-Prefix 输入校验不当"},
    {"生态": "go", "来源": "CVE-2022-32149 / GHSA-69ch-w2m2-3vjp",
     "公告": "https://github.com/advisories/GHSA-69ch-w2m2-3vjp",
     "备注": "golang.org/x/text 0.3.8 以下 Accept-Language 拒绝服务"},
    {"生态": "go", "来源": "CVE-2020-26160 / GHSA-w73w-5m7g-f7qc",
     "公告": "https://github.com/advisories/GHSA-w73w-5m7g-f7qc",
     "备注": "jwt-go 无补丁，官方建议迁移 golang-jwt/jwt 3.2.1+"},
    {"生态": "nuget", "来源": "CVE-2024-21907 / GHSA-5crp-9r3c-p9vr",
     "公告": "https://github.com/advisories/GHSA-5crp-9r3c-p9vr",
     "备注": "Newtonsoft.Json 13.0.1 以下深嵌套 JSON 拒绝服务；规则名取 dll 文件名小写"},
    {"生态": "nuget", "来源": "CVE-2018-1285",
     "公告": "https://www.cve.org/CVERecord?id=CVE-2018-1285",
     "备注": "Apache log4net 2.0.10 以下配置文件解析存在 XXE"},
    {"生态": "nuget", "来源": "CVE-2021-32842",
     "公告": "https://www.cve.org/CVERecord?id=CVE-2021-32842",
     "备注": "ICSharpCode.SharpZipLib 1.0.0~1.3.2 目录穿越；规则名取 dll 文件名小写"},
]

# 当前生效的元数据快照：默认等于内置副本，_加载规则表 采纳合法数据件后原地切片替换（引用稳定）。
# 只读旁挂，不参与任何判定路径，也不进 _规则表状态 的键集。
_规则元 = [dict(项) for 项 in _漏洞规则元内建]


def 安全_依赖核查(参数):
    依赖 = 参数.get("依赖")
    if not isinstance(依赖, list):
        return err("B004", "参数校验失败：缺少 依赖 数组")
    规范 = []
    for 项 in 依赖:
        if not isinstance(项, dict) or not 项.get("名"):
            return err("B004", "参数校验失败：依赖元素必须含 名")
        规范.append((str(项["名"]).lower(), str(项.get("版本") or "")))
    命中, 未知 = _比对已规范(规范)
    return ok({"依赖数": len(依赖), "命中": 命中, "规则外依赖": 未知,
               "结论": "需升级" if 命中 else "无命中",
               "规则说明": "内置样例规则 %d 条，正式交付须接 CVE 库复核" % len(_漏洞规则)})


def _规范依赖(依赖):
    """把依赖数组规范为 [(名, 版本)]。元素支持：
    对象 {名,版本}；字符串『名@版本』『名 版本』『名』。非法元素返回 None（调用方回 B004）。"""
    出 = []
    for 项 in 依赖:
        if isinstance(项, dict):
            名 = str(项.get("名") or "").strip().lower()
            版本号 = str(项.get("版本") or "").strip()
        elif isinstance(项, str):
            串 = 项.strip()
            if "@" in 串:
                左, 右 = 串.rsplit("@", 1)
                名, 版本号 = 左.strip().lower(), 右.strip()
            else:
                段 = 串.split(None, 1)
                名 = 段[0].strip().lower()
                版本号 = 段[1].strip() if len(段) > 1 else ""
        else:
            return None
        if not 名:
            return None
        出.append((名, 版本号))
    return 出


def _取建议(规则):
    """取规则的建议版本与建议动作；旧 3 元组规则按空串退化，返回 (建议版本, 建议动作)。"""
    return (规则[3] if len(规则) > 3 else "", 规则[4] if len(规则) > 4 else "")

def _规则说明():
    """1.15 单点：规则说明文案唯一生成点，消除 C8-3 三处逐字重复。"""
    return "内置样例规则 %d 条，正式交付须接 CVE 库复核" % len(_漏洞规则)


def _结论(命中, 未知):
    """1.15 单点：结论三态唯一生成点，消除 C8-3 三处逐字重复。
    三态语义（修复 1.16 预研暴露的『没查』与『没事』不可区分缺陷）：
      需升级 —— 规则内命中非空（未覆盖项一并见 规则外依赖）
      未覆盖 —— 命中为空且存在规则外依赖，即该依赖未被规则集覆盖，等于没查
      无命中 —— 命中与规则外依赖均为空，规则集已覆盖且确实安全
    入参 命中/未知 均为 _比对已规范 返回的 list，调用方须先判 命中 is None。"""
    if 命中:
        return "需升级"
    if 未知:
        return "未覆盖"
    return "无命中"


def _比对已规范(规范):
    """规则比对内核。入参为已规范的 [(名, 版本)]，返回 (命中, 未知)。
    调用方负责入参校验与命名规范化，本函数不做形态判定。"""
    命中 = []
    未知 = []
    for 名, 版本号 in 规范:
        规则 = next((r for r in _漏洞规则 if r[0] == 名), None)
        if not 规则:
            未知.append(名)
            continue
        if 版本号 and re.search(规则[1], 版本号):
            建版, 建作 = _取建议(规则)
            命中.append({"名": 名, "版本": 版本号, "风险": 规则[2],
                         "建议版本": 建版, "建议动作": 建作})
    return 命中, 未知


def _比对依赖(依赖):
    规范 = _规范依赖(依赖)
    if 规范 is None:
        return None, None
    return _比对已规范(规范)


_依赖jar规则 = re.compile(r"^(?P<名>.+?)-(?P<版本>\d[\w.\-]*?)\.jar$", re.IGNORECASE)
_跳过jar尾 = ("-sources", "-javadoc", "-tests", "-test")

# ---- 1.5 新增：依赖源扩展（C4）与 dll 退化取版本（C2 退化版）----
# 口径：全部按纯文本解析，零第三方依赖；不解析 dll 的 PE 资源，不读压缩包内部。
_依赖req行 = re.compile(r"^(?P<名>[A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?\s*(?P<spec>[<>=!~][^;]*)?\s*(?:;.*)?$")
_依赖req版 = re.compile(r"[<>=!~]=?\s*([0-9][\w.\-+]*)")
_依赖pom块 = re.compile(r"<dependency>(.*?)</dependency>", re.S | re.I)
_依赖pom名 = re.compile(r"<artifactId>\s*([^<]+?)\s*</artifactId>", re.I)
_依赖pom版 = re.compile(r"<version>\s*([^<]+?)\s*</version>", re.I)
_依赖gomod块 = re.compile(r"require\s*\((.*?)\)", re.S)
_依赖gomod键值 = re.compile(r'^(name|version)\s*=\s*"([^"]*)"')
_锁文件名 = ("package-lock.json", "npm-shrinkwrap.json", "cargo.lock", "poetry.lock",
             "pipfile.lock", "yarn.lock")
_版本文本名 = ("version", "version.txt", ".version")
# 1.7 新增（C6-1/C6-3）：yarn 版本行兼容 v1 引号式与 Berry 冒号式；dll 同名版本文件后缀
_依赖yarn版 = re.compile(r'^\s+version\s*:?\s*"?([^"\s]+)"?\s*(?:#.*)?$')
_同名版本后缀 = (".version", ".ver")
# 1.17 C2：PE 版本资源解析边界（只读头与版本块，不整体载入大文件）
_PE版本读上限 = 1024 * 1024
_PE版本块上限 = 1 << 20
_PE版本串长上限 = 64
_PE资源类型_版本 = 16
_PE固定版本签名 = 0xFEEF04BD
_拓展扫描说明 = ("1.5 扩展：另识别 requirements*.txt、pom.xml、go.mod 与 package-lock/shrinkwrap/"
                 "Cargo.lock/poetry.lock/Pipfile.lock/yarn.lock；dll 取版本四级链路——同名 "
                 "<主名>.version/.ver → 同目录 VERSION/version.txt/.version 首行 → 1.17 起 PE 资源 "
                 "RT_VERSION 静态解析（FileVersion 优先、固定版本段回落）→ 1.19 起外挂清单 "
                 "<dll名>.manifest / <主名>.manifest 的 assemblyIdentity/@version（仅前三级全空时生效）；"
                 "原有 jar/dist-info/"
                 "package.json 口径不变，来源计数六键名与语义保持原义")


def _读轻(路):
    """容错读文本（不抛），供新源解析使用。"""
    try:
        with io.open(路, "r", encoding="utf-8-sig", errors="replace") as f:
            return f.read(1 << 20)
    except OSError:
        return ""


def _解析_requirements(文本):
    出 = []
    for 行 in 文本.splitlines():
        行 = 行.strip()
        if not 行 or 行.startswith("-"):
            continue
        行 = 行.split("#", 1)[0].split(";", 1)[0].strip()
        m = _依赖req行.match(行)
        if not m:
            continue
        v = _依赖req版.search(m.group("spec") or "")
        出.append((m.group("名"), v.group(1) if v else ""))
    return 出


def _解析_pom(文本):
    出 = []
    for 块 in _依赖pom块.findall(文本):
        名 = _依赖pom名.search(块)
        if not 名:
            continue
        版 = _依赖pom版.search(块)
        出.append((名.group(1).strip(), 版.group(1).strip() if 版 else ""))
    return 出


def _解析_gomod(文本):
    出 = []
    分段 = [块 for 块 in _依赖gomod块.findall(文本)]
    for 块 in 分段:
        for 行 in 块.splitlines():
            行 = 行.split("//", 1)[0].strip()
            if not 行:
                continue
            段 = 行.split()
            if len(段) >= 2 and 段[1].startswith("v"):
                出.append((段[0], 段[1][1:]))
    for 行 in 文本.splitlines():
        行 = 行.split("//", 1)[0].strip()
        if 行.startswith("require ") and not 行[len("require "):].lstrip().startswith("("):
            段 = 行[len("require "):].split()
            if len(段) >= 2 and 段[1].startswith("v"):
                出.append((段[0], 段[1][1:]))
    return 出


def _解析_键值锁(文本):
    """Cargo.lock / poetry.lock 的 [[package]] 段。
    1.7（C6-2）：改段级累积、收尾统一出口——name 与 version 顺序无关、不要求相邻两行，
    段内其他键不干扰；此前"配齐即封段"会让 version 行在 name 之前的段整体静默丢失。"""
    出 = []
    段 = {}

    def 收段():
        if 段.get("name") and 段.get("version"):
            出.append((段["name"], 段["version"]))

    for 行 in 文本.splitlines():
        s = 行.strip()
        if s == "[[package]]":
            收段()
            段 = {}
            continue
        m = _依赖gomod键值.match(s)
        if m:
            段.setdefault(m.group(1), m.group(2))
    收段()
    return 出


def _解析_包锁(包):
    """package-lock.json / npm-shrinkwrap.json。"""
    出 = []
    if not isinstance(包, dict):
        return 出
    分组 = 包.get("packages")
    if isinstance(分组, dict):
        for 键, 值 in 分组.items():
            if not 键 or not isinstance(值, dict):
                continue
            名 = 值.get("name") or str(键).rsplit("node_modules/", 1)[-1]
            if 名:
                出.append((str(名), str(值.get("version") or "")))
    依赖段 = 包.get("dependencies")
    if isinstance(依赖段, dict):
        for 名, 值 in 依赖段.items():
            if isinstance(值, dict):
                出.append((str(名), str(值.get("version") or "")))
    return 出


def _解析_pipfile锁(包):
    出 = []
    if not isinstance(包, dict):
        return 出
    for 段 in ("default", "develop"):
        表 = 包.get(段)
        if isinstance(表, dict):
            for 名, 值 in 表.items():
                if isinstance(值, dict):
                    版 = str(值.get("version") or "").lstrip("= ")
                elif isinstance(值, str):
                    版 = 值.lstrip("= ")
                else:
                    版 = ""
                出.append((str(名), 版))
    return 出


def _yarn段名(段):
    """1.7 新增（C6-1）：从 yarn 段头别名取包名，兼容 pkg@range 与 @scope/pkg@npm:range。"""
    段 = str(段).strip().strip('"').strip("'")
    if not 段 or "@workspace:" in 段:
        return ""
    位 = 段.find("@", 1) if 段.startswith("@") else 段.find("@")
    return 段[:位].strip() if 位 > 0 else 段


def _解析_yarn锁(文本):
    """1.7（C6-1）：段头进入时先重置别名集（防上一段无 version 行时残留污染下一段）；
    兼容 Yarn Berry（v2+）的 `version: x` 形式与 `__metadata` 元数据段。"""
    出 = []
    名们 = []
    for 行 in 文本.splitlines():
        if not 行.strip() or 行.lstrip().startswith("#"):
            continue
        if not 行.startswith((" ", "\t")) and 行.rstrip().endswith(":"):
            名们 = []
            段头 = 行.strip().rstrip(":").strip()
            if 段头.startswith("__"):
                continue
            for 段 in 段头.split(","):
                名 = _yarn段名(段)
                if 名:
                    名们.append(名)
            continue
        m = _依赖yarn版.match(行)
        if m and 名们:
            for 名 in 名们:
                出.append((名, m.group(1)))
            名们 = []
    return 出


def _同目录版本文本(目录, 缓存):
    """C2 退化版：只读同目录 VERSION / version.txt / .version 的首行，不解析 PE 资源。"""
    if 目录 in 缓存:
        return 缓存[目录]
    值 = ""
    try:
        名们 = sorted(os.listdir(目录))
    except OSError:
        名们 = []
    for 名 in 名们:
        if 名.lower() in _版本文本名 and os.path.isfile(os.path.join(目录, 名)):
            with io.open(os.path.join(目录, 名), "r", encoding="utf-8-sig", errors="replace") as f:
                首 = f.readline().strip()
            if 首:
                值 = 首[:64]
            break
    缓存[目录] = 值
    return 值


def _同dll版本文本(目录, dll名, 缓存):
    """1.7 新增（C6-3）：dll 同名版本文件优先（<主名>.version / <主名>.ver），取不到返回空串。"""
    主 = os.path.splitext(str(dll名))[0]
    键 = ("dll", os.path.abspath(目录), 主)
    if 键 in 缓存:
        return 缓存[键]
    值 = ""
    for 尾 in _同名版本后缀:
        路 = os.path.join(目录, 主 + 尾)
        if os.path.isfile(路):
            首 = ""
            try:
                with io.open(路, "r", encoding="utf-8-sig", errors="replace") as f:
                    首 = f.readline().strip()
            except OSError:
                首 = ""
            if 首:
                值 = 首[:64]
                break
    缓存[键] = 值
    return 值


def _dll清单版本(目录, dll名, 缓存):
    """1.19 新增（C19-1）：读 dll 外挂清单的程序集版本（<dll名>.manifest / <主名>.manifest）。

    只读文件头 _清单读上限 字节，纯正则取 assemblyIdentity 的 version 属性；
    优先非从属程序集（标签内无 dependencyType），其次任一匹配；UTF-16 BOM 自动识别。
    缺文件 / OSError / 无 version / 结构异常一律回落空串，绝不抛异常。"""
    原 = str(dll名)
    主 = os.path.splitext(原)[0]
    键 = ("man", os.path.abspath(目录), 主)
    if 键 in 缓存:
        return 缓存[键]
    值 = ""
    候选 = []
    for 文件 in (原 + ".manifest", 主 + ".manifest"):
        if 文件 not in 候选:
            候选.append(文件)
    for 文件 in 候选:
        路 = os.path.join(目录, 文件)
        if not os.path.isfile(路):
            continue
        try:
            with io.open(路, "rb") as f:
                头 = f.read(_清单读上限)
        except OSError:
            continue
        if 头[:2] in (b"\xff\xfe", b"\xfe\xff"):
            文本 = 头.decode("utf-16", "replace")
        else:
            文本 = 头.decode("utf-8-sig", "replace")
        首值 = ""
        次值 = ""
        for 标签 in _清单身份正则.findall(文本):
            命 = _清单版本正则.search(标签)
            if not 命:
                continue
            串 = 命.group(1).strip()[: _清单串长上限]
            if not 串:
                continue
            if _清单从属标记.search(标签):
                if not 次值:
                    次值 = 串
            elif not 首值:
                首值 = 串
                break
        值 = 首值 or 次值
        if 值:
            break
    缓存[键] = 值
    return 值


def _PE对齐4(数):
    """1.17 C1：PE 版本块内的 DWORD 对齐。"""
    return (数 + 3) // 4 * 4


def _解PE版本块(块):
    """1.17 C1：解析 VS_VERSIONINFO 块，返回 {"固定": 固定版本串, "串": {键: 值}}。

    前进量按「键尾 DWORD 对齐 + 值字节数」推算，不依赖 wLength —— 实测存在未 4 对齐的
    wLength（如 StringFileInfo 716 / StringTable 680），依赖 wLength 会漏掉字符串层。"""
    出 = {"固定": "", "串": {}}
    if not isinstance(块, (bytes, bytearray)) or len(块) < 8:
        return 出
    总长 = struct.unpack_from("<H", 块, 0)[0]
    止 = min(总长, len(块)) if 总长 >= 8 else len(块)

    def 取键(位):
        字 = []
        while 位 + 1 < 止 and len(字) < 128:
            码 = struct.unpack_from("<H", 块, 位)[0]
            位 += 2
            if 码 == 0:
                break
            字.append(chr(码) if 码 < 0x110000 else "")
        return "".join(字), 位

    def 遍历(起, 终, 深):
        位 = 起
        轮 = 0
        while 位 + 6 <= 终 and 轮 < 256:
            轮 += 1
            值长 = struct.unpack_from("<H", 块, 位 + 2)[0]
            键, 键尾 = 取键(位 + 6)
            值起 = _PE对齐4(键尾)
            if 深 == 0:
                值字节 = 52 if (值长 >= 52 and 值起 + 52 <= 终) else 值长
                if 值字节 == 52 and struct.unpack_from("<I", 块, 值起)[0] == _PE固定版本签名:
                    高 = struct.unpack_from("<I", 块, 值起 + 8)[0]
                    低 = struct.unpack_from("<I", 块, 值起 + 12)[0]
                    出["固定"] = "%d.%d.%d.%d" % (高 >> 16, 高 & 0xFFFF, 低 >> 16, 低 & 0xFFFF)
            elif 深 == 3:
                if 键 and 值长 and 值起 + 值长 * 2 <= 终:
                    文 = 块[值起:值起 + 值长 * 2].decode("utf-16-le", "replace")
                    文 = 文.split("\x00", 1)[0].strip()
                    if 文 and 键 not in 出["串"]:
                        出["串"][键] = 文
                值字节 = 值长 * 2
            else:
                值字节 = 值长 * 2
            子起 = _PE对齐4(值起 + 值字节)
            if 深 < 3 and 子起 < 终:
                遍历(子起, 终, 深 + 1)
            if 子起 <= 位:
                return
            位 = 子起

    遍历(0, 止, 0)
    return 出


def _标准化版本串(串):
    """1.17 C1：把 FileVersion 文本规范为点分数字串（'1, 2, 3, 4'→'1.2.3.4'），去尾随 .0 且至少留两段。"""
    数 = re.findall(r"\d+", str(串 or ""))[:4]
    while len(数) > 2 and 数[-1] == "0":
        数.pop()
    return ".".join(数)


def _PE版本块(读, 大):
    """1.17 C1：按需读取 PE 版本资源块（只读头与版本块，不整体载入文件）。

    读 = 读(偏移, 长度) -> bytes 回调（内存态直接切片，文件态用 seek）；大 = 总字节数。
    返回版本块字节；非 PE / 无 RT_VERSION / 结构异常一律返回 b""，不抛异常。"""
    try:
        头 = 读(0, 0x40)
        if len(头) < 0x40 or 头[:2] != b"MZ":
            return b""
        PE位 = struct.unpack_from("<I", 头, 0x3C)[0]
        if PE位 < 0x40 or PE位 + 24 > 大:
            return b""
        段 = 读(PE位, 24)
        if len(段) < 24 or 段[:4] != b"PE\0\0":
            return b""
        节数 = struct.unpack_from("<H", 段, 6)[0]
        可选长 = struct.unpack_from("<H", 段, 20)[0]
        if 节数 <= 0 or 节数 > 96 or 可选长 < 60:
            return b""
        可选 = PE位 + 24
        魔数段 = 读(可选, 2)
        if len(魔数段) < 2:
            return b""
        魔数 = struct.unpack_from("<H", 魔数段, 0)[0]
        if 魔数 == 0x10B:
            目录 = 可选 + 96
        elif 魔数 == 0x20B:
            目录 = 可选 + 112
        else:
            return b""
        项 = 读(目录 + 16, 8)
        if len(项) < 8:
            return b""
        资源RVA = struct.unpack_from("<I", 项, 0)[0]
        if not 资源RVA:
            return b""
        节原 = 读(可选 + 可选长, 节数 * 40)
        if len(节原) < 节数 * 40:
            return b""
        节们 = []
        for i in range(节数):
            基 = i * 40
            节们.append((struct.unpack_from("<I", 节原, 基 + 12)[0],
                         struct.unpack_from("<I", 节原, 基 + 8)[0],
                         struct.unpack_from("<I", 节原, 基 + 20)[0]))

        def 换算(RVA):
            for 虚址, 虚长, 原始 in 节们:
                if 虚址 <= RVA < 虚址 + max(虚长, 1):
                    偏移 = 原始 + (RVA - 虚址)
                    return 偏移 if 0 <= 偏移 < 大 else None
            return None

        资源基 = 换算(资源RVA)
        if 资源基 is None:
            return b""
        目头 = 读(资源基, 16)
        if len(目头) < 16:
            return b""
        项数 = struct.unpack_from("<H", 目头, 12)[0] + struct.unpack_from("<H", 目头, 14)[0]
        if 项数 <= 0 or 项数 > 4096:
            return b""
        类型项 = 读(资源基 + 16, 项数 * 8)
        if len(类型项) < 项数 * 8:
            return b""
        版本目 = None
        for i in range(项数):
            类型ID = struct.unpack_from("<I", 类型项, i * 8)[0]
            子偏 = struct.unpack_from("<I", 类型项, i * 8 + 4)[0]
            if 类型ID == _PE资源类型_版本 and (子偏 & 0x80000000):
                版本目 = 资源基 + (子偏 & 0x7FFFFFFF)
                break
        if 版本目 is None:
            return b""
        位 = 版本目
        数据项 = None
        for _层 in range(3):
            子头 = 读(位, 16)
            if len(子头) < 16:
                return b""
            寸 = struct.unpack_from("<H", 子头, 12)[0] + struct.unpack_from("<H", 子头, 14)[0]
            if 寸 <= 0 or 位 + 16 + 寸 * 8 > 大:
                return b""
            首项 = 读(位 + 16, 8)
            if len(首项) < 8:
                return b""
            子偏 = struct.unpack_from("<I", 首项, 4)[0]
            子位 = 资源基 + (子偏 & 0x7FFFFFFF)
            if 子位 == 位 or 子位 >= 大:
                return b""
            位 = 子位
            if not (子偏 & 0x80000000):
                数据项 = 位
                break
        if 数据项 is None:
            return b""
        数据头 = 读(数据项, 8)
        if len(数据头) < 8:
            return b""
        数据RVA = struct.unpack_from("<I", 数据头, 0)[0]
        数据长 = struct.unpack_from("<I", 数据头, 4)[0]
        if not 数据RVA or not 数据长 or 数据长 > _PE版本块上限:
            return b""
        块起 = 换算(数据RVA)
        if 块起 is None:
            return b""
        return 读(块起, min(数据长, _PE版本块上限))
    except (struct.error, IndexError, ValueError, OSError):
        return b""


def _解PE版本(数据):
    """1.17 C1：内存字节版解析入口（守卫与测试可直接喂字节，语义与文件版完全一致）。"""
    if not isinstance(数据, (bytes, bytearray)):
        return ""
    块 = _PE版本块(lambda 偏移, 长: bytes(数据[偏移:偏移 + 长]), len(数据))
    if not 块:
        return ""
    解 = _解PE版本块(块)
    return _标准化版本串(解["串"].get("FileVersion")
                        or 解["串"].get("ProductVersion")
                        or 解["固定"])[:_PE版本串长上限]


def _dllPE版本(路径, 缓存):
    """1.17 C1：读 dll 的 PE 版本资源（FileVersion 优先），取不到返回空串；按绝对路径缓存、只读不加载。

    经 _PE版本块 按需 seek 读取头与版本块（不整体载入文件，单次读量受 _PE版本块上限 约束），
    OSError 与结构异常一律回落空串，绝不因单个 dll 影响整轮扫描，也不改变文本口径优先级。"""
    键 = ("pe", os.path.abspath(str(路径)))
    if 键 in 缓存:
        return 缓存[键]
    值 = ""
    try:
        大 = os.path.getsize(路径)
        if 大 >= 0x40:
            with io.open(路径, "rb") as f:
                块 = _PE版本块(lambda 偏移, 长: (f.seek(偏移), f.read(长))[1], 大)
            if 块:
                解 = _解PE版本块(块)
                值 = _标准化版本串(解["串"].get("FileVersion")
                                   or 解["串"].get("ProductVersion")
                                   or 解["固定"])[:_PE版本串长上限]
    except OSError:
        值 = ""
    缓存[键] = 值
    return 值



def _扫依赖目录(根, 深度上限, 文件上限):
    """1.3 新增：按目录扫描依赖线索（只读）。识别 jar 文件名、*.dist-info/*.egg-info 目录名、
    package.json 的依赖段。dll 版本见 1.17 三级链路（文本口径优先、PE 版本资源兜底）；不读压缩包内部。
    返回 (依赖数组, 统计, 说明)。"""
    依赖 = []
    见 = set()
    统计 = {"jar": 0, "distinfo": 0, "packagejson": 0, "跳过": 0}
    拓展 = {"requirements": 0, "pom": 0, "gomod": 0, "lockfile": 0, "dll": 0, "version": 0}
    版缓存 = {}
    文件数 = 0
    截断 = False

    def 加(名, 版本号):
        if not 名:
            return
        键 = (str(名).lower(), str(版本号))
        if 键 in 见:
            return
        见.add(键)
        依赖.append({"名": str(名).lower(), "版本": str(版本号)})

    def 层数(路):
        return len([x for x in os.path.abspath(路).replace("/", os.sep).split(os.sep) if x])

    根 = os.path.abspath(str(根))
    基本深 = 层数(根)
    for 现目录, 子目录, 文件名们 in os.walk(根):
        if 文件数 > 文件上限:
            截断 = True
            break
        if 层数(现目录) - 基本深 >= 深度上限:
            子目录[:] = []
        else:
            子目录[:] = sorted(子目录)
        for 项 in list(子目录):
            低 = 项.lower()
            if 低.endswith((".dist-info", ".egg-info")):
                统计["distinfo"] += 1
                名版本 = 项[: -len(".dist-info")] if 低.endswith(".dist-info") else 项[: -len(".egg-info")]
                if "-" in 名版本:
                    左, 右 = 名版本.rsplit("-", 1)
                    加(左, 右)
                else:
                    加(名版本, "")
        本目录dll数 = len([x for x in 文件名们 if x.lower().endswith(".dll")])
        for 名 in 文件名们:
            文件数 += 1
            if 文件数 > 文件上限:
                截断 = True
                break
            低 = 名.lower()
            if 低.endswith(".jar"):
                if any(低.endswith(s + ".jar") for s in _跳过jar尾):
                    统计["跳过"] += 1
                    continue
                m = _依赖jar规则.match(名)
                if m and not any(m.group("名").lower().endswith(t) for t in _跳过jar尾):
                    统计["jar"] += 1
                    加(m.group("名"), m.group("版本"))
                else:
                    统计["跳过"] += 1
            elif 低 == "package.json":
                try:
                    with io.open(os.path.join(现目录, 名), "r", encoding="utf-8-sig") as f:
                        包 = json.load(f)
                except (OSError, ValueError):
                    continue
                if not isinstance(包, dict):
                    continue
                统计["packagejson"] += 1
                for 段 in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                    表 = 包.get(段)
                    if isinstance(表, dict):
                        for 名2, 版本2 in 表.items():
                            加(名2, str(版本2).lstrip("^~>=< ="))
            elif 低.endswith(".dll"):
                拓展["dll"] += 1
                # 1.7（C6-3）：先取同名版本文件；取不到再按原目录级退化口径（仅本目录仅 1 个 dll）
                有文本 = _同dll版本文本(现目录, 名, 版缓存)
                if not 有文本 and 本目录dll数 == 1:
                    有文本 = _同目录版本文本(现目录, 版缓存)
                # 1.17（C1）：文本口径仍优先；文本取不到时静态解析该 dll 的 PE 版本资源兜底
                if not 有文本:
                    有文本 = _dllPE版本(os.path.join(现目录, 名), 版缓存)
                # 1.19（C19-1）：三级全空时再读外挂清单 .manifest 的 assemblyIdentity 版本兜底
                if not 有文本:
                    有文本 = _dll清单版本(现目录, 名, 版缓存)
                if 有文本:
                    拓展["version"] += 1
                加(名[: -4], 有文本)
            elif 低.startswith("requirements") and 低.endswith(".txt"):
                拓展["requirements"] += 1
                for 名3, 版本3 in _解析_requirements(_读轻(os.path.join(现目录, 名))):
                    加(名3, 版本3)
            elif 低 == "pom.xml":
                拓展["pom"] += 1
                for 名3, 版本3 in _解析_pom(_读轻(os.path.join(现目录, 名))):
                    加(名3, 版本3)
            elif 低 == "go.mod":
                拓展["gomod"] += 1
                for 名3, 版本3 in _解析_gomod(_读轻(os.path.join(现目录, 名))):
                    加(名3, 版本3)
            elif 低 in _锁文件名:
                拓展["lockfile"] += 1
                文 = _读轻(os.path.join(现目录, 名))
                if 低 in ("package-lock.json", "npm-shrinkwrap.json", "pipfile.lock"):
                    try:
                        包2 = json.loads(文)
                    except ValueError:
                        包2 = None
                    对 = _解析_pipfile锁(包2) if 低 == "pipfile.lock" else _解析_包锁(包2)
                elif 低 == "yarn.lock":
                    对 = _解析_yarn锁(文)
                else:
                    对 = _解析_键值锁(文)
                for 名3, 版本3 in 对:
                    加(名3, 版本3)
    说明 = ("扫描识别 jar 文件名、*.dist-info/*.egg-info 目录名、package.json 依赖段；"
            "不解析 dll 版本、不读压缩包内部，命中结论须以实际依赖声明复核")
    return 依赖, {"jar": 统计["jar"], "distinfo": 统计["distinfo"],
                  "packagejson": 统计["packagejson"], "跳过": 统计["跳过"],
                  "文件数": 文件数, "截断": 截断, "拓展": dict(拓展)}, 说明


def 安全_依赖核查_清单(参数):
    """1.2 新增：一步读应用清单（ZHC-APP-1.0）并核依赖，省去『读清单 + 核依赖』两次调用。
    1.3 增量：清单与路径均缺省时可按 目录 扫描自动取依赖（只读，结果字段与清单模式同构）。"""
    清单 = 参数.get("清单")
    路径 = None
    if 清单 is None:
        路径 = 参数.get("路径")
        if not 路径:
            目录 = 参数.get("目录")
            if not 目录:
                return err("B004", "参数校验失败：需要 清单、路径 或 目录")
            目录, 错误 = _查可写(目录)
            if 错误:
                return 错误
            if not os.path.isdir(目录):
                return err("B004", "参数校验失败：目录不存在（%s）" % 目录)
            深度 = 参数.get("深度")
            if 深度 is None:
                深度 = 3
            try:
                深度 = max(1, min(8, int(深度)))
            except (TypeError, ValueError):
                return err("B004", "参数校验失败：深度 必须是整数")
            上限 = 参数.get("上限")
            if 上限 is None:
                上限 = 20000
            try:
                上限 = max(1, min(200000, int(上限)))
            except (TypeError, ValueError):
                return err("B004", "参数校验失败：上限 必须是整数")
            依赖, 计, 扫描说明 = _扫依赖目录(目录, 深度, 上限)
            命中, 未知 = _比对依赖(依赖)
            if 命中 is None:
                return err("B004", "参数校验失败：扫描出的依赖元素非法")
            return ok({"清单口径": "", "应用": None, "版本": None,
                       "文件数": 计["文件数"], "依赖数": len(依赖),
                       "命中": 命中, "规则外依赖": 未知,
                       "结论": _结论(命中, 未知),
                       "规则说明": _规则说明(),
                       "清单路径": "",
                       "依赖清单": ["%s@%s" % (d["名"], d["版本"]) if d["版本"] else d["名"] for d in 依赖],
                       "扫描": {"根目录": 目录, "深度": 深度, "文件数": 计["文件数"],
                                "截断": 计["截断"],
                                "来源计数": {"jar": 计["jar"], "distinfo": 计["distinfo"],
                                             "packagejson": 计["packagejson"], "跳过": 计["跳过"]},
                                "拓展来源计数": dict(计.get("拓展") or {}),
                                "说明": 扫描说明,
                                "拓展说明": _拓展扫描说明}})
        文本, 错误 = _读文本(路径)
        if 错误:
            return 错误
        try:
            清单 = json.loads(文本)
        except ValueError as e:
            return err("B004", "参数校验失败：清单不是合法 JSON（%s）" % e)
    if not isinstance(清单, dict):
        return err("B004", "参数校验失败：清单 必须是对象")
    依赖 = 清单.get("依赖")
    if 依赖 is None:
        依赖 = []
    if not isinstance(依赖, list):
        return err("B004", "参数校验失败：清单内 依赖 必须是数组")
    命中, 未知 = _比对依赖(依赖)
    if 命中 is None:
        return err("B004", "参数校验失败：依赖元素须为含 名 的对象或『名@版本』字符串")
    文件们 = 清单.get("文件")
    结果 = {"清单口径": str(清单.get("口径") or ""),
            "应用": 清单.get("名称"), "版本": 清单.get("版本"),
            "文件数": len(文件们) if isinstance(文件们, list) else 0,
            "依赖数": len(依赖), "命中": 命中, "规则外依赖": 未知,
            "结论": _结论(命中, 未知),
            "规则说明": _规则说明(),
            "清单路径": os.path.abspath(路径) if 路径 else ""}
    return ok(结果)


# ================= 二、交互式网站开发支持 =================

def _转义(s):
    if s is None:
        return ""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


_样式 = """
:root{--fg:#1b1f24;--bg:#ffffff;--line:#e3e6ea;--head:#f5f7fa;--accent:#2b6cb0}
*{box-sizing:border-box}
body{margin:0;padding:24px;font:15px/1.6 "Microsoft YaHei",system-ui,sans-serif;color:var(--fg);background:var(--bg)}
h1{font-size:20px;margin:0 0 16px}
.bar{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
input[type=search]{padding:7px 10px;border:1px solid var(--line);border-radius:6px;min-width:220px;font:inherit}
button{padding:7px 12px;border:1px solid var(--line);background:var(--head);border-radius:6px;cursor:pointer;font:inherit}
button:hover{border-color:var(--accent);color:var(--accent)}
button:disabled{opacity:.45;cursor:not-allowed}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left}
th{background:var(--head);cursor:pointer;user-select:none;white-space:nowrap}
th:hover{color:var(--accent)}
tbody tr:hover{background:#fafbfc}
.meta{color:#6b7280;font-size:13px}
@media (max-width:640px){body{padding:12px}th,td{padding:6px}}
""".strip()

_脚本 = """
(function(){
  var rows=[], view=[], page=1, sortKey=-1, sortAsc=true;
  var tbody=document.getElementById('tbody'), q=document.getElementById('q');
  var info=document.getElementById('info'), prev=document.getElementById('prev'),
      next=document.getElementById('next'), size=parseInt(document.getElementById('psize').value,10);
  function render(){
    var frag=document.createDocumentFragment(), s=(page-1)*size, e=Math.min(s+size,view.length);
    for(var i=s;i<e;i++){
      var tr=document.createElement('tr');
      for(var j=0;j<rows[0].length;j++){
        var td=document.createElement('td');
        td.textContent=(view[i][j]===null||view[i][j]===undefined)?'':String(view[i][j]);
        tr.appendChild(td);
      }
      frag.appendChild(tr);
    }
    tbody.innerHTML=''; tbody.appendChild(frag);
    info.textContent='共 '+view.length+' 行 · 第 '+page+' / '+Math.max(1,Math.ceil(view.length/size))+' 页';
    prev.disabled=(page<=1); next.disabled=(e>=view.length);
  }
  function filter(){
    var k=(q.value||'').toLowerCase();
    view=k?rows.filter(function(r){return r.join(' ').toLowerCase().indexOf(k)>=0;}):rows.slice();
    page=1; render();
  }
  q.addEventListener('input', filter);
  prev.addEventListener('click', function(){ if(page>1){page--;render();} });
  next.addEventListener('click', function(){ if(page*size<view.length){page++;render();} });
  Array.prototype.forEach.call(document.querySelectorAll('th[data-col]'), function(th){
    th.addEventListener('click', function(){
      var c=parseInt(th.getAttribute('data-col'),10);
      if(sortKey===c){ sortAsc=!sortAsc; } else { sortKey=c; sortAsc=true; }
      var dir=sortAsc?1:-1;
      view.sort(function(a,b){
        var x=a[c], y=b[c], nx=parseFloat(x), ny=parseFloat(y);
        if(!isNaN(nx)&&!isNaN(ny)) return (nx-ny)*dir;
        return String(x).localeCompare(String(y),'zh')*dir;
      });
      page=1; render();
    });
  });
  rows=window.__ZHC_ROWS__||[]; view=rows.slice(); render();
})();
""".strip()

_脚本_类型 = """
(function(){
  var rows=[], view=[], page=1, sortKey=-1, sortAsc=true;
  var tbody=document.getElementById('tbody'), q=document.getElementById('q');
  var info=document.getElementById('info'), prev=document.getElementById('prev'),
      next=document.getElementById('next'), size=parseInt(document.getElementById('psize').value,10);
  function render(){
    var frag=document.createDocumentFragment(), s=(page-1)*size, e=Math.min(s+size,view.length);
    for(var i=s;i<e;i++){
      var tr=document.createElement('tr');
      for(var j=0;j<rows[0].length;j++){
        var td=document.createElement('td');
        td.textContent=(view[i][j]===null||view[i][j]===undefined)?'':String(view[i][j]);
        tr.appendChild(td);
      }
      frag.appendChild(tr);
    }
    tbody.innerHTML=''; tbody.appendChild(frag);
    info.textContent='共 '+view.length+' 行 · 第 '+page+' / '+Math.max(1,Math.ceil(view.length/size))+' 页';
    prev.disabled=(page<=1); next.disabled=(e>=view.length);
  }
  function filter(){
    var k=(q.value||'').toLowerCase();
    view=k?rows.filter(function(r){return r.join(' ').toLowerCase().indexOf(k)>=0;}):rows.slice();
    page=1; render();
  }
  q.addEventListener('input', filter);
  prev.addEventListener('click', function(){ if(page>1){page--;render();} });
  next.addEventListener('click', function(){ if(page*size<view.length){page++;render();} });
  Array.prototype.forEach.call(document.querySelectorAll('th[data-col]'), function(th){
    th.addEventListener('click', function(){
      var c=parseInt(th.getAttribute('data-col'),10);
      var t=th.getAttribute('data-type')||'auto';
      if(sortKey===c){ sortAsc=!sortAsc; } else { sortKey=c; sortAsc=true; }
      var dir=sortAsc?1:-1;
      view.sort(function(a,b){
        var x=a[c], y=b[c];
        if(t==='num'){
          var nx=parseFloat(x), ny=parseFloat(y), bx=isNaN(nx), by=isNaN(ny);
          if(bx&&by) return 0;
          if(bx) return 1;
          if(by) return -1;
          return (nx-ny)*dir;
        }
        if(t==='date'){
          var dx=Date.parse(x), dy=Date.parse(y), ex=isNaN(dx), ey=isNaN(dy);
          if(ex&&ey) return String(x).localeCompare(String(y),'zh')*dir;
          if(ex) return 1;
          if(ey) return -1;
          return (dx-dy)*dir;
        }
        return String(x).localeCompare(String(y),'zh')*dir;
      });
      page=1; render();
    });
  });
  rows=window.__ZHC_ROWS__||[]; view=rows.slice(); render();
})();
""".strip()

# 列类型（1.2 新增可选参数）：中文取值 → 内部短码
_列类型映射 = {"数值": "num", "日期": "date", "文本": "txt", "自动": "auto"}
_日期形态 = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")


def _是数值(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):
        try:
            float(v.strip())
            return True
        except ValueError:
            return False
    return False


def _推断列类型(行, i):
    值们 = []
    for r in 行:
        v = r[i]
        if v is None:
            continue
        if isinstance(v, str) and not v.strip():
            continue
        值们.append(v)
    if not 值们:
        return "txt"
    if all(_是数值(v) for v in 值们):
        return "num"
    if all(_日期形态.match(str(v).strip()) for v in 值们):
        return "date"
    return "txt"


def _解析列类型(取值, 列名, 行):
    """把 列类型 参数解析为与列等长的短码数组。返回 (短码数组, 错误)。
    数组形态按列位；对象形态按列名覆盖，未覆盖列按 自动 推断。"""
    if isinstance(取值, list):
        if len(取值) != len(列名):
            return None, err("B004", "参数校验失败：列类型 数组长度应等于列数 %d" % len(列名))
        原表 = 取值
    elif isinstance(取值, dict):
        未知列 = [k for k in 取值 if k not in 列名]
        if 未知列:
            return None, err("B004", "参数校验失败：列类型 含未知列名 %s" % "、".join(未知列))
        原表 = [取值.get(c, "自动") for c in 列名]
    else:
        return None, err("B004", "参数校验失败：列类型 必须是数组或对象")
    出 = []
    for i, v in enumerate(原表):
        if not isinstance(v, str) or v not in _列类型映射:
            return None, err("B004", "参数校验失败：列类型 取值只能是 %s" % "、".join(_列类型映射))
        码值 = _列类型映射[v]
        if 码值 == "auto":
            码值 = _推断列类型(行, i) if 行 else "txt"
        出.append(码值)
    return 出, None


_样式_冻结 = "thead th{position:sticky;top:0;z-index:2}"


def _解析列宽(取值, 列名):
    """1.3 新增：把 列宽 参数解析为与列等长的 CSS 宽度串（空串=该列不设宽）。返回 (数组, 错误)。
    接受正数（按 px）、『数字px』、『数字%』、auto、空；不支持 calc/fit-content 等表达式。"""
    def 规范(v):
        if v is None:
            return ""
        if isinstance(v, bool):
            return None
        if isinstance(v, (int, float)):
            return ("%gpx" % float(v)) if float(v) > 0 else None
        if isinstance(v, str):
            串 = v.strip().lower()
            if 串 in ("", "auto"):
                return ""
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(px|%)", 串)
            if not m or float(m.group(1)) <= 0:
                return None
            return m.group(1) + m.group(2)
        return None

    if isinstance(取值, list):
        if len(取值) != len(列名):
            return None, err("B004", "参数校验失败：列宽 数组长度应等于列数 %d" % len(列名))
        原表 = 取值
    elif isinstance(取值, dict):
        未知列 = [k for k in 取值 if k not in 列名]
        if 未知列:
            return None, err("B004", "参数校验失败：列宽 含未知列名 %s" % "、".join(未知列))
        原表 = [取值.get(c) for c in 列名]
    else:
        return None, err("B004", "参数校验失败：列宽 必须是数组或对象")
    出 = []
    for v in 原表:
        码值 = 规范(v)
        if 码值 is None:
            return None, err("B004", "参数校验失败：列宽 取值只能是正数、数字px、数字%、auto 或空")
        出.append(码值)
    return 出, None


def 页面_导出交互(参数):
    表, 错误 = _取表(参数)
    if 错误:
        return 错误
    列名, 行 = 表
    if not 行:
        return err("B004", "参数校验失败：表 无数据行，拒绝生成空页")
    标题 = str(参数.get("标题") or "ZHC 交互数据页")
    交互 = 参数.get("交互") or {}
    if not isinstance(交互, dict):
        return err("B004", "参数校验失败：交互 必须是对象")
    页大小 = 交互.get("页大小")
    if 页大小 is None:
        页大小 = 20
    try:
        页大小 = max(1, min(200, int(页大小)))
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：页大小 必须是整数")
    类型们 = None
    if 参数.get("列类型") is not None:
        类型们, 类型错误 = _解析列类型(参数.get("列类型"), 列名, 行)
        if 类型错误:
            return 类型错误
    宽度们 = None
    if 参数.get("列宽") is not None:
        宽度们, 宽错 = _解析列宽(参数.get("列宽"), 列名)
        if 宽错:
            return 宽错
    冻结 = 参数.get("冻结首行")
    if 冻结 is None:
        冻结 = False
    if not isinstance(冻结, bool):
        return err("B004", "参数校验失败：冻结首行 必须是布尔")
    列组 = ""
    if 宽度们 is not None:
        列组 = "<colgroup>%s</colgroup>\n" % "".join(
            ('<col style="width:%s">' % w) if w else "<col>" for w in 宽度们)
    样式 = _样式 + ("\n" + _样式_冻结 if 冻结 else "")
    if 类型们 is None:
        头 = "".join('<th data-col="%d" title="点击排序">%s</th>' % (i, _转义(c))
                     for i, c in enumerate(列名))
        脚本 = _脚本
    else:
        头 = "".join('<th data-col="%d" data-type="%s" title="点击排序">%s</th>'
                     % (i, 类型们[i], _转义(c)) for i, c in enumerate(列名))
        脚本 = _脚本_类型
    体 = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _转义(v) for v in r) for r in 行)
    数据 = json.dumps(行, ensure_ascii=False)
    数据 = 数据.replace("</", "<\\/")
    文档 = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
        "<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n<h1>%s</h1>\n"
        "<div class=\"bar\">\n<input id=\"q\" type=\"search\" placeholder=\"搜索…\">\n"
        "<select id=\"psize\" hidden><option>%d</option></select>\n"
        "<button id=\"prev\">上一页</button><button id=\"next\">下一页</button>\n"
        "<span class=\"meta\" id=\"info\"></span>\n</div>\n"
        "<table>\n%s<thead><tr>%s</tr></thead>\n<tbody id=\"tbody\"><noscript>%s</noscript></tbody>\n"
        "</table>\n<script>window.__ZHC_ROWS__=%s;</script>\n<script>%s</script>\n</body>\n</html>\n"
    ) % (_转义(标题), 样式, _转义(标题), 页大小, 列组, 头, 体, 数据, 脚本)
    结果 = {"标题": 标题, "行数": len(行), "列数": len(列名), "页大小": 页大小,
            "字节": len(文档.encode("utf-8")), "外部依赖": 0,
            "交互": ["搜索过滤", "表头排序", "分页"]}
    if 类型们 is not None:
        结果["列类型"] = 类型们
    if 宽度们 is not None:
        结果["列宽"] = 宽度们
        结果["交互"].append("列宽")
    if 冻结:
        结果["冻结首行"] = True
        结果["交互"].append("冻结首行")
    路径 = 参数.get("路径")
    if 路径:
        目标, 错误2 = _取路径(参数, ".html")
        if 错误2:
            return 错误2
        错误3 = _写文本(目标, 文档)
        if 错误3:
            return 错误3
        结果["路径"] = 目标
    else:
        结果["文档"] = 文档
    return ok(结果)


# ================= 三、企业办公开发支持 =================

_聚合方式 = ("计数", "合计", "均值", "最大", "最小")


def 办公_报表汇总(参数):
    表, 错误 = _取表(参数)
    if 错误:
        return 错误
    列名, 行 = 表
    分组列 = 参数.get("分组列")
    if 分组列 not in 列名:
        return err("B004", "参数校验失败：分组列 必须是表中已有列名")
    聚合 = 参数.get("聚合")
    if not isinstance(聚合, list) or not 聚合:
        return err("B004", "参数校验失败：缺少 聚合 数组")
    for a in 聚合:
        if not isinstance(a, dict) or a.get("列") not in 列名:
            return err("B004", "参数校验失败：聚合项 列 必须是表中已有列名")
        if a.get("方式") not in _聚合方式:
            return err("B004", "参数校验失败：聚合方式只能是 %s" % "、".join(_聚合方式))
    gi = 列名.index(分组列)
    桶 = {}
    顺序 = []
    for r in 行:
        键 = "" if r[gi] is None else str(r[gi])
        if 键 not in 桶:
            桶[键] = []
            顺序.append(键)
        桶[键].append(r)
    列出 = [{"名": 分组列, "类型": "文本"}] + [{"名": "%s_%s" % (a["列"], a["方式"]), "类型": "实数"} for a in 聚合]
    行出 = []
    for 键 in 顺序:
        组 = 桶[键]
        出 = [键]
        for a in 聚合:
            ci = 列名.index(a["列"])
            数们 = [x for x in (_数(r[ci]) for r in 组) if x is not None]
            if a["方式"] == "计数":
                出.append(len(组))
            elif not 数们:
                出.append(None)
            elif a["方式"] == "合计":
                出.append(_json_safe(round(sum(数们), 4)))
            elif a["方式"] == "均值":
                出.append(_json_safe(round(sum(数们) / len(数们), 4)))
            elif a["方式"] == "最大":
                出.append(_json_safe(max(数们)))
            else:
                出.append(_json_safe(min(数们)))
        行出.append(出)
    结果 = {"表": {"列": 列出, "行": 行出}, "分组数": len(行出), "源行数": len(行)}
    路径 = 参数.get("路径")
    if 路径:
        目标, 错误2 = _取路径(参数, ".csv")
        if 错误2:
            return 错误2
        线 = [",".join('"%s"' % str(c["名"]).replace('"', '""') for c in 列出)]
        for r in 行出:
            线.append(",".join('"%s"' % ("" if v is None else str(v)).replace('"', '""') for v in r))
        错误3 = _写文本(目标, "\n".join(线) + "\n")
        if 错误3:
            return 错误3
        结果["路径"] = 目标
    return ok(结果)


# ================= 四、应用开发支持 =================

def _摘要(路径):
    h = hashlib.sha256()
    with open(路径, "rb") as f:
        for 块 in iter(lambda: f.read(65536), b""):
            h.update(块)
    return h.hexdigest().upper()


def 应用_清单生成(参数):
    名称 = str(参数.get("名称") or "").strip()
    版本号 = str(参数.get("版本") or "").strip()
    if not 名称:
        return err("B004", "参数校验失败：缺少 名称")
    if not re.fullmatch(r"\d+\.\d+\.\d+", 版本号):
        return err("B004", "参数校验失败：版本 必须是 主.次.修订 三段数字")
    文件们 = 参数.get("文件")
    if not isinstance(文件们, list) or not 文件们:
        return err("B004", "参数校验失败：缺少 文件 数组")
    条目 = []
    总字节 = 0
    for p in 文件们:
        路径, 错误 = _查可写(p)
        if 错误:
            return 错误
        if not os.path.isfile(路径):
            return err("B004", "参数校验失败：文件不存在（%s）" % 路径)
        字节 = os.path.getsize(路径)
        总字节 += 字节
        条目.append({"路径": 路径, "字节": 字节, "摘要": _摘要(路径)})
    依赖 = 参数.get("依赖") or []
    if not isinstance(依赖, list):
        return err("B004", "参数校验失败：依赖 必须是数组")
    清单 = {"口径": "ZHC-APP-1.0", "名称": 名称, "版本": 版本号,
            "入口": str(参数.get("入口") or ""), "文件": 条目, "依赖": 依赖,
            "总字节": 总字节, "文件数": len(条目),
            "第三方依赖数": len(依赖), "算法": "sha256",
            "生成时刻": time.strftime("%Y-%m-%d %H:%M:%S")}
    结果 = dict(清单)
    路径 = 参数.get("路径")
    if 路径:
        目标, 错误2 = _取路径(参数, ".json")
        if 错误2:
            return 错误2
        错误3 = _写文本(目标, json.dumps(清单, ensure_ascii=False, indent=2) + "\n")
        if 错误3:
            return 错误3
        结果["路径"] = 目标
    return ok(结果)


def 应用_打包核查(参数):
    清单 = 参数.get("清单")
    if not isinstance(清单, dict):
        路径 = 参数.get("路径")
        if not 路径:
            return err("B004", "参数校验失败：需要 清单 或 路径")
        文本, 错误 = _读文本(路径)
        if 错误:
            return 错误
        try:
            清单 = json.loads(文本)
        except ValueError as e:
            return err("B004", "参数校验失败：清单不是合法 JSON（%s）" % e)
    上限 = 参数.get("单文件上限字节") or 64 * 1024 * 1024
    检查 = []
    版本号 = str(清单.get("版本") or "")
    检查.append({"项": "版本三段式", "通过": bool(re.fullmatch(r"\d+\.\d+\.\d+", 版本号))})
    文件们 = 清单.get("文件") or []
    检查.append({"项": "文件非空", "通过": isinstance(文件们, list) and len(文件们) > 0})
    检查.append({"项": "入口已声明", "通过": bool(str(清单.get("入口") or "").strip())})
    超限 = [f.get("路径") for f in 文件们 if isinstance(f, dict) and int(f.get("字节") or 0) > 上限]
    检查.append({"项": "单文件不超限", "通过": not 超限})
    有摘要 = all(isinstance(f, dict) and re.fullmatch(r"[0-9A-F]{64}", str(f.get("摘要") or "")) for f in 文件们) if 文件们 else False
    检查.append({"项": "摘要齐备", "通过": 有摘要})
    检查.append({"项": "已签名", "通过": bool(清单.get("签名"))})
    检查.append({"项": "零第三方依赖", "通过": int(清单.get("第三方依赖数") or 0) == 0})
    未通过 = [c["项"] for c in 检查 if not c["通过"]]
    结论 = "通过" if not 未通过 else ("失败" if len(未通过) >= 2 else "告警")
    return ok({"检查": 检查, "未通过": 未通过, "结论": 结论, "超限文件": 超限,
               "检查项数": len(检查)})


def _是文本(路径):
    """严格文本探测：头部 4 KiB 可 utf-8 严格解码，且不含除 \t\n\r\f\v 外的控制字节。
    空文件按文本处理（由调用方另判零字节）。"""
    try:
        with open(路径, "rb") as f:
            样本 = f.read(4096)
    except OSError:
        return False
    if not 样本:
        return True
    try:
        样本.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return not any(b < 0x20 and b not in (9, 10, 11, 12, 13) for b in 样本)


def 应用_运行自检(参数):
    入口 = 参数.get("入口")
    if not 入口:
        return err("B004", "参数校验失败：缺少 入口")
    路径, 错误 = _查可写(入口)
    if 错误:
        return 错误
    存在 = os.path.isfile(路径)
    结果 = {"入口": 路径, "存在": 存在}
    if not 存在:
        结果.update({"结论": "失败", "原因": "入口文件不存在"})
        return ok(结果)
    字节 = os.path.getsize(路径)
    结果["字节"] = 字节
    try:
        with open(路径, "rb") as f:
            头 = f.read(4)
    except OSError as e:
        return err("B005", "读盘失败：%s" % e)
    if 头[:2] == b"MZ":
        形态 = "Windows 可执行"
    elif 头[:4] == b"\x00asm":
        形态 = "WebAssembly 模块"
    elif 头[:2] == b"#!":
        形态 = "脚本"
    elif _是文本(路径):
        形态 = "文本源码"
    else:
        形态 = "未知"
    空 = 字节 == 0
    结果.update({"形态": 形态, "空文件": 空,
                 "结论": "失败" if 空 else "通过",
                 "原因": "零字节" if 空 else ""})
    return ok(结果)


# ================= 五、PE 重打包比对（1.2 新增） =================

_扫描上限缺省 = 32 * 1024 * 1024
_asar标记 = b"app.asar"


def _定位asar头(路径, 上限):
    """1.3 新增：在文件前部定位 asar 头 JSON（含 files 键），只解析头不碰数据区。
    返回 (头 dict 或 None, 起始偏移或 None, 说明)。"""
    try:
        with open(路径, "rb") as f:
            前 = f.read(max(0, min(上限, 4 * 1024 * 1024)))
    except OSError as e:
        return None, None, "读取失败（%s）" % e
    解码 = json.JSONDecoder()
    for 位 in range(0, min(len(前), 4096)):
        if 前[位:位 + 1] != b"{":
            continue
        try:
            文 = 前[位:].decode("utf-8", "strict")
        except UnicodeDecodeError:
            break
        try:
            头, 用 = 解码.raw_decode(文)
        except ValueError:
            continue
        if isinstance(头, dict) and isinstance(头.get("files"), dict):
            return 头, 位, ""
    return None, None, "未在前 %d 字节内定位到含 files 的 asar 头 JSON（可能非 asar 或头被加密）" % len(前)


def _列asar文件(节点, 前缀, 出):
    for 名, v in (节点.get("files") or {}).items():
        if not isinstance(v, dict):
            continue
        路 = str(名) if not 前缀 else 前缀 + "/" + str(名)
        if isinstance(v.get("files"), dict):
            _列asar文件(v, 路, 出)
        else:
            整合 = v.get("integrity")
            哈希 = ""
            if isinstance(整合, dict):
                哈希 = str(整合.get("hash") or "")
            elif isinstance(整合, str):
                哈希 = 整合
            出[路] = {"字节": v.get("size"), "解包": bool(v.get("unpacked")), "完整性": 哈希}
    return 出


def _读asar清单(路径, 上限):
    """1.3 新增：解析 asar 头得文件表 {相对路径: {字节,解包,完整性}}。返回 (表 或 None, 头偏移, 说明)。"""
    头, 位, 说明 = _定位asar头(路径, 上限)
    if 头 is None:
        return None, 位, 说明
    try:
        出 = _列asar文件(头, "", {})
    except (AttributeError, TypeError, ValueError) as e:
        return None, 位, "asar 头结构异常（%s）" % e
    return 出, 位, ""


def _解析PE(路径, 字节):
    """纯标准库解析 PE 头与安全目录（WIN_CERTIFICATE 链）。只读结构，不校验证书链。"""
    出 = {"是PE": False, "PE头偏移": 0, "机器码": "", "可选头魔数": "",
          "有安全目录": False, "证书表偏移": 0, "证书表字节": 0,
          "证书条目数": 0, "证书条目": [], "证书异常": ""}
    if 字节 < 64:
        return 出
    try:
        with open(路径, "rb") as f:
            头 = f.read(64)
            if len(头) < 64 or 头[:2] != b"MZ":
                return 出
            偏移 = struct.unpack_from("<I", 头, 0x3C)[0]
            if 偏移 < 64 or 偏移 + 24 + 2 > 字节:
                return 出
            f.seek(偏移)
            段 = f.read(24)
            if len(段) < 24 or 段[:4] != b"PE\0\0":
                return 出
            机器码 = struct.unpack_from("<H", 段, 4)[0]
            可选头偏移 = 偏移 + 24
            f.seek(可选头偏移)
            魔数段 = f.read(2)
            if len(魔数段) < 2:
                return 出
            魔数 = struct.unpack_from("<H", 魔数段, 0)[0]
            if 魔数 == 0x10B:
                名称, 目录偏移 = "PE32", 可选头偏移 + 96
            elif 魔数 == 0x20B:
                名称, 目录偏移 = "PE32+", 可选头偏移 + 112
            else:
                return 出
            出.update({"是PE": True, "PE头偏移": 偏移,
                       "机器码": "0x%04x" % 机器码, "可选头魔数": 名称})
            if 目录偏移 + 5 * 8 > 字节:
                return 出
            f.seek(目录偏移 + 4 * 8)
            项 = f.read(8)
            if len(项) < 8:
                return 出
            证书偏移, 证书字节 = struct.unpack_from("<II", 项, 0)
            if 证书偏移 == 0 or 证书字节 == 0:
                return 出
            出.update({"有安全目录": True, "证书表偏移": 证书偏移, "证书表字节": 证书字节})
            if 证书偏移 + 证书字节 > 字节:
                出["证书异常"] = "证书表越界（偏移+长度超出文件）"
                return 出
            位置 = 证书偏移
            止 = 证书偏移 + 证书字节
            条目 = []
            while 位置 + 8 <= 止 and len(条目) < 64:
                f.seek(位置)
                头8 = f.read(8)
                if len(头8) < 8:
                    break
                长, 修订, 类型 = struct.unpack_from("<IHH", 头8, 0)
                if 长 < 8:
                    出["证书异常"] = "证书条目长度非法（%d）" % 长
                    break
                条目.append({"偏移": 位置, "长度": 长,
                             "修订版本": "0x%04x" % 修订, "类型": "0x%04x" % 类型})
                位置 += (长 + 7) // 8 * 8
            出["证书条目"] = 条目
            出["证书条目数"] = len(条目)
    except (OSError, struct.error) as e:
        出["证书异常"] = "解析中断（%s）" % e
    return 出


def _扫asar(路径, 上限):
    已读 = 0
    try:
        with open(路径, "rb") as f:
            while 已读 < 上限:
                块 = f.read(min(1 << 20, 上限 - 已读))
                if not 块:
                    break
                位 = 块.find(_asar标记)
                if 位 >= 0:
                    return {"扫描字节": 已读 + 位 + len(_asar标记), "命中": True,
                            "首次偏移": 已读 + 位}
                已读 += len(块)
    except OSError as e:
        return {"扫描字节": 已读, "命中": False, "首次偏移": None, "异常": str(e)}
    return {"扫描字节": 已读, "命中": False, "首次偏移": None}


def 应用_重打包比对(参数):
    """1.2 新增：暴露重打包后签名失效——给出 PE 安全目录结构 + 与基线摘要的字节差异判定。
    边界：只解析结构，不校验证书链与时间戳，不构成签名有效性结论。"""
    路径 = 参数.get("路径")
    if not 路径:
        return err("B004", "参数校验失败：缺少 路径")
    路径, 错误 = _查可写(路径)
    if 错误:
        return 错误
    if not os.path.isfile(路径):
        return err("B004", "参数校验失败：文件不存在（%s）" % 路径)
    基线摘要 = 参数.get("基线摘要")
    if 基线摘要 is not None:
        基线摘要 = str(基线摘要).strip().upper()
        if not re.fullmatch(r"[0-9A-F]{64}", 基线摘要):
            return err("B004", "参数校验失败：基线摘要 必须是 64 位十六进制")
    扫描上限 = 参数.get("扫描上限字节")
    if 扫描上限 is None:
        扫描上限 = _扫描上限缺省
    try:
        扫描上限 = max(0, min(512 * 1024 * 1024, int(扫描上限)))
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：扫描上限字节 必须是整数")
    字节 = os.path.getsize(路径)
    摘要 = _摘要(路径)
    结果 = {"文件": 路径, "字节": 字节, "摘要": 摘要}
    结果.update(_解析PE(路径, 字节))
    结果["asar线索"] = _扫asar(路径, 扫描上限)
    当前asar, 当前位, 当前说明 = _读asar清单(路径, 扫描上限)
    结果["asar"] = {"已解析": 当前asar is not None,
                    "头偏移": 当前位 if 当前位 is not None else -1,
                    "文件数": len(当前asar) if 当前asar else 0,
                    "说明": 当前说明 or "已解析 asar 头 files 树"}
    差异上限 = 参数.get("差异上限")
    if 差异上限 is None:
        差异上限 = 50
    try:
        差异上限 = max(1, min(500, int(差异上限)))
    except (TypeError, ValueError):
        return err("B004", "参数校验失败：差异上限 必须是整数")
    基线asar = 参数.get("基线asar")
    if 基线asar is not None:
        基线asar = str(基线asar).strip()
        if not 基线asar:
            return err("B004", "参数校验失败：基线asar 不能为空串")
        基线asar, 错误2 = _查可写(基线asar)
        if 错误2:
            return 错误2
        if not os.path.isfile(基线asar):
            return err("B004", "参数校验失败：基线asar 文件不存在（%s）" % 基线asar)
        基线表, 基线位, 基线说明 = _读asar清单(基线asar, 扫描上限)
        if 基线表 is None:
            结果["asar差异"] = {"可判定": False, "基线asar": 基线asar,
                                "原因": "基线 asar 头无法解析：%s" % 基线说明}
        elif 当前asar is None:
            结果["asar差异"] = {"可判定": False, "基线asar": 基线asar,
                                "原因": "当前文件 asar 头无法解析：%s" % 当前说明}
        else:
            新增 = sorted(set(当前asar) - set(基线表))
            缺失 = sorted(set(基线表) - set(当前asar))
            变化 = []
            for 路 in sorted(set(当前asar) & set(基线表)):
                甲, 乙 = 当前asar[路], 基线表[路]
                异 = (甲["字节"] != 乙["字节"]) or (甲["完整性"] != 乙["完整性"]) or (甲["解包"] != 乙["解包"])
                if 异:
                    变化.append({"路径": 路, "基线字节": 乙["字节"], "当前字节": 甲["字节"],
                                 "基线完整性": 乙["完整性"][:16], "当前完整性": 甲["完整性"][:16],
                                 "解包变化": 甲["解包"] != 乙["解包"]})
            结果["asar差异"] = {"可判定": True, "基线asar": 基线asar,
                                "基线文件数": len(基线表), "当前文件数": len(当前asar),
                                "新增": 新增[:差异上限], "缺失": 缺失[:差异上限], "变化": 变化[:差异上限],
                                "新增数": len(新增), "缺失数": len(缺失), "变化数": len(变化),
                                "相同数": len(set(当前asar) & set(基线表)) - len(变化),
                                "截断": len(新增) > 差异上限 or len(缺失) > 差异上限 or len(变化) > 差异上限,
                                "说明": "按 asar 头 files 树比对路径、字节、完整性哈希与解包标记，不读数据区内容，不构成完整性结论"}
    一致 = (基线摘要 == 摘要) if 基线摘要 else None
    结果["基线比对"] = {"提供": bool(基线摘要), "基线摘要": 基线摘要 or "", "一致": 一致}
    if not 结果["是PE"]:
        结论 = "非PE"
    elif 基线摘要 and not 一致:
        结论 = "重打包已改变字节（%s）" % ("原签名失效" if 结果["有安全目录"] else "原未签名")
    elif 结果["有安全目录"]:
        结论 = "签名目录在（仅结构，未校验证书链）"
    else:
        结论 = "未签名"
    结果["结论"] = 结论
    结果["证书说明"] = ("只解析 PE 安全目录结构（WIN_CERTIFICATE 链），未校验证书链与时间戳，"
                        "不构成签名有效性结论")
    return ok(结果)


# ---------------- 1.8 C3：规则表只读自检（对外暴露 _规则表状态） ----------------
def 安全_规则表自检(参数):
    """只读暴露规则表加载态，不重载、不写盘、不改任何全局。参数一律忽略。
    结果字段：来源、条数、内建条数、与内建一致、缺建议条数、路径、文件字节、指纹、原因、建议齐全、
    数据件口径、口径匹配（1.12 C10 三态：true=一致 / false=已采纳但不一致 / null=未采纳无法判定）、
    元条数、元齐全条数、元未知字段数（1.18 C18-1：尾追加三键，既有字段语义与键序不动）。"""
    del 参数
    表 = list(_漏洞规则)
    逐 = {r[0]: r for r in 表}
    内建逐 = {r[0]: r for r in _漏洞规则内建}
    同名 = set(逐) == set(内建逐)
    一致 = 同名 and all(
        逐[k][1] == 内建逐[k][1] and 逐[k][2] == 内建逐[k][2] and tuple(逐[k][3:]) == tuple(内建逐[k][3:])
        for k in 内建逐
    )
    缺 = _规则表状态.get("缺建议条数", 0)
    return ok({"来源": _规则表状态.get("来源"), "条数": len(表),
               "内建条数": len(_漏洞规则内建), "与内建一致": bool(一致),
               "缺建议条数": 缺, "路径": _规则表状态.get("路径", _规则表路径),
               "文件字节": _规则表状态.get("文件字节", 0),
               "指纹": _规则表状态.get("指纹", ""),
               "原因": _规则表状态.get("原因", ""),
               "数据件口径": _规则表状态.get("数据件口径", ""),
               "口径匹配": _规则表状态.get("口径匹配"),
               "建议齐全": 缺 == 0,
               "元条数": _规则表状态.get("元条数", 0),
               "元齐全条数": _规则表状态.get("元齐全条数", 0),
               "元未知字段数": _规则表状态.get("元未知字段数", 0)})


# ================= 六、扩展自述 =================
def 扩展_版本(参数):
    return ok({"口径": 口径, "实现": "python", "协议": 协议版本,
               "Python": sys.version.split()[0], "第三方依赖": 0,
               "方法": sorted({"%s.%s" % (m, f) for (m, f) in 方法表}),
               "主桥改动": "无（并列扩展件）"})


方法表 = {
    ("安全", "口令评估"): 安全_口令评估,
    ("安全", "口令散列"): 安全_口令散列,
    ("安全", "口令核验"): 安全_口令核验,
    ("安全", "日志审计"): 安全_日志审计,
    ("安全", "配置基线"): 安全_配置基线,
    ("安全", "依赖核查"): 安全_依赖核查,
    ("安全", "依赖核查_清单"): 安全_依赖核查_清单,
    ("安全", "规则表自检"): 安全_规则表自检,
    ("页面", "导出交互"): 页面_导出交互,
    ("办公", "报表汇总"): 办公_报表汇总,
    ("应用", "清单生成"): 应用_清单生成,
    ("应用", "打包核查"): 应用_打包核查,
    ("应用", "运行自检"): 应用_运行自检,
    ("应用", "重打包比对"): 应用_重打包比对,
    ("扩展", "版本"): 扩展_版本,
}


def 处理(请求):
    if not isinstance(请求, dict):
        return err("B002", "报文非法：请求必须是 JSON 对象")
    if str(请求.get("版本") or "") != 协议版本:
        return err("B002", "报文非法：版本必须是 %s" % 协议版本)
    模块 = str(请求.get("模块") or "")
    方法 = str(请求.get("方法") or "")
    参数 = 请求.get("参数")
    if 参数 is None:
        参数 = {}
    if not isinstance(参数, dict):
        return err("B004", "参数校验失败：参数必须是 JSON 对象")
    fn = 方法表.get((模块, 方法))
    if fn is None:
        return err("B001", "后端不存在：%s.%s" % (模块, 方法))
    try:
        return fn(参数)
    except Exception as ex:  # noqa: BLE001
        sys.stderr.write(traceback.format_exc())
        return err("B005", "写盘失败：后端异常（%s）" % ex)


# ---------------- 1.6 C1：高危版本规则表外置化 ----------------
# 口径：_漏洞规则内建 为唯一权威兜底；数据件缺失、超限、非合法 JSON、结构非法（含任何单条不完整、
# 正则不可编译、包名重复）一律整体回落内置副本，不做部分采纳。本段仅新增模块级常量与加载器，
# 不改动任何既有方法体、方法签名、结果字段与错误码。
_规则表路径 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "数据", "漏洞规则.json")


def _校验规则表(原):
    """校验数据件结构并转成 [(名, 版本正则, 风险, 建议版本, 建议动作)]。
    硬性结构（名 / 版本正则 / 风险 / 正则可编译 / 包名唯一）任一不合法即返回 None；
    建议字段可缺省：缺省或空白按空串退化并被采纳，同时计入 缺建议数，不触发整表回落。
    返回 (表, 缺建议数)。"""
    if not isinstance(原, dict):
        return None
    项集 = 原.get("规则")
    if not isinstance(项集, list) or not 项集:
        return None
    出 = []
    见过 = set()
    for 项 in 项集:
        if not isinstance(项, dict):
            return None
        名 = str(项.get("名") or "").strip().lower()
        正则 = str(项.get("版本正则") or "").strip()
        风险 = str(项.get("风险") or "").strip()
        建版 = 项.get("建议版本", "")
        建作 = 项.get("建议动作", "")
        if not isinstance(建版, str) or not isinstance(建作, str):
            return None
        if not 名 or not 正则 or not 风险 or 名 in 见过:
            return None
        try:
            re.compile(正则)
        except re.error:
            return None
        见过.add(名)
        出.append((名, 正则, 风险, 建版.strip(), 建作.strip()))
    return 出, sum(1 for r in 出 if not r[3] or not r[4])


def _校验规则元(原):
    """1.16 C1：校验数据件可选元数据（生态 / 来源 / 公告 / 备注）。
    四字段一律可选，缺省补空串；出现则必须是字符串，任一非字符串即整表回落（与 N4 一致，不做部分采纳）。
    返回 (元表, 原因)：成功为 (按规则同序的字典列表, "")，失败为 (None, 原因文本)。
    本函数只读入参，不改变 _校验规则表 的 5 元组口径与返回值结构。
    1.18 C18-2：_规则元字段 与 _规则主字段 之外的未登记键不再静默丢弃，按源键名排序
    挂入该行的 未知 子字典（原值透传）；无未登记键的行不产生 未知 键。"""
    if not isinstance(原, dict):
        return None, "顶层非对象"
    项集 = 原.get("规则")
    if not isinstance(项集, list) or not 项集:
        return None, "规则段非非空数组"
    出 = []
    for 序, 项 in enumerate(项集):
        if not isinstance(项, dict):
            return None, "第 %d 条非对象" % (序 + 1)
        行 = {}
        for 键 in _规则元字段:
            值 = 项.get(键, "")
            if not isinstance(值, str):
                return None, "第 %d 条的 %s 非字符串" % (序 + 1, 键)
            行[键] = 值.strip()
        # 1.18 C18-2：未登记键保留透传（取向1）。仅在有未知键时按源序挂 未知 子字典，
        # 判定仍只看 _规则元字段 四键，未知键不触发整表回落，也不参与四键取值。
        未登 = sorted(键 for 键 in 项 if 键 not in _规则元字段 and 键 not in _规则主字段)
        if 未登:
            行["未知"] = {键: 项[键] for 键 in 未登}
        出.append(行)
    return 出, ""


def _加载规则表(路径=None):
    """读外置规则表，返回 (规则列表, 状态字典)。任何异常回落内置副本，本函数不抛错。"""
    目标 = _规则表路径 if 路径 is None else 路径
    条数 = len(_漏洞规则内建)
    # 1.18 C18-1：内置副本的元齐全条数（四字段全部非空）作为回落态取值，
    # 只读常量、不参与任何判定，仅用于状态字典三键透出。
    内建齐全 = sum(1 for 项 in _漏洞规则元内建
                   if all(str(项.get(键) or "").strip() for 键 in _规则元字段))
    # 1.16 C1：每次加载先把元数据快照复位到内置副本（与规则列表回退口径一致），
    # 采纳合法数据件后再整体替换，避免上一轮数据件的元数据残留。
    _规则元[:] = [dict(项) for 项 in _漏洞规则元内建]
    # 1.13 C64：先判后读——按磁盘真实字节判定上限，超限件不再白付读盘开销，
    # 且超限分支报出的 文件字节 与磁盘实况一致（此前记的是已读字节数）
    try:
        盘字节 = os.path.getsize(目标)
    except OSError:
        盘字节 = -1
    if 盘字节 > _规则表上限:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件超限（实际 %d 字节，上限 %d 字节，"
                                        "应读 ≥ %d 字节）" % (盘字节, _规则表上限, 盘字节 + 1),
                                  "路径": 目标, "文件字节": 盘字节, "指纹": "",
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    try:
        with io.open(目标, "rb") as 句柄:
            原始 = 句柄.read(_规则表上限 + 1)
    except Exception as 错:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件不可读（%s）" % type(错).__name__,
                                  "路径": 目标, "文件字节": 0, "指纹": "",
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    字节数 = len(原始)
    if 字节数 > _规则表上限:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件超限（读取中增长，已读 %d 字节，上限 %d 字节，"
                                        "应读 ≥ %d 字节）" % (字节数, _规则表上限, _规则表上限 + 1),
                                  "路径": 目标, "文件字节": 字节数, "指纹": "",
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    try:
        文本 = 原始.decode("utf-8-sig")
    except Exception:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件非 UTF-8 编码",
                                  "路径": 目标, "文件字节": 字节数,
                                  "指纹": hashlib.sha256(原始).hexdigest()[:16],
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    try:
        原 = json.loads(文本)
    except Exception:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件非合法 JSON",
                                  "路径": 目标, "文件字节": 字节数,
                                  "指纹": hashlib.sha256(原始).hexdigest()[:16],
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    校验 = _校验规则表(原)
    if 校验 is None:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件结构非法", "路径": 目标,
                                  "文件字节": 字节数,
                                  "指纹": hashlib.sha256(原始).hexdigest()[:16],
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    表, 缺建议 = 校验
    元, 元因 = _校验规则元(原)
    if 元 is None:
        return list(_漏洞规则内建), {"来源": "内置", "条数": 条数,
                                  "原因": "数据件元数据非法（%s）" % 元因, "路径": 目标,
                                  "文件字节": 字节数,
                                  "指纹": hashlib.sha256(原始).hexdigest()[:16],
                                  "缺建议条数": 0,
                                  "数据件口径": "", "口径匹配": None,
                                  "元条数": 条数,
                                  "元齐全条数": 内建齐全,
                                  "元未知字段数": 0}
    _规则元[:] = [dict(项) for 项 in 元]
    件口径 = str(原.get("口径") or "").strip()
    # 1.18 C18-1/C18-2：元数据消费方三键（尾追加，既有 9 键语义与键序不动）。
    # 元齐全条数 按四字段全部非空计；元未知字段数 取全部行 未知 子字典的键名去重数。
    元齐全 = sum(1 for 行 in 元
                if all(str(行.get(键) or "").strip() for 键 in _规则元字段))
    元未登 = set()
    for 行 in 元:
        元未登.update(行.get("未知") or {})
    return 表, {"来源": "数据件", "条数": len(表), "原因": "", "路径": 目标,
               "文件字节": 字节数,
               "指纹": hashlib.sha256(原始).hexdigest()[:16],
               "缺建议条数": 缺建议,
               "数据件口径": 件口径, "口径匹配": bool(件口径 == 口径),
               "元条数": len(元), "元齐全条数": 元齐全,
               "元未知字段数": len(元未登)}


_漏洞规则, _规则表状态 = _加载规则表()


def main():
    inp = sys.stdin.buffer
    out = sys.stdout.buffer
    for raw in inp:
        line = raw.strip()
        if not line:
            continue
        try:
            请求 = json.loads(line.decode("utf-8-sig"))
        except ValueError as ex:
            响应 = err("B002", "报文非法：%s" % ex)
        else:
            响应 = 处理(请求)
        out.write((json.dumps(响应, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
