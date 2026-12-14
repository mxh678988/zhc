#!/bin/sh
# ZHC git 版本闸门（正本入库于 githooks/，由 pre-commit / pre-push 共同 source）
# ── 背景（39.40.2 实测）─────────────────────────────────────────────
# 本机共存两套 git：
#   D:\Program Files\Git\cmd\git.exe          2.56.0.windows.2  有缺陷
#   D:\DevEnv\Git-2.47.1\cmd\git.exe          2.47.1.windows.1  正常
# 2.56.0 对 refs/remotes/* 与多级 loose ref 的写入会返回 EXIT=0 但 ref
# 不落盘：fetch 照报 "* [new branch] main -> origin/main"，show-ref 仍查不到，
# 唯一能抓到的是 `git rev-parse --verify` 返回 fatal: Needed a single revision。
# 更麻烦的是它会留下全 0 值的 broken ref，此后任何 show-ref 直接
# fatal: bad ref，连正常 ref 列表都读不出来。
#
# ── 判据 ──────────────────────────────────────────────────────────
# 以「调用方 git」为准，而不是 PATH 解析结果：收口链路一律用绝对路径
# 调 2.47.1，此时 PATH 里的 git 仍是 2.56.0，只看 PATH 会误拒。
# 调用方 git 由它自己注入的 GIT_EXEC_PATH 推导：
#   <Git 根>/mingw64/libexec/git-core  →  <Git 根>/cmd/git.exe
#
# ── 绕过 ──────────────────────────────────────────────────────────
# ZHC_SKIP_GITVER=1 时只告警不阻断。仅限确认本次操作不含任何 ref 写
# （不改分支、不 push、不 fetch）时使用；收口链路不得豁免。
#
# ── 退出码 ────────────────────────────────────────────────────────
# 0 放行 / 1 阻断。source 时 exit 会直接终止整个 hook，即"拒绝本次提交/推送"。

zhc_git_ver=""
zhc_git_src="PATH"

exec_path="${GIT_EXEC_PATH:-}"
if [ -n "$exec_path" ]; then
    cand="$exec_path/../../../cmd/git.exe"
    if [ -x "$cand" ]; then
        # 解析只用 shell 内建：外部命令（awk/sed/grep）缺失时会静默产出空值，
        # 等于给自己留一条放行路径（39.44.8 实测：awk 不存在 → 闸门被跳过）。
        zhc_git_raw=$("$cand" --version 2>/dev/null)
        zhc_git_ver=${zhc_git_raw#git version }
        zhc_git_src="$cand"
    fi
fi

if [ -z "$zhc_git_ver" ]; then
    zhc_git_raw=$(git --version 2>/dev/null)
    zhc_git_ver=${zhc_git_raw#git version }
    zhc_git_src="PATH"
fi

if [ -z "$zhc_git_ver" ]; then
    # fail-closed：解析不出属异常，不得静默放行（39.44.8 教训）
    if [ "${ZHC_SKIP_GITVER:-0}" = "1" ]; then
        echo "[git-version] 警告：无法判定当前 git 版本，ZHC_SKIP_GITVER=1 已豁免。"
        return 0 2>/dev/null || exit 0
    fi
    echo "----------------------------------------------------------"
    echo "[git-version] 无法判定当前 git 版本（解析失败），本次提交/推送被拒绝。"
    echo "[git-version] 常见原因：git 不可执行、输出格式异常，或解析依赖的外部命令缺失。"
    echo "[git-version] 请用绝对路径验证：D:\\DevEnv\\Git-2.47.1\\cmd\\git.exe --version"
    echo "[git-version] 确需继续可加 ZHC_SKIP_GITVER=1（仅限不涉及 ref 写的操作）。"
    echo "----------------------------------------------------------"
    exit 1
fi

case "$zhc_git_ver" in
    2.56.*)
        if [ "${ZHC_SKIP_GITVER:-0}" = "1" ]; then
            echo "[git-version] 警告：当前 git $zhc_git_ver 已知存在静默 ref 写入缺陷，"
            echo "[git-version] ZHC_SKIP_GITVER=1 已豁免。若本次操作涉及 ref 写，"
            echo "[git-version] 结果不可信，请改用 D:\\DevEnv\\Git-2.47.1\\cmd\\git.exe 复验。"
        else
            echo "----------------------------------------------------------"
            echo "[git-version] 当前 git 版本 $zhc_git_ver（来源：$zhc_git_src）"
            echo "[git-version] 该版本已知存在静默 ref 写入缺陷，本次提交/推送被拒绝："
            echo "  - refs/remotes/* 与多级 loose ref 的更新返回 EXIT=0 但 ref 不落盘；"
            echo "  - fetch 照报 [new branch]，只有 rev-parse --verify 能发现；"
            echo "  - 会留下全 0 值 broken ref，导致 show-ref 直接 fatal: bad ref。"
            echo "[git-version] 请改用绝对路径：D:\\DevEnv\\Git-2.47.1\\cmd\\git.exe"
            echo "[git-version] 确需在本版本继续且不涉及 ref 写，加 ZHC_SKIP_GITVER=1。"
            echo "----------------------------------------------------------"
            exit 1
        fi
        ;;
    2.4[0-9].*|2.47.*|2.48.*|2.49.*|2.5[0-5].*)
        :
        ;;
    *)
        echo "[git-version] 提示：当前 git $zhc_git_ver 未在本仓验证清单内（已验证正常：2.47.1）。"
        echo "[git-version] 涉及 ref 写操作时请用 D:\\DevEnv\\Git-2.47.1\\cmd\\git.exe 复验。"
        ;;
esac

return 0 2>/dev/null || exit 0
