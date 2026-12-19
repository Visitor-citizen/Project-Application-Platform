# 一键部署：按《服务器部署手册》顺序执行 1 → 7 步
# 用法：powershell -ExecutionPolicy Bypass -File scripts\deploy-all.ps1
param(
    [switch]$EnableHttps,
    [switch]$SkipAcceptance
)

. "$PSScriptRoot\lib\common.ps1"

$started = Get-Date
Write-Host ''
Write-Host '科创项目申报辅助平台 · 本机（Windows）一键部署' -ForegroundColor Cyan
Write-Host "输出目录：$PlatformRoot"

& (Join-Path $PSScriptRoot '01-install-deps.ps1')
& (Join-Path $PSScriptRoot '02-setup-runtime.ps1')
& (Join-Path $PSScriptRoot '03-configure-env.ps1')
& (Join-Path $PSScriptRoot '04-init-data.ps1')
& (Join-Path $PSScriptRoot '05-start-services.ps1')
if ($EnableHttps) {
    & (Join-Path $PSScriptRoot '06-setup-web.ps1') -EnableHttps
} else {
    & (Join-Path $PSScriptRoot '06-setup-web.ps1')
}
if (-not $SkipAcceptance) {
    & (Join-Path $PSScriptRoot '07-acceptance.ps1')
}

Write-Host ''
Write-Host ("=" * 72) -ForegroundColor Green
Write-Host '  部署完成' -ForegroundColor Green
Write-Host ("=" * 72) -ForegroundColor Green
Show-ServiceTable
$state = Get-State
$envMap = Read-EnvFile -Path $EnvFile
Write-Host ''
Write-Host "  访问地址：http://127.0.0.1:$WebPort" -ForegroundColor White
Write-Host '  演示账号：researcher / consultant / admin'
Write-Host "  演示密码：$($envMap['DEMO_PASSWORD'])（同时记录在 app\backend\.env）"
Write-Host "  正式库管理员：$($state.adminAccount) / $($state.prodAdminPassword)"
Write-Host ''
Write-Host "  耗时：$([math]::Round(((Get-Date) - $started).TotalMinutes, 1)) 分钟"
