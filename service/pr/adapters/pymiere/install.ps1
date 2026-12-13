param(
    [ValidateSet(11, 12)]
    [int] $CepVersion = 11
)

$ErrorActionPreference = 'Stop'
$bundleId = 'com.qmasingarbe.PymiereLink'
$packageUrl = 'https://raw.githubusercontent.com/qmasingarbe/pymiere/5574f171c4de861ac7201ca3ca5fbd585487b1f2/pymiere_link.zxp'
$packageHash = 'C959FD0C302C372B0DF1FFC590DC78725B031653140005DA9760E5ADA128D817'
$extensions = Join-Path $env:APPDATA 'Adobe\CEP\extensions'
New-Item -ItemType Directory -Path $extensions -Force | Out-Null
$extensions = (Resolve-Path -LiteralPath $extensions).Path
$destination = Join-Path $extensions $bundleId

if (Test-Path -LiteralPath $destination) {
    $manifestFile = Join-Path $destination 'CSXS\manifest.xml'
    [xml] $manifest = Get-Content -LiteralPath $manifestFile -Raw
    if ($manifest.ExtensionManifest.ExtensionBundleId -ne $bundleId) {
        throw "安装目录已被其他内容占用：$destination"
    }
    Write-Host "Pymiere Link 已存在：$destination"
} else {
    $cepRoot = Split-Path -Parent $extensions
    $staging = Join-Path $cepRoot ".pymiere-link-install-$([guid]::NewGuid().ToString('N'))"
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        $archive = Join-Path $staging 'pymiere_link.zip'
        Invoke-WebRequest -Uri $packageUrl -OutFile $archive -UseBasicParsing -TimeoutSec 30
        $sha256 = [System.Security.Cryptography.SHA256]::Create()
        try {
            $downloadHash = [System.BitConverter]::ToString($sha256.ComputeHash([System.IO.File]::ReadAllBytes($archive))).Replace('-', '')
        } finally {
            $sha256.Dispose()
        }
        if ($downloadHash -ne $packageHash) {
            throw 'Pymiere Link 安装包校验失败。'
        }
        $source = Join-Path $staging 'extension'
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [System.IO.Compression.ZipFile]::ExtractToDirectory($archive, $source)
        [xml] $manifest = Get-Content -LiteralPath (Join-Path $source 'CSXS\manifest.xml') -Raw
        if ($manifest.ExtensionManifest.ExtensionBundleId -ne $bundleId) {
            throw '下载包的扩展 ID 与 Pymiere Link 不一致。'
        }
        [System.IO.Directory]::Move($source, $destination)
        Write-Host "Pymiere Link 已安装到 $destination"
    } finally {
        $temporary = Get-Item -LiteralPath $staging -Force -ErrorAction SilentlyContinue
        if ($temporary.FullName -eq $staging -and $temporary.Parent.FullName -eq $cepRoot -and
            -not ($temporary.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $temporary.FullName -Recurse -Force
        }
    }
}

$registry = "HKCU:\Software\Adobe\CSXS.$CepVersion"
if (-not (Test-Path -LiteralPath $registry)) {
    New-Item -Path $registry | Out-Null
}
if ((Get-ItemPropertyValue -LiteralPath $registry -Name PlayerDebugMode -ErrorAction SilentlyContinue) -ne '1') {
    New-ItemProperty -LiteralPath $registry -Name PlayerDebugMode -PropertyType String -Value '1' -Force | Out-Null
}

Write-Host "当前用户的 CEP $CepVersion 已启用开发模式。"
if (Get-Process -Name 'Adobe Premiere Pro' -ErrorAction SilentlyContinue) {
    Write-Host '请保存当前工程并重新打开 Premiere Pro，让应用加载扩展。'
}
Write-Host '在 Premiere Pro 的「窗口 → 扩展」中确认 Pymiere Link 已出现。'
