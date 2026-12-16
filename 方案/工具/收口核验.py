# -*- coding: utf-8 -*-
"""收口核验.py —— 《收口速查_1.0.md》判定条目的只读核验脚本。

覆盖范围：
  第一节第 6 步「两份清单」（远端与本地分支清单只剩 main）
  第二节「四条判定」（合并成功、跟踪 ref、三方一致、backup HEAD）
  第六节 6.6「backup 可克隆性」
  新增：git 版本前置检查、仓库可用性前置检查、门禁脚本存在性

安全边界（硬约束）：
  只执行只读子命令：--version / rev-parse / show-ref / ls-remote /
  for-each-ref / symbolic-ref / fsck / status / clone --bare --shared（写入临时目录）。
  不合并、不推送、不删分支、不 update-ref、不清锁、不改动任何仓库内容。

退出码：0 = 全部 PASS（含 WARN 提示项）；1 = 存在 FAIL。

用法：
  python -X utf8 方案\\工具\\收口核验.py
  python -X utf8 方案\\工具\\收口核验.py --json
  python -X utf8 方案\\工具\\收口核验.py --repo D:\\DevEnv\\zhc --backup D:\\DevEnv\\zhc-mirror.git
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

SHA_RE = re.compile(r"^[0-9a-f]{40}$")

# 传输层回退（39.44.64）：全局 http.<url>.proxy 指向的本机代理一旦退出（端口
# 不再监听），远端取证会硬失败——那是「通道状态」，不是「远端状态」。命中下列
# 特征时以 `-c http.https://github.com.proxy=`（空值，等价禁用代理）直连重试
# 一次；判据口径不变，仅在 detail 标注实际取证通道，避免把代理未启动误判成
# 远端分支不干净（C07/C10 曾因此双红）。
PROXY_DOWN_RE = re.compile(
    r"Failed to connect to (?:127\.0\.0\.1|localhost)"
    r"|Could not connect to (?:127\.0\.0\.1|localhost)")
TRANSPORT = {"fallback": False, "reason": ""}


def transport_note():
    """回退发生时的通道注记；未发生返回空串。"""
    if TRANSPORT["fallback"]:
        return "（通道=直连：%s；判据口径不变）" % TRANSPORT["reason"]
    return ""

# 已知两套 git：首选 2.47.1。2.56.0 在 39.44.17 曾记为对 refs/remotes/ 写入
# 异常，39.44.18b 实测后下调该归因（gh pr merge 中断与版本无关），此处仅作提示标记。
GIT_PREFERRED = r"D:\DevEnv\Git-2.47.1\cmd\git.exe"
GIT_KNOWN_BAD_MARK = "2.56.0"

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


class Result(object):
    def __init__(self, cid, name, status, detail):
        self.cid = cid
        self.name = name
        self.status = status
        self.detail = detail

    def as_dict(self):
        return {"id": self.cid, "name": self.name,
                "status": self.status, "detail": self.detail}


def run(args, cwd=None):
    """执行只读命令，返回 (exit_code, stdout, stderr)。"""
    try:
        p = subprocess.run(
            args, cwd=cwd,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=120,
        )
        out = p.stdout.decode("utf-8", "replace").strip()
        err = p.stderr.decode("utf-8", "replace").strip()
        return p.returncode, out, err
    except FileNotFoundError as e:
        return 127, "", "not found: %s" % e
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def lines(text):
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def version_core(text):
    """从 `git version 2.47.1.windows.1` 提取主版本号 2.47.1。"""
    m = re.search(r"(\d+\.\d+\.\d+)", text or "")
    return m.group(1) if m else ""


def resolve_git():
    """定位 git 可执行文件：优先 2.47.1，其次 PATH。"""
    if os.path.isfile(GIT_PREFERRED):
        return GIT_PREFERRED, "preferred(2.47.1)"
    found = shutil.which("git")
    if found:
        return found, "PATH"
    return None, "missing"


def collect_lock_files(git_dir):
    """列出 .git 下 0 字节的 *.lock 文件（只列不清）。"""
    hits = []
    for root, _dirs, files in os.walk(git_dir):
        for fn in files:
            if not fn.endswith(".lock"):
                continue
            full = os.path.join(root, fn)
            try:
                if os.path.getsize(full) == 0:
                    hits.append(full)
            except OSError:
                pass
    return sorted(hits)


def verify(ref_out, rc):
    """rev-parse --verify 结果校验：EXIT=0 且 40 位小写十六进制。"""
    return rc == 0 and bool(SHA_RE.match(ref_out))


def main():
    default_repo = os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))

    ap = argparse.ArgumentParser(description="收口速查只读核验")
    ap.add_argument("--repo", default=default_repo, help="仓库根目录")
    ap.add_argument("--backup", default=None, help="backup 裸库路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--skip-clone", action="store_true",
                    help="跳过 C14 backup 可克隆性（临时目录写盘）")
    ns = ap.parse_args()

    repo = os.path.abspath(ns.repo)
    backup = os.path.abspath(ns.backup) if ns.backup else os.path.join(
        os.path.dirname(repo), "zhc-mirror.git")
    git_dir = os.path.join(repo, ".git")

    results = []

    def add(cid, name, status, detail):
        results.append(Result(cid, name, status, detail))

    git, git_src = resolve_git()

    # ---------- C01 git 版本前置检查 ----------
    if not git:
        add("C01", "git 版本", FAIL, "未找到 git 可执行文件")
        ver_line = ""
    else:
        rc, out, err = run([git, "--version"])
        ver_line = out or err
        if rc != 0 or "git version" not in ver_line:
            add("C01", "git 版本", FAIL, "git --version 失败：%s" % (err or out))
        elif GIT_KNOWN_BAD_MARK in ver_line:
            add("C01", "git 版本", WARN,
                "%s（%s）为曾被记为 refs/remotes 写入异常的版本，建议改用 2.47.1"
                "（归因强度见说明.md 39.44.18b）"
                % (ver_line, git_src))
        else:
            add("C01", "git 版本", PASS, "%s（%s: %s）" % (ver_line, git_src, git))

    def g(args, cwd=None):
        # 注入 gc.auto=0 / maintenance.auto=false：核验只读，不得触发仓库
        # 后台维护（否则 git 派生的 gc 子进程会留下 0 字节 maintenance.lock，
        # 使 C12 自我触发假 FAIL）。
        base = [git, "-c", "gc.auto=0", "-c", "maintenance.auto=false"]
        rc, out, err = run(base + args, cwd=cwd)
        if rc == 0:
            return rc, out, err
        # 传输层回退：本机代理端口未监听时直连重取一次（判据不变）。
        if PROXY_DOWN_RE.search(err or "") and not TRANSPORT["fallback"]:
            rc2, out2, err2 = run(
                base + ["-c", "http.https://github.com.proxy="] + args,
                cwd=cwd)
            if rc2 == 0:
                TRANSPORT["fallback"] = True
                first = lines(err)
                TRANSPORT["reason"] = (first[0] if first else "proxy down")[:160]
                return rc2, out2, err2
        return rc, out, err

    def gbare(args):
        return run([git, "-c", "gc.auto=0", "-c", "maintenance.auto=false",
                    "--git-dir=" + backup] + args)

    # ---------- C02 仓库可用性前置检查 ----------
    detail02 = []
    ok02 = True
    if not git:
        add("C02", "仓库可用性", FAIL, "无 git，跳过")
        ok02 = False
    else:
        rc, out, err = g(["rev-parse", "--git-dir"], cwd=repo)
        if rc != 0:
            ok02 = False
            detail02.append("repo 不可用：%s" % (err or out))
        elif not os.path.isdir(git_dir):
            ok02 = False
            detail02.append("repo 下无 .git 目录：%s" % git_dir)
        else:
            detail02.append("repo=%s" % repo)
        if not os.path.isdir(backup):
            ok02 = False
            detail02.append("backup 库不存在：%s" % backup)
        else:
            rc2, out2, err2 = gbare(["rev-parse", "--git-dir"])
            if rc2 != 0:
                ok02 = False
                detail02.append("backup 非有效 git 库：%s" % (err2 or out2))
            else:
                detail02.append("backup=%s" % backup)
        add("C02", "仓库可用性", PASS if ok02 else FAIL, "；".join(detail02))

    if not ok02:
        emit(results, ns.json)
        return 1

    # ---------- C03 当前分支 ----------
    rc, out, err = g(["symbolic-ref", "--short", "HEAD"], cwd=repo)
    if rc != 0:
        add("C03", "当前分支", FAIL, "symbolic-ref 失败（可能处于 detached HEAD）：%s"
            % (err or out))
    elif out == "main":
        add("C03", "当前分支", PASS, "HEAD -> %s" % out)
    else:
        add("C03", "当前分支", FAIL, "当前分支为 %s，应为 main" % out)

    # ---------- C04 本地 main ----------
    local_main = ""
    rc, out, err = g(["rev-parse", "--verify", "refs/heads/main"], cwd=repo)
    if verify(out, rc):
        local_main = out
        add("C04", "本地 main 存在", PASS, "refs/heads/main = %s" % out)
    else:
        add("C04", "本地 main 存在", FAIL,
            "rev-parse --verify refs/heads/main 未取到 40 位 SHA（EXIT=%d）：%s"
            % (rc, (out or err)[:200]))

    # ---------- C05 跟踪 ref（必须带 --verify） ----------
    track_main = ""
    rc, out, err = g(["rev-parse", "--verify", "refs/remotes/origin/main"],
                     cwd=repo)
    if verify(out, rc):
        track_main = out
        add("C05", "跟踪 ref refs/remotes/origin/main", PASS,
            "EXIT=0，%s" % out)
    else:
        add("C05", "跟踪 ref refs/remotes/origin/main", FAIL,
            "EXIT=%d，未取到 40 位 SHA（重建跟踪 ref 缺失）：%s"
            % (rc, (out or err)[:200]))

    # ---------- C06 三方一致 ----------
    rc, out, err = gbare(["rev-parse", "--verify", "refs/heads/main"])
    backup_main = out if verify(out, rc) else ""
    trio = [("本地 main", local_main), ("origin/main", track_main),
            ("backup/main", backup_main)]
    if all(v for _n, v in trio) and len(set(v for _n, v in trio)) == 1:
        add("C06", "三方一致", PASS,
            "本地 main = origin/main = backup/main = %s" % trio[0][1])
    else:
        add("C06", "三方一致", FAIL,
            "；".join("%s=%s" % (n, v or "(缺失)") for n, v in trio))

    # ---------- C07 远端分支清单（网络抖动重试一次，仍失败才 FAIL） ----------
    rc, out, err, tries = 1, "", "", 0
    for _i in range(2):
        rc, out, err = g(["ls-remote", "--heads", "origin"], cwd=repo)
        tries = _i + 1
        if rc == 0:
            break
        if _i == 0:
            time.sleep(2)
    remote_heads = lines(out)
    if rc != 0:
        add("C07", "远端分支清单", FAIL,
            "ls-remote --heads origin 失败（已尝试 %d 次）：%s"
            % (tries, (err or out)[:300]))
    elif remote_heads == ["refs/heads/main"] or (
            len(remote_heads) == 1 and remote_heads[0].endswith("refs/heads/main")):
        add("C07", "远端分支清单", PASS, "仅 1 条：%s%s"
            % (remote_heads[0], transport_note()))
    else:
        add("C07", "远端分支清单", FAIL,
            "远端 heads 共 %d 条（应只剩 main）：%s"
            % (len(remote_heads), " | ".join(remote_heads)[:500]))

    # ---------- C08 本地分支清单 ----------
    rc, out, err = g(["for-each-ref", "refs/heads",
                      "--format=%(refname:short)"], cwd=repo)
    local_heads = lines(out)
    if rc != 0:
        add("C08", "本地分支清单", FAIL, "for-each-ref refs/heads 失败：%s"
            % (err or out)[:300])
    elif local_heads == ["main"]:
        add("C08", "本地分支清单", PASS, "仅 1 条：main")
    else:
        add("C08", "本地分支清单", FAIL,
            "本地 heads 共 %d 条（应只剩 main）：%s"
            % (len(local_heads), " | ".join(local_heads)[:500]))

    # ---------- C09 backup HEAD 指向 ----------
    rc, out, err = gbare(["symbolic-ref", "HEAD"])
    if rc != 0:
        add("C09", "backup HEAD 指向", FAIL, "symbolic-ref HEAD 失败：%s"
            % (err or out)[:200])
    elif out == "refs/heads/main":
        add("C09", "backup HEAD 指向", PASS, "HEAD -> %s" % out)
    else:
        add("C09", "backup HEAD 指向", FAIL,
            "HEAD -> %s，应为 refs/heads/main（6.6 未出生分支）" % out)

    # ---------- C10 backup refs 清单 ----------
    rc, out, err = gbare(["for-each-ref",
                          "--format=%(refname) %(objectname)"])
    backup_refs = lines(out)
    head_ok = False
    if rc != 0:
        add("C10", "backup refs 清单", FAIL, "for-each-ref 失败：%s"
            % (err or out)[:200])
    else:
        names = [ln.split()[0] for ln in backup_refs if ln]
        head_ok = "refs/heads/main" in names
        bad = [n for n in names if not n.startswith("refs/")]
        if not head_ok:
            add("C10", "backup refs 清单", FAIL,
                "共 %d 条但缺少 refs/heads/main：%s"
                % (len(names), " | ".join(names)[:500]))
        elif bad:
            add("C10", "backup refs 清单", WARN,
                "共 %d 条，存在非 refs/ 前缀条目：%s" % (len(names), " | ".join(bad)))
        else:
            add("C10", "backup refs 清单", PASS,
                "共 %d 条：%s" % (len(names), " | ".join(names)[:500]))

    # ---------- C11 status --porcelain 计数（区分实质改动与换行属性债） ----------
    rc, out, err = g(["-c", "core.quotepath=false", "status", "--porcelain"],
                     cwd=repo)
    dirty = lines(out)
    if rc != 0:
        add("C11", "工作区清洁", FAIL, "status --porcelain 失败：%s"
            % (err or out)[:200])
    elif not dirty:
        add("C11", "工作区清洁", PASS, "status --porcelain 计数 = 0")
    else:
        real_dirty, debt = [], []
        for ln in dirty:
            xy = ln[:2]
            path = ln[3:].split(" -> ")[-1].strip().strip('"')
            if xy not in (" M", "M "):
                real_dirty.append(ln)
                continue
            if not os.path.isfile(os.path.join(repo, path)):
                real_dirty.append(ln)
                continue
            rc_i, idx_sha, _e1 = g(["rev-parse", ":" + path], cwd=repo)
            rc_w, wt_sha, _e2 = g(["hash-object", "--no-filters", path],
                                  cwd=repo)
            if rc_i == 0 and rc_w == 0 and idx_sha and idx_sha == wt_sha:
                debt.append(path)
            else:
                real_dirty.append(ln)
        if real_dirty:
            add("C11", "工作区清洁", FAIL,
                "计数 = %d（实质改动 %d、属性债 %d）：%s"
                % (len(dirty), len(real_dirty), len(debt),
                   " | ".join(real_dirty[:10])))
        else:
            add("C11", "工作区清洁", WARN,
                "计数 = %d，全部为换行属性债：工作区字节与索引 blob 同哈希，"
                "仅因 clean filter 规整才显示 modified，不改内容。"
                "处置：补 .gitattributes -text 例外或一次性 renormalize。清单：%s"
                % (len(debt), " | ".join(debt[:10])))

    # ---------- C12 0 字节 lock 列清单（只列不清） ----------
    locks = collect_lock_files(git_dir)
    if not locks:
        add("C12", "0 字节 lock 文件", PASS, "计数 = 0")
    else:
        add("C12", "0 字节 lock 文件", FAIL,
            "计数 = %d，需人工逐个 -LiteralPath 清理（脚本不代清）：%s"
            % (len(locks), " | ".join(locks[:10])))

    # ---------- C13 backup fsck 与 unborn 检测 ----------
    rc, out, err = gbare(["fsck", "--no-progress"])
    blob = (out + "\n" + err)
    dangling_commits = [ln.split()[-1] for ln in lines(blob)
                        if "dangling commit" in ln]
    dangling_other = [ln for ln in lines(blob)
                      if "dangling" in ln and "dangling commit" not in ln]
    if "unborn branch" in blob:
        add("C13", "backup fsck", FAIL,
            "fsck 报 HEAD points to an unborn branch，不是 PASS")
    elif rc != 0 and not dangling_commits and not dangling_other:
        add("C13", "backup fsck", FAIL, "fsck 退出码 %d：%s" % (rc, blob[:300]))
    elif dangling_commits or dangling_other:
        add("C13", "backup fsck", WARN,
            "dangling commit %d 条（需人工对上已合并 PR，不看数量）：%s%s"
            % (len(dangling_commits), " | ".join(dangling_commits[:10]),
               ("；其他 dangling %d 条" % len(dangling_other))
               if dangling_other else ""))
    else:
        add("C13", "backup fsck", PASS, "无 dangling / unreachable 条目")

    # ---------- C14 backup 可克隆性（--bare --shared，写临时目录） ----------
    if ns.skip_clone:
        add("C14", "backup 可克隆性", WARN, "已按 --skip-clone 跳过")
    else:
        tmp = tempfile.mkdtemp(prefix="zhcclone_")
        target = os.path.join(tmp, "probe.git")
        try:
            rc, out, err = run([git, "clone", "--bare", "--shared", "--quiet",
                                backup, target])
            if rc != 0:
                add("C14", "backup 可克隆性", FAIL,
                    "clone --bare --shared 失败：%s" % (err or out)[:300])
            else:
                rc2, o2, e2 = run([git, "--git-dir=" + target, "rev-parse",
                                   "--verify", "HEAD"])
                rc3, o3, _e3 = run([git, "--git-dir=" + target,
                                    "for-each-ref", "--format=%(refname)"])
                clone_refs = lines(o3)
                if rc2 != 0 or not verify(o2, rc2):
                    add("C14", "backup 可克隆性", FAIL,
                        "克隆成功但 HEAD 不可解析：%s" % (e2 or o2)[:200])
                elif "refs/heads/main" not in clone_refs:
                    add("C14", "backup 可克隆性", FAIL,
                        "克隆副本缺 refs/heads/main（共 %d 条 refs）"
                        % len(clone_refs))
                else:
                    add("C14", "backup 可克隆性", PASS,
                        "克隆副本 HEAD=%s，refs %d 条" % (o2, len(clone_refs)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------- C15 门禁脚本存在性 ----------
    gates = [
        os.path.join(repo, "方案", "工具", "架构自检.py"),
        os.path.join(repo, "方案", "工具", "发行边界校验.py"),
    ]
    missing = [p for p in gates if not os.path.isfile(p)]
    if missing:
        add("C15", "门禁脚本存在性", WARN,
            "缺失：%s（缺失的脚本需在仓库根用 python -X utf8 单独运行）"
            % " | ".join(missing))
    else:
        add("C15", "门禁脚本存在性", PASS,
            "架构自检.py / 发行边界校验.py 均在位，需在仓库根分别运行")

    # ---------- C16 PATH git 一致性（第 0 步前置体检） ----------
    # 核验固定用 2.47.1，但 gh CLI 等外部工具的本地收尾走 PATH git。
    # 该项只报环境不一致，不断言因果：39.44.18b 实测表明前置 PATH 并不能
    # 免除 gh pr merge 的锁冲突中断，清锁与重建跟踪 ref 仍是硬动作。
    path_git = shutil.which("git")
    v_used = version_core(ver_line)
    prefix_hint = ("第 0 步先前置：$env:PATH='%s;'+$env:PATH"
                   % os.path.dirname(GIT_PREFERRED))
    if not path_git:
        add("C16", "PATH git 一致性", PASS, "PATH 中无 git，无外部工具误用风险")
    elif git and os.path.normcase(os.path.abspath(path_git)) == \
            os.path.normcase(os.path.abspath(git)):
        add("C16", "PATH git 一致性", PASS,
            "PATH 首个 git 与核验所用为同一可执行文件（%s）" % path_git)
    else:
        rc, pout, perr = run([path_git, "--version"])
        pver_line = pout or perr
        v_path = version_core(pver_line)
        if v_path and v_used and v_path == v_used:
            add("C16", "PATH git 一致性", PASS,
                "PATH 首个 git 版本 %s 与核验所用一致，仅路径不同（%s）"
                % (v_path, path_git))
        elif GIT_KNOWN_BAD_MARK in pver_line:
            add("C16", "PATH git 一致性", WARN,
                "PATH 首个 git 为 %s（%s），核验用 %s；gh CLI 等外部工具的本地"
                "收尾走 PATH git，两侧行为可能不一致。注意：该差异不足以解释 "
                "pr merge 中断，前置不能替代清锁（见说明.md 39.44.18b）。%s"
                % (pver_line or "未知", path_git, v_used or "未知", prefix_hint))
        else:
            add("C16", "PATH git 一致性", WARN,
                "PATH 首个 git 版本 %s 与核验所用 %s 不一致（%s）。%s"
                % (v_path or "未知", v_used or "未知", path_git, prefix_hint))

    # ---------- C17 入库临时残留 ----------
    # 口径：编译临时件、编辑器备份、字节码缓存一律不得入库。
    # 39.44.18w-3 收口后清盘发现两件均已入库：
    #   方案/工具/CSCB*.TMP（1176 B，csc 编译 uia_probe.exe 生成的
    #     VarFileInfo 清单，随机名残留）；
    #   推理/冻结/清单.json.tmp（233339 B，初始提交 c7953cf 带入的脏写入
    #     快照，非法 JSON，且其业务条目为 清单.json 的真子集）。
    # 两件均无脚本引用，本轮删除；此项把"不得入库"固化为可校验，
    # 防止后续再次带入。
    # 判据只覆盖后缀与系统垃圾名，不含 obj/ bin/ 等目录名，
    # 以免误伤合法的构建输出目录。
    residue_suffix = (".tmp", ".bak", ".orig", ".rej", ".pyc", ".swp")
    residue_names = (".ds_store", "thumbs.db", "desktop.ini")
    rc17, out17, err17 = g(["ls-files", "-z"], repo)
    if rc17 != 0:
        add("C17", "入库临时残留", WARN,
            "ls-files 失败，本项跳过：%s" % (err17 or out17))
    else:
        tracked = [p for p in out17.split("\0") if p]
        hits = []
        for path in tracked:
            low = path.lower().replace("\\", "/")
            base = low.rsplit("/", 1)[-1]
            if "__pycache__/" in low or base.endswith(residue_suffix) \
                    or base in residue_names:
                hits.append(path)
        if hits:
            add("C17", "入库临时残留", FAIL,
                "检出 %d 项已入库（编译临时件 / 备份 / 字节码缓存不得入库）：%s"
                % (len(hits), " | ".join(hits[:10])))
        else:
            add("C17", "入库临时残留", PASS,
                "%d 个跟踪文件中无临时残留" % len(tracked))

    return emit(results, ns.json)


def emit(results, as_json):
    n_pass = sum(1 for r in results if r.status == PASS)
    n_warn = sum(1 for r in results if r.status == WARN)
    n_fail = sum(1 for r in results if r.status == FAIL)

    if as_json:
        payload = {
            "summary": {"PASS": n_pass, "WARN": n_warn, "FAIL": n_fail,
                        "total": len(results)},
            "transport": {"fallback": TRANSPORT["fallback"],
                          "reason": TRANSPORT["reason"]},
            "items": [r.as_dict() for r in results],
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2))
        sys.stdout.write("\n")
    else:
        for r in results:
            sys.stdout.write("[%s] %s %s\n" % (r.status, r.cid, r.name))
            sys.stdout.write("       %s\n" % r.detail)
        if TRANSPORT["fallback"]:
            sys.stdout.write("传输通道：本机代理不可达，远端取证经直连完成"
                             "（判据口径不变）\n")
        sys.stdout.write("-" * 60 + "\n")
        sys.stdout.write("PASS=%d WARN=%d FAIL=%d 合计=%d  => %s\n"
                         % (n_pass, n_warn, n_fail, len(results),
                            "通过" if n_fail == 0 else "不通过"))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

