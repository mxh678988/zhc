# -*- coding: utf-8 -*-
"""从 E:\\ZHC-归档 重建 ZHC 训练产物（LoRA adapter）。

背景
----
`方案\\训练产物\\` 被 `.gitignore:17` 排除，不受 git 保护；环境后台清理会成批
移走工作区近期变更目录，2026-12-29 该目录整体丢失，导致 `智能\\本地分层推理_1.0.py`
（以及 `--高质` 三级级联）因缺 `adapter_config.json` 启动失败。唯一可信副本是
`E:\\ZHC-归档\\2026-12-24`（23.89 GB / 57 件，含 adapters / merged / gguf）。

口径
----
- **只补不覆盖**：目标已存在一律不动，仅比对 SHA256；不符即报告，不覆盖。
- **归档是唯一真源**：本工具只从归档取件，不重新训练、不重打包、不伪造字节。
- **默认只恢复推理必需件**（v13 + v15 adapter，约 250 MB）；merged / gguf 体积大
  且工作区会被清，需要时显式 `--全部` 恢复。
- 校验以归档 `SHA256SUMS.txt`（大写 hex，行格式 `<SHA>  <相对路径>  <字节>`）为准。

用法
----
    python 方案\\工具\\恢复训练产物.py            # 只检查，不写盘
    python 方案\\工具\\恢复训练产物.py --write    # 恢复推理必需件
    python 方案\\工具\\恢复训练产物.py --write --全部
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

ZH = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
归档根 = r'E:\ZHC-归档\2026-12-24'
目标根 = os.path.join(ZH, '方案', '训练产物')

# 归档内 adapter 是嵌套结构：v12 目录里含 v13，v13 里含 v14，v14 里含 v15
嵌套链 = {
    'lora_coder3b_v12': ['adapters', 'lora_coder3b_v12'],
    'lora_coder3b_v13': ['adapters', 'lora_coder3b_v12', 'lora_coder3b_v13'],
    'lora_coder3b_v14': ['adapters', 'lora_coder3b_v12', 'lora_coder3b_v13', 'lora_coder3b_v14'],
    'lora_coder3b_v15': ['adapters', 'lora_coder3b_v12', 'lora_coder3b_v13', 'lora_coder3b_v14', 'lora_coder3b_v15'],
}
推理必需 = ['lora_coder3b_v13', 'lora_coder3b_v15']


def 件齐(名):
    """必需件是否齐备：两项适配器文件在场且非空。"""
    d = os.path.join(目标根, 名)
    for f in ('adapter_config.json', 'adapter_model.safetensors'):
        p = os.path.join(d, f)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            return False
    return True


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def 读清单():
    p = os.path.join(归档根, 'SHA256SUMS.txt')
    m = {}
    if not os.path.isfile(p):
        return m
    for line in open(p, encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2:
            m[parts[1].replace('/', '\\').lower()] = parts[0].lower()
    return m


def main():
    ap = argparse.ArgumentParser(description='从归档重建 ZHC 训练产物（只补不覆盖）')
    ap.add_argument('--write', action='store_true', help='真正写盘；不给只检查')
    ap.add_argument('--全部', action='store_true', dest='全部',
                    help='连 v12/v14 adapter 与 merged/gguf 一并恢复（体积大）')
    ap.add_argument('--json', default=None, help='报告落盘路径')
    ap.add_argument('--ensure', action='store_true',
                    help='自愈模式：必需件齐备则秒退，缺件则自动转 --write 恢复')
    args = ap.parse_args()

    if args.ensure:
        缺 = [n for n in 推理必需 if not 件齐(n)]
        if not 缺:
            print('[ensure] 训练产物齐备（%s），无需恢复' % '、'.join(推理必需))
            return 0
        print('[ensure] 缺件：%s → 自动恢复' % '、'.join(缺), flush=True)
        args.write = True

    if not os.path.isdir(归档根):
        print('[失败] 归档目录不存在：%s' % 归档根)
        return 2

    清单 = 读清单()
    print('[归档] %s | SHA256SUMS 条目 %d' % (归档根, len(清单)))

    计划 = list(嵌套链.items()) if args.全部 else [(k, 嵌套链[k]) for k in 推理必需]
    报告 = {'归档': 归档根, '写盘': bool(args.write), '项': []}
    失败 = 0

    for 名, 相对 in 计划:
        源 = os.path.join(归档根, *相对)
        if not os.path.isdir(源):
            print('[跳过] %s 归档内不存在：%s' % (名, 源))
            报告['项'].append({'名': 名, '状态': '归档缺件'})
            失败 += 1
            continue
        目标 = os.path.join(目标根, 名)
        行 = []
        for fn in sorted(os.listdir(源)):
            sp = os.path.join(源, fn)
            if not os.path.isfile(sp):
                continue          # 不递归子目录，避免把下一版套进来
            dp = os.path.join(目标, fn)
            动作 = '在场'
            if not os.path.exists(dp):
                if args.write:
                    os.makedirs(目标, exist_ok=True)
                    shutil.copy2(sp, dp)
                    动作 = '已补'
                else:
                    动作 = '待补'
            源sha = sha256(sp)
            目sha = sha256(dp) if os.path.isfile(dp) else ''
            期望 = 清单.get('\\'.join(相对 + [fn]).lower())
            一致 = (源sha == 目sha) and (期望 is None or 期望 == 目sha)
            if not 一致:
                失败 += 1
            行.append({'文件': fn, '字节': os.path.getsize(sp), '动作': 动作,
                       'sha': 目sha or 源sha, '清单相符': 期望 is None or 期望 == 目sha,
                       '一致': 一致})
        print('== %s | %d 件 | 不一致 %d' % (名, len(行), sum(1 for r in 行 if not r['一致'])))
        for r in 行:
            print('   %-6s %12d B  %s  %s' % (r['动作'], r['字节'],
                                              'OK' if r['一致'] else 'MISMATCH', r['文件']))
        报告['项'].append({'名': 名, '目标': 目标, '文件': 行})

    if args.全部:
        for 子 in ('merged', 'gguf'):
            源 = os.path.join(归档根, 子)
            if not os.path.isdir(源):
                continue
            目标 = os.path.join(目标根, 子)
            件 = []
            for dirpath, _, files in os.walk(源):
                for fn in files:
                    sp = os.path.join(dirpath, fn)
                    rel = os.path.relpath(sp, 源)
                    dp = os.path.join(目标, rel)
                    动作 = '在场'
                    if not os.path.exists(dp):
                        if args.write:
                            os.makedirs(os.path.dirname(dp), exist_ok=True)
                            shutil.copy2(sp, dp)
                            动作 = '已补'
                        else:
                            动作 = '待补'
                    件.append({'文件': rel, '字节': os.path.getsize(sp), '动作': 动作})
            print('== %s | %d 件' % (子, len(件)))
            报告['项'].append({'名': 子, '目标': 目标, '文件': 件})

    报告['失败项'] = 失败
    报告['结论'] = '通过' if 失败 == 0 else '存在不一致'
    print('[结论] %s（不一致 %d）' % (报告['结论'], 失败))
    if not args.write:
        print('[提示] 当前为检查模式，未写盘；确认无误后加 --write')
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(报告, f, ensure_ascii=False, indent=1)
        print('[报告] %s' % args.json)
    return 0 if 失败 == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
