# 查看本机服务状态与入口
. "$PSScriptRoot\lib\common.ps1"

Write-Step '状态' '科创项目申报辅助平台 · 本机运行状态'
Show-ServiceTable

Write-Host ''
if (Test-Port -Port $ApiPort) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/api/health" -TimeoutSec 3
        Write-Ok "/api/health → status=$($health.status)"
    } catch { Write-Fail "API 端口在监听但健康检查失败：$($_.Exception.Message)" }
}

if (Test-Port -Port $WebPort) {
    try {
        $portal = Invoke-RestMethod -Uri "http://127.0.0.1:$WebPort/api/portal" -TimeoutSec 5
        Write-Ok "经前端入口读取门户：项目 $($portal.projects.Count) 个，政策 $($portal.policies.Count) 条，公告 $($portal.announcements.Count) 条"
    } catch { Write-Fail "前端入口调用 /api/portal 失败：$($_.Exception.Message)" }
}

$envMap = Read-EnvFile -Path $EnvFile
if ($envMap['DEMO_PASSWORD']) {
    Write-Host ''
    Write-Host "  演示账号：researcher / consultant / admin（密码 $($envMap['DEMO_PASSWORD'])）"
}
$state = Get-State
if ($state) {
    Write-Host "  正式库管理员：$($state.adminAccount) / $($state.prodAdminPassword)"
}
Write-Host "  日志目录：$LogDir"
Write-Host "  停止服务：scripts\10-stop-all.ps1"
