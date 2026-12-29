# laomeng-zhc-agent

老孟中文编程（ZHC）**智能体身份** Agent Skill。给自动化运行环境用的 ZHC 接入包：
语言服务、编译调度、桥后端与合规红线。

> **平台版不含 `assets/` 图片**：SkillHub 上传通道只接收文本文件，PNG 等二进制会被静默过滤，页面图标由技能「图标」字段单独承载；横版组合标仅本地分发与 ClawHub 渠道提供。

## 这是什么

ZHC 生态有两套对外身份，共用同一份语言内核：

| 包 | 身份 | 面向 |
|---|---|---|
| `laomeng-zhc` | 语言身份 | 想写中文代码的人与模型 |
| `laomeng-zhc-agent` | 智能体身份 | 想把 ZHC 接进自动化流程的智能体与编辑器 |

本包是后者：它假定你要**驱动** ZHC，而不是**阅读** ZHC。

## 结构

```
laomeng-zhc-agent/
├── SKILL.md                       入口，含身份边界与红线
├── README.md                      本文件
├── LICENSE.txt
├── assets/                        标志（带朱点，智能体版）
├── references/
│   ├── 快速参考.md                 关键字 44 / 保留词 77 / 类型 11 / 内置 44 / 错误码 39
│   ├── 契约_1.8_全量参考.md                语言面契约（历史）
│   ├── 契约_1.9_全量参考.md                语言面契约（现行）
│   ├── 错误码表_E_1.5.md           E001~E2xx 全码位
│   ├── LSP协议.md                  语言服务方法与排障
│   ├── 桥报文协议.md               桥的请求/响应/降级规则
│   └── 智能体工作流.md             从探测到出产物的完整序列
└── scripts/
    ├── zhc.py                      语言内核（225415 B，单文件无依赖）
    ├── zhc_lsp.py                  语言服务（LSP over stdio）
    ├── 桥/zhc_bridge.py            Office / 网页产物桥
    ├── run_noos.js                 无操作系统环境运行垫片
    └── 示例/                       基础.zc.txt / 语法骨架.zc.txt / 导出表格.zc.txt

# 示例源码在本分发包内统一以 .zc.txt 存放（发布平台文件后缀白名单限制），
# 内容与 .zc 逐字节相同，使用前把扩展名改回 .zc 即可编译运行。
```

## 三分钟验证

要求 Python 3.8+，无需第三方依赖。

```bash
python -X utf8 scripts/zhc.py --api
python -X utf8 scripts/zhc.py scripts/示例/基础.zc --诊断
python -X utf8 scripts/zhc.py scripts/示例/基础.zc --run
```

第三条应打印 `1 到 100 之和是 5050`。

起语言服务：

```bash
python -X utf8 scripts/zhc_lsp.py --stdio
```

## 硬约束（踩过的坑）

- 函数参数必须 `名:类型`，否则 `E014`。
- 语言没有 `break` / `continue`，`结束循环` 会 `E202`。
- `zhc.py` 与 `zhc_lsp.py` 必须同级，否则 LSP 起不来。
- 桥必须在 `桥/` 子目录，路径编译期烧入；换机器需重编译或设 `ZHC_BRIDGE_HOME`。
- 一切命令加 `-X utf8`，否则中文乱码。

## 版本

- Skill 版本 1.0.30（2026-12-28，自 1.0.5 起与完整包同号）
- 语言面契约 ZHC-LANG-2.6，智能体契约 ZHC-AGENT-1.3，协议面 ZHC-LSP-1.0
- Office 契约 OFFICE-WEB 2.4
- 冻结日 2026-12-28

## 许可

内核与标志体系归 BY LAOMENG 网络工作室，详见 `LICENSE.txt`。
字标字体 Noto Sans SC（SIL OFL 1.1）。
