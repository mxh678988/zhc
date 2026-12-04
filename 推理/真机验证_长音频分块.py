# -*- coding: utf-8 -*-
"""TYR-1.6 长音频分块转写 · 真机验证脚本

造一段真中文语音（Windows SAPI Huihui 合成），用真实 faster-whisper small 模型跑两遍：
  A 整段转写（--无音分块）  B 分块转写（块 25s，重叠 1.5s）
对比：字数、术语是否全对、跨块重复是否被剪掉、耗时。

不走大模型，只验「多模态源.转写」这一层，避免把 LLM 的发挥掺进来。
用法：python 真机验证_长音频分块.py
"""
import json
import os
import subprocess
import sys
import time

这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)  # 本脚本就在 推理\ 下，取自身目录，杜绝写死绝对路径
import 多模态源 as 模  # noqa: E402

段们 = [
    "太易推理模块今天新增了长音频分块转写能力，震卦负责看画面，坤卦负责读文字资料。",
    "四象会按剩余预算决定并行路数，论衡负责在多个答案之间裁决，律令只允许输出简体中文。",
    "音轨转写首先要抽出十六千赫兹单声道音频，再按四分钟切块，块与块之间保留一点五秒重叠。",
    "分块之后要做文本去重叠，否则同一句话会在拼接处重复出现，最后统一做术语纠正。",
    "如果语音识别把震卦听成正挂，术语纠正表会把它改回来，并把每一次改动写进轨迹。",
    "这一句没有任何专业术语，只用来测试普通叙述在分块边界处会不会被切断或者重复。",
]
关键词 = ["太易", "震卦", "坤卦", "四象", "论衡", "律令", "音轨", "十六千赫兹", "去重叠", "术语纠正", "拼接处"]


def 合成语音(出目录: str) -> str:
    """用 SAPI Huihui 逐段合成，再用 ffmpeg 拼成一条长 wav。"""
    os.makedirs(出目录, exist_ok=True)
    ps = os.path.join(出目录, "_tts.ps1")
    行 = [
        "Add-Type -AssemblyName System.Speech",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        "$s.SelectVoice('Microsoft Huihui Desktop')",
        "$s.Rate = -1",
    ]
    for i, t in enumerate(段们, 1):
        行.append(f"$s.SetOutputToWaveFile('{os.path.join(出目录, f'段{i:02d}.wav')}')")
        行.append(f"$s.Speak('{t}')")
    行.append("$s.Dispose()")
    open(ps, "w", encoding="utf-8-sig").write("\n".join(行))
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps],
                       capture_output=True)
    if r.returncode != 0:
        raise SystemExit("TTS 失败：" + (r.stderr or b"").decode("utf-8", "replace")[-400:])
    单们 = [os.path.join(出目录, f"段{i:02d}.wav") for i in range(1, len(段们) + 1)]
    缺 = [p for p in 单们 if not os.path.isfile(p) or os.path.getsize(p) < 1000]
    if 缺:
        raise SystemExit("TTS 产出缺失：" + str(缺))
    清单 = os.path.join(出目录, "清单.txt")
    with open(清单, "w", encoding="utf-8") as f:
        for p in 单们:
            f.write("file '%s'\n" % p.replace("\\", "/"))
    全 = os.path.join(出目录, "长音频.wav")
    r2 = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                         "-i", 清单, "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", 全],
                        capture_output=True)
    if r2.returncode != 0 or not os.path.isfile(全):
        raise SystemExit("拼接失败：" + (r2.stderr or b"").decode("utf-8", "replace")[-400:])
    return 全


def 汇总(文本: str) -> dict:
    return {k: 文本.count(k) for k in 关键词}


def main() -> int:
    基准 = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(这里))), "temp", "真机_长音频")
    音频 = 合成语音(基准)
    时 = 模.音长(音频)
    print(f"[造料] {音频}\n[时长] {时:.1f}s")

    案 = {}
    # A 整段（老行为）
    t0 = time.time()
    甲文, 甲轨 = 模.转写(音频, 分块=False, 秒上限=3000, 缓存=基准)
    案["整段"] = {"文": 甲文, "轨": 甲轨, "耗": round(time.time() - t0, 1)}
    print(f"\n[A 整段] {len(甲文)} 字 · {案['整段']['耗']}s\n{甲文}\n" + "\n".join("  " + x for x in 甲轨))

    # B 分块（块 25s）
    t0 = time.time()
    乙文, 乙轨 = 模.转写(音频, 分块=True, 分块秒=25.0, 重叠=模.分块重叠默认,
                         总秒=0, 缓存=基准)
    案["分块"] = {"文": 乙文, "轨": 乙轨, "耗": round(time.time() - t0, 1)}
    print(f"\n[B 分块 25s] {len(乙文)} 字 · {案['分块']['耗']}s\n{乙文}\n" + "\n".join("  " + x for x in 乙轨))

    # C 分块但块很大（等于整段）→ 应与 A 行为一致（单块）
    t0 = time.time()
    丙文, 丙轨 = 模.转写(音频, 分块=True, 分块秒=99999, 重叠=模.分块重叠默认, 缓存=基准)
    案["单块"] = {"文": 丙文, "轨": 丙轨, "耗": round(time.time() - t0, 1)}
    print(f"\n[C 单块兜底] {len(丙文)} 字 · {案['单块']['耗']}s")

    判 = {}

    def 记(名, 真, 细=""):
        判[名] = {"过": bool(真), "细": 细}
        print(("[过] " if 真 else "[败] ") + 名 + ("" if 真 else "  ← " + 细))

    记("整段能转出内容", len(甲文) > 50, f"{len(甲文)} 字")
    记("分块能转出内容", len(乙文) > 50, f"{len(乙文)} 字")
    记("分块确有分块轨迹", any("切" in x and "块" in x for x in 乙轨), str(乙轨[:3]))
    块数行 = [x for x in 乙轨 if x.startswith("块 ")]
    应块 = max(2, int(时 // 25.0))
    记(f"块数符合预期（≥{应块}）", len(块数行) >= 应块, f"{len(块数行)} 块")
    记("有去重叠生效记录", any("去重叠剪" in x for x in 乙轨),
       str([x for x in 乙轨 if "去重叠" in x][:3]))
    记("术语全部纠正到位", all(乙文.count(k) >= 1 for k in ("太易", "震卦", "音轨")),
       str({k: 乙文.count(k) for k in ("太易", "震卦", "音轨")}))
    记("无同音错残留", all(x not in 乙文 for x in ("正挂", "太义", "阴鬼")),
       str([x for x in ("正挂", "太义", "阴鬼") if x in 乙文]))
    # 去重效果：分块文本里每句开头不应重复出现两次
    重复句 = [t[:8] for t in 段们 if 乙文.count(t[:8]) > 1]
    记("分块无整句重复", not 重复句, str(重复句))
    记("单块兜底与分块一致（同为完整转写）", abs(len(丙文) - len(乙文)) < max(20, len(乙文) * 0.25),
       f"单块 {len(丙文)} / 分块 {len(乙文)}")
    记("分块不比整段更差（字数不低于整段 85%）", len(乙文) >= len(甲文) * 0.85,
       f"整段 {len(甲文)} / 分块 {len(乙文)}")
    记("关键词覆盖：分块 ≥ 整段", sum(汇总(乙文).values()) >= sum(汇总(甲文).values()),
       f"整段 {汇总(甲文)} / 分块 {汇总(乙文)}")

    过 = sum(1 for v in 判.values() if v["过"])
    print(f"\n[真机验证] {'全过' if 过 == len(判) else '有失败'}（{过}/{len(判)} 项）")
    出 = os.path.join(这里, "真机_长音频分块_结果.json")
    json.dump({"音频": 音频, "时长": 时, "判": 判, "案": 案,
               "关键词": {"整段": 汇总(甲文), "分块": 汇总(乙文)}},
              open(出, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[结果] {出}")
    return 0 if 过 == len(判) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
