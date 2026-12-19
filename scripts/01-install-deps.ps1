# 第 1 步 · 准备运行环境并构建源码（对应服务器部署手册 §1）
# 本机：Python 3.12 + Node.js 22.x 已就绪；本步骤建立 venv、安装后端依赖、构建前端静态文件。
param(
    [string]$PipIndex = 'https://pypi.tuna.tsinghua.edu.cn/simple',
    [switch]$Force
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '1/7' '准备运行环境并构建源码'

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { throw '未找到 python，请安装 Python 3.12 并加入 PATH。' }
$pyVersion = (& $python.Source -c "import sys;print('%d.%d.%d' % sys.version_info[:3])").Trim()
if ([version]$pyVersion -lt [version]'3.12') { throw "需要 Python 3.12 及以上，当前 $pyVersion" }

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { throw '未找到 node，请安装 Node.js 22.12 及以上版本。' }
$nodeVersion = (& $node.Source --version).Trim().TrimStart('v')
if ([version]$nodeVersion -lt [version]'22.12') { Write-Warn "Node.js 版本 $nodeVersion 低于手册建议的 22.12，继续尝试" }
Write-Ok "Python $pyVersion，Node.js $nodeVersion"

if (-not (Test-Path $PythonExe) -or $Force) {
    Write-Host '  · 创建 Python 虚拟环境 backend\.venv'
    & $python.Source -m venv (Join-Path $BackendDir '.venv')
    if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败' }
}
Write-Host '  · 安装后端依赖 requirements.txt'
$pipOut = & $PythonExe -m pip install --disable-pip-version-check --no-input --retries 5 --timeout 60 `
    -i $PipIndex -r (Join-Path $BackendDir 'requirements.txt') 2>&1
$pipCode = $LASTEXITCODE
if ($pipCode -ne 0) {
    $pipOut | Select-Object -Last 15 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    throw '后端依赖安装失败，请检查 pip 源网络。'
}
$check = & $PythonExe -m pip check 2>&1
$checkCode = $LASTEXITCODE
Write-Host "    $check"
if ($checkCode -ne 0) { throw '依赖一致性检查未通过（pip check）' }
Write-Ok '后端依赖安装完成，pip check 通过'

$npm = Join-Path (Split-Path $node.Source -Parent) 'npm.cmd'
if (-not (Test-Path $npm)) { $npm = 'npm.cmd' }
$env:npm_config_cache = Join-Path $RuntimeDir 'npm-cache'

Push-Location $FrontendDir
try {
    if (-not (Test-Path (Join-Path $FrontendDir 'node_modules')) -or $Force) {
        Write-Host '  · 安装前端依赖 npm ci --include=dev'
        $npmOut = & $npm ci --include=dev --no-audit --no-fund 2>&1
        if ($LASTEXITCODE -ne 0) {
            $npmOut | Select-Object -Last 15 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
            throw 'npm ci 失败'
        }
    } else {
        Write-Warn 'frontend\node_modules 已存在，跳过 npm ci（-Force 可强制重建）'
    }
    if (-not (Test-Path (Join-Path $DistDir 'index.html')) -or $Force) {
        Write-Host '  · 构建前端 npm run build'
        $buildOut = & $npm run build 2>&1
        if ($LASTEXITCODE -ne 0) {
            $buildOut | Select-Object -Last 20 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
            throw 'npm run build 失败'
        }
        $buildOut | Select-Object -Last 6 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    } else {
        Write-Warn 'frontend\dist 已存在，跳过构建（-Force 可强制重建）'
    }
} finally { Pop-Location }

if (-not (Test-Path (Join-Path $DistDir 'index.html'))) { throw '构建后缺少 frontend\dist\index.html' }
$assets = Get-ChildItem (Join-Path $DistDir 'assets') -File -ErrorAction SilentlyContinue
Write-Ok "前端构建完成：dist\index.html + assets\（$($assets.Count) 个资源文件）"

$state = Get-State
if (-not $state) { $state = [pscustomobject]@{} }
$state | Add-Member -NotePropertyName python -NotePropertyValue $pyVersion -Force
$state | Add-Member -NotePropertyName node -NotePropertyValue $nodeVersion -Force
Save-State $state

Write-Ok '第 1 步完成'
