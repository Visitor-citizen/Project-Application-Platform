# 第 4 步 · 初始化业务库与首个账号（对应服务器部署手册 §4）
# 演示库 innovation：init-db + seed-demo（14 个项目、7 份申报书、7 个订单）
# 正式库 innovation_prod：init-db + 创建管理员（等价于 create-admin）
param(
    [switch]$ProductionOnly
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '4/7' '初始化业务库与首个账号'

$envMap = Read-EnvFile -Path $EnvFile
if (-not $envMap['DATABASE_URL']) { throw '缺少 backend\.env，请先执行 03-configure-env.ps1' }
$state = Get-State
$demoPassword = $envMap['DEMO_PASSWORD']
if (-not $demoPassword -or $demoPassword.Length -lt 8) { throw 'demo 密码缺失或不足 8 位，请检查 .env 的 DEMO_PASSWORD' }

Push-Location $BackendDir
try {
    if (-not $ProductionOnly) {
        Write-Host '  · 演示库：python -m app.manage init-db'
        & $PythonExe -m app.manage init-db
        if ($LASTEXITCODE -ne 0) { throw 'init-db 失败' }

        Write-Host '  · 核对表结构'
        & $PythonExe -m local_runtime.check_tables
        if ($LASTEXITCODE -ne 0) { throw '表结构核对失败' }

        Write-Host '  · 演示库：python -m app.manage seed-demo'
        & $PythonExe -m app.manage seed-demo
        if ($LASTEXITCODE -ne 0) { throw 'seed-demo 失败（演示数据只可写入空业务库）' }
    }

    # ---------- 正式库 ----------
    $prodUrl = $envMap['DATABASE_URL'] -replace "/$($state.demoDatabase)(\?|$)", "/$($state.prodDatabase)`$1"
    Write-Host "  · 正式库：$($state.prodDatabase)（init-db + 管理员）"
    $previous = $env:DATABASE_URL
    $env:DATABASE_URL = $prodUrl
    try {
        & $PythonExe -m app.manage init-db
        if ($LASTEXITCODE -ne 0) { throw '正式库 init-db 失败' }
        & $PythonExe -m local_runtime.check_tables
        if ($LASTEXITCODE -ne 0) { throw '正式库表结构核对失败' }
        & $PythonExe -m local_runtime.create_admin --account $state.adminAccount --name '平台管理员' --password $state.prodAdminPassword
        if ($LASTEXITCODE -ne 0) { throw '正式库管理员创建失败' }
    } finally {
        if ($previous) { $env:DATABASE_URL = $previous } else { Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue }
    }
} finally { Pop-Location }

Write-Ok '第 4 步完成'
Write-Host ''
Write-Host '  演示库账号（密码均为 .env 中的 DEMO_PASSWORD）：' -ForegroundColor Cyan
Write-Host '    researcher / consultant / admin'
Write-Host "  正式库管理员：$($state.adminAccount)（密码见 runtime\state.json 的 prodAdminPassword）"
