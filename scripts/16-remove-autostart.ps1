# 取消开机自启与看门狗
. "$PSScriptRoot\lib\common.ps1"

Write-Step '自启' '取消开机自启与看门狗'

$startupDir = [Environment]::GetFolderPath('Startup')
foreach ($name in @('科创项目申报辅助平台.lnk', '科创项目申报辅助平台.cmd')) {
    $path = Join-Path $startupDir $name
    if (Test-Path $path) { Remove-Item $path -Force; Write-Ok "已移除启动项 $name" }
}

foreach ($name in @('Jinpei-Platform-Start', 'Jinpei-Platform-Watchdog')) {
    if (schtasks.exe /query /tn $name 2>$null) {
        & schtasks.exe /delete /tn $name /f 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { Write-Ok "已删除计划任务 $name" }
    }
}

$autoDir = Join-Path $RuntimeDir 'autostart'
if (Test-Path $autoDir) { Remove-Item $autoDir -Recurse -Force; Write-Ok '已清理 runtime\autostart' }

# 结束常驻看门狗进程
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.CommandLine -match 'watchdog-loop' } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Ok "已结束看门狗进程 $($_.ProcessId)"
    }

Write-Ok '完成（服务本身不受影响，仍可用 启动网站.cmd 手动启动）'
