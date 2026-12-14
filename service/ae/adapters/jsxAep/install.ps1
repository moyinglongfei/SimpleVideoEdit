param(
    [ValidateSet(11, 12)]
    [int] $CepVersion = 11
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'cep'
$manifestFile = Join-Path $source 'CSXS\manifest.xml'
[xml] $manifest = Get-Content -LiteralPath $manifestFile -Raw
$bundleId = $manifest.ExtensionManifest.ExtensionBundleId
if ($bundleId -ne 'com.simplevideoedit.aelink') {
    throw 'AE Link 的扩展清单缺少正确的扩展 ID。'
}
$destination = Join-Path $env:APPDATA "Adobe\CEP\extensions\$bundleId"

New-Item -ItemType Directory -Path $destination -Force | Out-Null
foreach ($entry in Get-ChildItem -LiteralPath $source -Force) {
    Copy-Item -LiteralPath $entry.FullName -Destination $destination -Recurse -Force
}

$registry = "HKCU:\Software\Adobe\CSXS.$CepVersion"
if (-not (Test-Path -LiteralPath $registry)) {
    New-Item -Path $registry | Out-Null
}
if ((Get-ItemPropertyValue -LiteralPath $registry -Name PlayerDebugMode -ErrorAction SilentlyContinue) -ne '1') {
    New-ItemProperty -LiteralPath $registry -Name PlayerDebugMode -PropertyType String -Value '1' -Force | Out-Null
}

Write-Host "AE Link 已安装到 $destination"
Write-Host "当前用户的 CEP $CepVersion 已启用开发模式。"
if (Get-Process -Name AfterFX -ErrorAction SilentlyContinue) {
    Write-Host '请保存当前工程并重启 After Effects，让应用加载新版 AE Link。'
}
Write-Host 'AE Link 配置为在 After Effects 启动或激活时于后台加载。可用 ae_start_app 检查 bridge_ready。'
