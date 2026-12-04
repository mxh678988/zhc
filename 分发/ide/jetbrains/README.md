# JetBrains 系接入说明（ZHC 语法着色）

适用：IntelliJ IDEA / PyCharm / WebStorm / CLion / GoLand / Rider（2021.3+）

JetBrains 原生不支持自定义语言插件，但内置 **TextMate Bundle** 导入，足以获得完整语法着色。
如需诊断与补全，请在 VS Code 中使用 `laomeng.zhc-chinese-language`。

## 一、打包 TextMate Bundle

TextMate Bundle 是一个特定结构的目录（或 `.jar`）：

```
ZHC.tmBundle/
├── info.plist
└── Syntaxes/
    └── ZHC.tmLanguage
```

`info.plist` 内容：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>name</key><string>ZHC</string>
  <key>uuid</key><string>7F3A9C21-4B6E-4D2A-9E18-A1B2C3D4E5F6</string>
</dict>
</plist>
```

`Syntaxes/ZHC.tmLanguage` 即本目录上一级的 `textmate/ZHC.tmLanguage.json`（内容原样，扩展名可保留 `.json`）。

## 二、导入

1. `Settings / Preferences` → `Editor` → `TextMate Bundles`
2. 点 `+`，选择 `ZHC.tmBundle` 目录
3. 列表中出现 `ZHC` 且勾选状态为启用
4. 打开任意 `.zc` 文件，右下角状态栏出现 `ZHC` 即为生效

## 三、关联文件类型

若不是自动识别：`Settings` → `Editor` → `File Types` → 选中 `ZHC` → `+` 添加 `*.zc`。

## 四、配色

作用域采用 TextMate 通用命名，继承当前主题配色，通常无需额外配置。若某些元素偏淡，
在 `Editor → Color Scheme → 语言默认值 → ZHC` 中单独调深 `storage.type.zhc` 与
`keyword.control.decl.zhc` 即可。

## 五、已知限制

- 只有着色，无括号补全、无诊断、无补全、无跳转。
- `entity.name.function.zhc` 依赖 Oniguruma 正则的回溯断言；JetBrains 的 TextMate 实现对该特性支持不完整，函数名可能不着色，不影响其余 token。
- 一个 Bundle 目录内可放多份 `*.tmLanguage`，后续增补 Markdown 代码块注入（`zhc` 代码围栏）时放同一 Bundle 即可。
