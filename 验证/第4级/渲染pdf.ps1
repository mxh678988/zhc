# 用 Windows 自带 WinRT PdfDocument 渲染 PDF 首页为 PNG，验证真实阅读器观感
param([string]$PDF, [string]$PNG)

Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null
$ErrorActionPreference = 'Stop'

# PowerShell 5.1 不会自动投影 WinRT 类型，必须带 ContentType 显式加载
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType = WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($op, [Type]$type) {
    $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    try { $t.Wait(20000) | Out-Null }
    catch { throw ("WinRT 调用失败: " + $_.Exception.InnerException.Message) }
    if (-not $t.IsCompleted) { throw 'WinRT 等待超时' }
    return $t.Result
}

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($PDF)) ([Windows.Storage.StorageFile])
$doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
Write-Output ("页数: " + $doc.PageCount)

$page = $doc.GetPage(0)
# GetFileFromPathAsync 要求目标已存在，先落一个空文件
[System.IO.File]::WriteAllBytes($PNG, [byte[]]@())
$outFile = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($PNG)) ([Windows.Storage.StorageFile])
$stream = Await ($outFile.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)) ([Windows.Storage.Streams.IRandomAccessStream])

$opts = New-Object Windows.Data.Pdf.PdfPageRenderOptions
$opts.DestinationWidth = [uint32]1200

# RenderToStreamAsync 返回 IAsyncAction（无 Result），走 GetAwaiter 而不是 AsTask<T>
$act = $page.RenderToStreamAsync($stream, $opts)
# PS 静态解析挑不到 IAsyncAction 重载，用反射精确取 AsTask(IAsyncAction)
$asTaskAction = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'
} | Select-Object -First 1
$actT = $asTaskAction.Invoke($null, @($act))
$actT.Wait(20000) | Out-Null
$stream.Dispose()
Write-Output ("已渲染: " + $PNG)
