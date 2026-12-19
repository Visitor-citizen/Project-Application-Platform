# 停止本机全部服务（Nginx → API → worker → Redis → PostgreSQL），并移除盘符映射
. "$PSScriptRoot\lib\common.ps1"

Write-Step '停止' '停止本机全部服务'

# 标记为“主动停止”，看门狗在标记存在时不自动拉起
New-Item -ItemType File -Force -Path (Join-Path $RunDir 'autostart.paused') | Out-Null

Stop-Nginx
Stop-Managed -Name 'api'
Stop-Managed -Name 'worker'
Stop-Managed -Name 'redis'
Stop-Postgres
Remove-WebDrive

Write-Host ''
Show-ServiceTable
Write-Ok '已全部停止'
