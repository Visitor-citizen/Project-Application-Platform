# 看门狗循环：登录后常驻，每 2 分钟检查一次，服务停止则自动拉起。
# 单实例：用命名互斥量避免重复运行；日志见 runtime\logs\watchdog.log
$ErrorActionPreference = 'Continue'

$created = $false
$mutex = New-Object System.Threading.Mutex($true, 'Local\JinpeiInnovationWatchdog', [ref]$created)
if (-not $created) { exit 0 }  # 已有实例在运行

Start-Sleep -Seconds 60  # 给登录时的首次启动留出时间，避免并发重复启动

while ($true) {
    try { & (Join-Path $PSScriptRoot '15-watchdog.ps1') } catch { }
    Start-Sleep -Seconds 120
}
