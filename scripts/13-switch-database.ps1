# 切换业务库：demo（演示数据）/ prod（正式空库 + 管理员）
# 对应服务器部署手册第 4 节的两种初始化方式；切换后重启 API 与 worker。
param(
    [Parameter(Mandatory = $true)][ValidateSet('demo', 'prod')][string]$Target
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '数据库' "切换业务库到 $Target"

$state = Get-State
if (-not $state) { throw '缺少 runtime\state.json，请先完成首次部署' }
$envMap = Read-EnvFile -Path $EnvFile
if (-not $envMap['DATABASE_URL']) { throw '缺少 backend\.env' }

$database = if ($Target -eq 'demo') { $state.demoDatabase } else { $state.prodDatabase }
$url = $envMap['DATABASE_URL'] -replace '/[^/?]+(\?|$)', "/$database`$1"
if ($url -eq $envMap['DATABASE_URL'] -and $envMap['DATABASE_URL'] -notmatch "/$database(\?|$)") {
    throw "无法从 DATABASE_URL 解析数据库名：$($envMap['DATABASE_URL'])"
}

$lines = [System.IO.File]::ReadAllLines($EnvFile, [System.Text.Encoding]::UTF8)
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match '^DATABASE_URL=') { $lines[$i] = "DATABASE_URL=$url" }
}
[System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
Write-Ok "backend\.env 已指向数据库 $database"

Stop-Managed -Name 'api' | Out-Null
Stop-Managed -Name 'worker' | Out-Null
& (Join-Path $PSScriptRoot '05-start-services.ps1')

Write-Host ''
if ($Target -eq 'demo') {
    Write-Host "  演示库账号：researcher / consultant / admin（密码 = .env 的 DEMO_PASSWORD）"
} else {
    Write-Host "  正式库管理员：$($state.adminAccount)（密码 = runtime\state.json 的 prodAdminPassword）"
}
Write-Ok '切换完成'
