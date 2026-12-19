# 日常启动：不重建数据库、不重新安装依赖，只确保 PostgreSQL / Redis / worker / API / Nginx 在运行
param([switch]$EnableHttps)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '启动' '启动本机全部服务'

# 手动/登录启动时清除“主动停止”标记，恢复看门狗守护
Remove-Item (Join-Path $RunDir 'autostart.paused') -Force -ErrorAction SilentlyContinue

if (-not (Test-Path $PythonExe)) { throw '缺少虚拟环境，请先执行 scripts\deploy-all.ps1 完成首次部署' }
if (-not (Start-Postgres)) { throw 'PostgreSQL 启动失败' }

if (-not (Test-Port -Port $RedisPort)) {
    Start-Managed -Name 'redis' -FilePath $PythonExe -Arguments @('-m', 'local_runtime.session_store', '--port', "$RedisPort") `
        -WorkDir $BackendDir -Port $RedisPort | Out-Null
    if (-not (Wait-Port -Port $RedisPort -TimeoutSec 30 -Name 'Redis 会话存储')) { throw 'Redis 启动失败' }
} else { Write-Warn "Redis 已在 127.0.0.1:$RedisPort 运行" }

& (Join-Path $PSScriptRoot '05-start-services.ps1')
if ($EnableHttps) {
    & (Join-Path $PSScriptRoot '06-setup-web.ps1') -EnableHttps
} else {
    & (Join-Path $PSScriptRoot '06-setup-web.ps1')
}

Write-Host ''
Show-ServiceTable
Write-Host ''
Write-Host "  平台地址：http://127.0.0.1:$WebPort" -ForegroundColor White
