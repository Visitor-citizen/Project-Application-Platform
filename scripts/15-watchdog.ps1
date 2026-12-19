# 看门狗（单次检查）：由 15-watchdog-loop.ps1 每 2 分钟调用一次。
# 健康时保持安静，仅在需要恢复时写日志；用户主动停止（存在 autostart.paused）时不干预。
. "$PSScriptRoot\lib\common.ps1"

$pauseFlag = Join-Path $RunDir 'autostart.paused'
$log = Join-Path $LogDir 'watchdog.log'
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'

if (Test-Path $pauseFlag) { exit 0 }

$down = @()
if (-not (Test-Port -Port $PgPort)) { $down += 'PostgreSQL' }
if (-not (Test-Port -Port $RedisPort)) { $down += 'Redis' }
if (-not (Test-Port -Port $ApiPort)) { $down += 'API' }
if (-not (Test-Port -Port $WebPort)) { $down += 'Nginx' }

if ($down.Count -eq 0) { exit 0 }

Add-Content -LiteralPath $log -Value "$stamp 检测到停止：$($down -join '、')，开始自动恢复" -Encoding UTF8
try {
    $output = & (Join-Path $PSScriptRoot '12-start-all.ps1') 2>&1 | Out-String
    Add-Content -LiteralPath $log -Value $output -Encoding UTF8
    Add-Content -LiteralPath $log -Value "$stamp 自动恢复完成" -Encoding UTF8
} catch {
    Add-Content -LiteralPath $log -Value "$stamp 自动恢复失败：$($_.Exception.Message)" -Encoding UTF8
}
