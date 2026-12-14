#!/bin/sh
# ZHC 工作区受控文件完整性门禁（正本入库于 githooks/，由 pre-commit / pre-push 共同 source）
# ── 背景（39.32 / 39.40.4 / 39.42.4 三次实证）──────────────────────
# 本仓已三次出现「受控文件在工作区无声消失」，每次都不是人工删除：
#   39.32    gh pr merge --delete-branch 期间 githooks/pre-commit、pre-push 消失，
#            core.hooksPath 仍指向 githooks，两道本地门禁静默失效；
#   39.40.4  删除工具清理 .git/refs/remotes/zzz 后，方案/ 下 2006 个受控文件
#            全部变 ' D'，pre-push 因找不到 架构自检.py 才报错暴露；
#   39.42.4  收口区间内 githooks/sync-origin-ref.ps1 消失（HEAD 中完好），
#            触发动作至今未定位，靠末尾查 status --porcelain 才发现。
# 前两次是「恰好影响了别的检查」才被发现，第三次是完全无感。共同点是：
# 消失的是已入库文件，porcelain 表现为 ' D'（暂存区未改、工作区缺失），
# 而 git 照常允许 commit / push —— 缺文件不会自己报错。
#
# ── 判据 ──────────────────────────────────────────────────────────
# 只看 ' D'（第 1 列空格 + 第 2 列 D）：工作区文件消失但未 git rm 暂存。
# 有意删除会先 git rm / git add -A，状态变 'D '（第 1 列 D），不在此拦截范围，
# 故这道门禁不会误伤正常删文件。
#
# ── 不依赖外部命令（2026-12-09 加固）──────────────────────────────
# 解析只用 shell 内建，不调用 awk / grep / sed。理由：若 hook 的 PATH 异常
# 导致 awk 找不到，管线会失败但退出码仍为 0，门禁会「静默放行」——
# 那正是本门禁要防的失效形态。同理，git status 读不出来时按阻断处理，
# 不按放行处理。
#
# ── 恢复 ──────────────────────────────────────────────────────────
# 单个：git checkout -- <path>
# 全部：git checkout -- .
# 禁止 git add、禁止 checkout -f、禁止重建索引（见 39.40.4 / 39.42.4）。
#
# ── 绕过 ──────────────────────────────────────────────────────────
# ZHC_SKIP_WTCHECK=1 时只告警不阻断。仅限「确认这些删除是本次要提交的内容」
# 时使用；收口链路不得豁免。
#
# ── 退出码 ────────────────────────────────────────────────────────
# 0 放行 / 1 阻断。source 时 exit 会直接终止整个 hook。

zhc_wt_out=$(git -c core.quotepath=false status --porcelain 2>/dev/null)
zhc_wt_rc=$?

if [ "$zhc_wt_rc" -ne 0 ]; then
    if [ "${ZHC_SKIP_WTCHECK:-0}" = "1" ]; then
        echo "[worktree] 警告：无法读取工作区状态（git status EXIT=$zhc_wt_rc），已豁免。"
        unset zhc_wt_out zhc_wt_rc
        return 0 2>/dev/null || exit 0
    fi
    echo "----------------------------------------------------------"
    echo "[worktree] 无法读取工作区状态（git status EXIT=$zhc_wt_rc），本次提交/推送被拒绝。"
    echo "[worktree] 连工作区是否完整都无法确认时，不做放行判断。"
    echo "[worktree] 确认仓库可正常读取后重试；确属环境异常可加 ZHC_SKIP_WTCHECK=1。"
    echo "----------------------------------------------------------"
    unset zhc_wt_out zhc_wt_rc
    exit 1
fi

zhc_wt_total=0
zhc_wt_list=""
_zhc_old_ifs=$IFS
IFS='
'
for _zhc_line in $zhc_wt_out; do
    case "$_zhc_line" in
        ' D '*)
            _zhc_path=${_zhc_line#???}
            zhc_wt_total=$((zhc_wt_total + 1))
            if [ "$zhc_wt_total" -le 10 ]; then
                zhc_wt_list="$zhc_wt_list  - $_zhc_path
"
            fi
            ;;
    esac
done
IFS=$_zhc_old_ifs

if [ "$zhc_wt_total" -eq 0 ]; then
    unset zhc_wt_out zhc_wt_rc zhc_wt_total zhc_wt_list _zhc_old_ifs _zhc_line _zhc_path
    return 0 2>/dev/null || exit 0
fi

if [ "${ZHC_SKIP_WTCHECK:-0}" = "1" ]; then
    echo "[worktree] 警告：工作区有 $zhc_wt_total 个受控文件缺失（已入库、工作区无此文件）："
    printf '%s' "$zhc_wt_list"
    [ "$zhc_wt_total" -gt 10 ] && echo "  …（共 $zhc_wt_total 个，仅列前 10）"
    echo "[worktree] ZHC_SKIP_WTCHECK=1 已豁免。若这些不是本次有意提交的删除，"
    echo "[worktree] 说明工作区已处于异常态，推送上去会让远端与本地认知不一致。"
else
    echo "----------------------------------------------------------"
    echo "[worktree] 工作区有 $zhc_wt_total 个受控文件缺失（已入库、工作区无此文件）："
    printf '%s' "$zhc_wt_list"
    [ "$zhc_wt_total" -gt 10 ] && echo "  …（共 $zhc_wt_total 个，仅列前 10）"
    echo "[worktree] 这类消失已三次发生且都不是人工删除（39.32 / 39.40.4 / 39.42.4），"
    echo "[worktree] 此时 commit / push 不会报错，但缺文件会让门禁静默失效。"
    echo "[worktree] 恢复：git checkout -- <path>（全部用 git checkout -- .）"
    echo "[worktree] 禁止 git add / checkout -f / 重建索引；"
    echo "[worktree] 确认为本次有意删除的内容时，加 ZHC_SKIP_WTCHECK=1 重试。"
    echo "----------------------------------------------------------"
    unset zhc_wt_out zhc_wt_rc zhc_wt_total zhc_wt_list _zhc_old_ifs _zhc_line _zhc_path
    exit 1
fi

unset zhc_wt_out zhc_wt_rc zhc_wt_total zhc_wt_list _zhc_old_ifs _zhc_line _zhc_path
return 0 2>/dev/null || exit 0
