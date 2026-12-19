# 配置开机自启（当前用户，无需管理员权限）
#   1) 生成 ASCII 编码的隐藏启动器 runtime\autostart\start.vbs
#      （VBS 用相对路径定位项目，避免中文路径在 ANSI 下的编码问题）
#   2) 在“启动”文件夹放一个 Unicode 快捷方式，登录 Windows 时自动执行
#   3) 同时启动常驻看门狗，每 2 分钟巡检，服务停止自动拉起
param(
    [switch]$StartNow
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '自启' '配置开机自启与看门狗'

$autoDir = Join-Path $RuntimeDir 'autostart'
New-Item -ItemType Directory -Force -Path $autoDir | Out-Null
$vbs = Join-Path $autoDir 'start.vbs'

$vbsContent = @'
' 由 scripts\14-setup-autostart.ps1 生成：隐藏窗口启动平台服务与看门狗（纯 ASCII，避免编码问题）
Dim fso, shell, root
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName)))
shell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & fso.BuildPath(root, "scripts\12-start-all.ps1") & """", 0, False
shell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & fso.BuildPath(root, "scripts\15-watchdog-loop.ps1") & """", 0, False
'@
[System.IO.File]::WriteAllText($vbs, $vbsContent, (New-Object System.Text.ASCIIEncoding))
Write-Ok "已生成隐藏启动器：$vbs"

# 旧的 .cmd 启动项（编码不安全）直接清理
$startupDir = [Environment]::GetFolderPath('Startup')
$oldCmd = Join-Path $startupDir '科创项目申报辅助平台.cmd'
if (Test-Path $oldCmd) { Remove-Item $oldCmd -Force; Write-Warn '已移除旧的 .cmd 启动项' }

$lnkPath = Join-Path $startupDir '科创项目申报辅助平台.lnk'
$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($lnkPath)
$shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
$shortcut.Arguments = "`"$vbs`""
$shortcut.WorkingDirectory = $PlatformRoot
$shortcut.WindowStyle = 7
$shortcut.Description = '启动科创项目申报辅助平台（服务 + 看门狗）'
$shortcut.Save()
Write-Ok "已写入启动文件夹快捷方式：$lnkPath"

# 早期尝试过的计划任务在非管理员环境会被系统置为禁用，存在则清理
foreach ($name in @('Jinpei-Platform-Start', 'Jinpei-Platform-Watchdog')) {
    if (schtasks.exe /query /tn $name 2>$null) {
        & schtasks.exe /delete /tn $name /f 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { Write-Warn "已清理无效的计划任务 $name" }
    }
}

if ($StartNow) {
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create `
        -Arguments @{ CommandLine = "wscript.exe `"$vbs`"" }
    if ($r.ReturnValue -eq 0) { Write-Ok "已在独立进程树中启动（PID $($r.ProcessId)）" }
    else { Write-Fail "启动失败，ReturnValue=$($r.ReturnValue)" }
}

Write-Host ''
Write-Host '  已启用：' -ForegroundColor Cyan
Write-Host '    · 登录 Windows 后自动启动平台（约 15 秒）'
Write-Host '    · 常驻看门狗每 2 分钟巡检，服务停止自动拉起'
Write-Host '    · 主动执行 停止网站.cmd 后看门狗暂停，再次启动后恢复'
Write-Host "    · 看门狗日志：$LogDir\watchdog.log"
Write-Host '    · 取消自启：scripts\16-remove-autostart.ps1'
