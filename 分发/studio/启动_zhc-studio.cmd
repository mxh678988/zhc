@echo off
setlocal
set "HERE=%~dp0"

rem 内核定位顺序：同目录 > 同分发面 skill 包 > 环境变量 ZHC_BIN/ZHC_HOME > 报错
if exist "%HERE%zhc.py" (
    set "ZHC_BIN=%HERE%zhc.py"
    goto :run
)
if exist "%HERE%..\skill\laomeng-zhc\scripts\zhc.py" (
    set "ZHC_BIN=%HERE%..\skill\laomeng-zhc\scripts\zhc.py"
    goto :run
)
if defined ZHC_BIN goto :run
if defined ZHC_HOME goto :run

echo [错误] 未找到内核 zhc.py，请任选其一：
echo   1. 把 zhc.py 放到本目录（与 zhc-studio.exe 同级）
echo   2. 解压 laomeng-zhc-*.zip 后保持 studio 与 skill 同级
echo   3. 设置环境变量 ZHC_BIN 指向 zhc.py，或 ZHC_HOME 指向其所在目录
pause
exit /b 2

:run
echo 内核：%ZHC_BIN%
echo 启动 ZHC Studio ...
start "" "%HERE%zhc-studio.exe"
exit /b 0