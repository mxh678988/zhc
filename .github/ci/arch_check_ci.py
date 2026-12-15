# -*- coding: utf-8 -*-
"""CI 侧架构自检门禁：在仅含入库文件的干净检出环境执行「可验证子集」。

C02 / C08 / C10 / C12 依赖体积较大的发布产物（.vsix、分发/ 二进制、壳件副本、
训练产物等），按既定 .gitignore 口径不入库，GitHub 侧无实物可核，故跳过；
C18 依赖库外的备份裸库 zhc-mirror.git，干净检出环境同样没有；
C28 依赖本机 origin / backup 的远程跟踪引用，检出环境为 detached HEAD 且无 backup 远端；
C36 依赖 packed-refs 与远端真值的双向取证，CI 检出内无 backup 远端（packed 里不含
backup 跟踪引用，属正常「无对象」），origin 侧照常核，故留在可验证子集；
这六项由本地 pre-commit / pre-push 钩子在完整工作区执行。
不做任何源码改写，只调用 方案/工具/架构自检.py 中已实现的检查函数。
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHECKER = os.path.join(ROOT, "方案", "工具", "架构自检.py")

RUN = ["c01", "c03", "c04", "c05", "c06", "c07", "c09", "c11", "c13", "c14", "c15", "c16", "c17", "c19", "c20", "c21", "c22", "c23", "c24", "c25", "c26", "c27", "c29", "c31", "c32", "c33", "c34", "c35", "c36"]
SKIP = [
    ("C02", "冻结档案 SHA256 逐件核验", "冻结产物含不入库二进制"),
    ("C08", "冻结台账与配套件指纹逐件相符", "配套件含不入库产物"),
    ("C10", "发布产物体核验（.vsix 内容与版本同号）", ".vsix 按口径不入库"),
    ("C12", "对外交付清单与分发/ 实物一一对应", "分发/ 二进制按口径不入库"),
    ("C18", "squash 前留档分支台账与说明.md 同源", "依赖库外备份裸库 zhc-mirror.git，CI 侧无该目录"),
    ("C28", "本地引用在场 ≡ 远端实物", "CI 检出为 detached HEAD 且无 backup 远端，本地跟踪引用无可核对象"),
    ("C30", "门禁执行副本与入库正本同源", ".git/zhc-hooks 为本地安装产物、不入库，CI 检出无镜像"),
    ("C37", "内核 CLI 可执行性（真跑一次 --version）", "授权件按机器码绑定且被 .gitignore 排除、不入库，CI 检出无授权件，内核必被启动校验拦截"),
]


def main():
    if not os.path.exists(CHECKER):
        print("[CI] 未找到自检脚本：%s" % CHECKER)
        return 2
    os.chdir(ROOT)
    spec = importlib.util.spec_from_file_location("zhc_arch_check", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    print("架构自检 · ZHC 生态（CI 可验证子集）")
    print("=" * 96)
    for fn in RUN:
        try:
            getattr(mod, fn)()
        except Exception as exc:
            print("[FAIL] %s  执行异常：%r" % (fn.upper(), exc))
            return 1

    res = mod.结果
    fails = [r for r in res if r[2] == "FAIL"]
    warns = [r for r in res if r[2] == "WARN"]
    for 编号, 条款, 判定, 摘要, 证据 in res:
        print("[%s] %s  %s" % (判定, 编号, 条款))
        print("        %s" % 摘要)
    print("=" * 96)
    print("合计 %d 项：PASS %d / WARN %d / FAIL %d"
          % (len(res), len(res) - len(fails) - len(warns), len(warns), len(fails)))
    print("CI 跳过 %d 项（产物不入库或依赖库外件，由本地钩子覆盖）：" % len(SKIP))
    for 编号, 条款, 原因 in SKIP:
        print("  - %s %s —— %s" % (编号, 条款, 原因))
    if fails:
        print("总体：不通过 —— 架构漂移，禁止合并/冻结新层")
        return 1
    print("总体：通过（CI 子集）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
