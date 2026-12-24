# -*- coding: utf-8 -*-
"""
ZHC 高质推理服务（常驻后端）

用途：给 zhc智能体.py --高质 提供一个慢而准的生成后端。
      底层复用 本地分层推理_1.0.py 的三级分层级联（S0主路由 → S1次路由 → S2多采样），
      单次加载模型后常驻，避免每题重新加载。

协议：stdin/stdout 逐行 JSON。
  首行输出 {"就绪": true, "路由": [...]}
  请求 {"需求": "写一个从1到100的偶数和程序"}
  响应 {"ok": true, "跳": 1, "码": "……"}
  请求 {"退出": true}  → 结束进程

依赖：venv-train（torch 2.5.1 / transformers 4.46.3 / peft 0.13.2），4bit NF4，显存约 2.1 GB
口径：AGENT-CLI-1.0 自愈链路之外的"高质旁路"，不动 ollama 默认链路。

用法：
  D:\\DevEnv\\venv-train\\Scripts\\python.exe 高质推理服务_1.0.py
"""
import contextlib
import importlib.util
import io
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
推理脚本 = os.path.join(BASE, "本地分层推理_1.0.py")


def _载模块(名, 路径):
    spec = importlib.util.spec_from_file_location(名, 路径)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _发(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if not os.path.isfile(推理脚本):
        _发({"就绪": False, "错": "找不到 %s" % 推理脚本})
        return 2

    _发({"就绪": False, "事件": "加载分层推理"})
    try:
        mod = _载模块("zhc_分层推理", 推理脚本)
        # 加载/构造期的任何打印都推到 stderr，别污染协议行
        with contextlib.redirect_stdout(sys.stderr):
            eng = mod.分层推理()
    except Exception as e:
        _发({"就绪": False, "错": "%s: %s" % (type(e).__name__, e)})
        return 3

    _发({"就绪": True, "路由": list(getattr(eng, "可用路由", []))})

    for 行 in sys.stdin:
        行 = 行.strip()
        if not 行:
            continue
        try:
            req = json.loads(行)
        except Exception:
            continue
        if req.get("退出"):
            break
        需求 = str(req.get("需求") or "")
        if not 需求.strip():
            _发({"ok": False, "跳": 0, "码": "", "错": "需求为空"})
            continue
        try:
            # 编译诊断会往 stdout 打印临时文件路径，这里整段重定向到 stderr
            with contextlib.redirect_stdout(sys.stderr):
                码, 记录 = eng.生成并升级(需求)
            _发({"ok": bool(记录 and 记录[-1].get("ok")),
                 "跳": len(记录 or []),
                 "码": 码 or ""})
        except Exception as e:
            _发({"ok": False, "跳": 0, "码": "",
                 "错": "%s: %s" % (type(e).__name__, e)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
