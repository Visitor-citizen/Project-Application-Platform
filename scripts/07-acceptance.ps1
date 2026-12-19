# 第 7 步 · 从外到内验收（对应服务器部署手册 §7）
# 通过前端入口（http://127.0.0.1:8080）逐项验证：健康、门户、深链接、会话、异步事件、权限边界。
# 生成 验收报告.md 与 runtime\logs\acceptance.json。
param(
    [string]$Base = ''
)

. "$PSScriptRoot\lib\common.ps1"

if (-not $Base) { $Base = "http://127.0.0.1:$WebPort" }

Write-Step '7/7' '从外到内验收'

$envMap = Read-EnvFile -Path $EnvFile
if (-not $envMap['DEMO_PASSWORD']) { throw '缺少 .env 中的 DEMO_PASSWORD' }
$state = Get-State
$jsonPath = Join-Path $LogDir 'acceptance.json'

$env:DEMO_PASSWORD = $envMap['DEMO_PASSWORD']
Push-Location $BackendDir
try {
    & $PythonExe -m local_runtime.acceptance --base $Base --json $jsonPath
    $code = $LASTEXITCODE
} finally { Pop-Location }

if (-not (Test-Path $jsonPath)) { throw '验收脚本未生成结果文件' }
$result = Get-Content -LiteralPath $jsonPath -Raw -Encoding UTF8 | ConvertFrom-Json

# ---------- 生成验收报告 ----------
$report = Join-Path $PlatformRoot '验收报告.md'
$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine('# 科创项目申报辅助平台 · 本机部署验收报告')
[void]$sb.AppendLine('')
[void]$sb.AppendLine('> 由 `scripts\07-acceptance.ps1` 自动生成，对应《服务器部署手册》第 7 节。')
[void]$sb.AppendLine('')
[void]$sb.AppendLine("| 项目 | 值 |")
[void]$sb.AppendLine('| --- | --- |')
[void]$sb.AppendLine("| 验收时间 | $($result.checkedAt) |")
[void]$sb.AppendLine("| 前端入口 | $($result.base) |")
[void]$sb.AppendLine("| 验收结果 | $($result.passed)/$($result.total) 项通过 |")
[void]$sb.AppendLine("| 数据库 | PostgreSQL 18（127.0.0.1:5433 / innovation） |")
[void]$sb.AppendLine("| 会话存储 | Redis 协议服务（127.0.0.1:6379，逻辑库 2） |")
[void]$sb.AppendLine("| 异步事件 | outbox → event_activity（local_runtime.relay） |")
[void]$sb.AppendLine('')
[void]$sb.AppendLine('| # | 检查项 | 结果 | 明细 |')
[void]$sb.AppendLine('| --- | --- | --- | --- |')
$index = 0
foreach ($item in $result.checks) {
    $index++
    $mark = if ($item.ok) { '通过' } else { '**失败**' }
    $detail = ($item.detail -replace '\|', '/')
    [void]$sb.AppendLine("| $index | $($item.name) | $mark | $detail |")
}
[void]$sb.AppendLine('')
[void]$sb.AppendLine('## 业务数据')
[void]$sb.AppendLine('')
[void]$sb.AppendLine('| 实体 | 数量 |')
[void]$sb.AppendLine('| --- | --- |')
foreach ($key in $result.counts.PSObject.Properties.Name) {
    [void]$sb.AppendLine("| $key | $($result.counts.$key) |")
}
[void]$sb.AppendLine('')
[void]$sb.AppendLine('## 手工复核入口')
[void]$sb.AppendLine('')
[void]$sb.AppendLine('- 管理员：`/admin/dashboard`、`/admin/tech`、`/api/manage/governance`')
[void]$sb.AppendLine('- 科研端：`/researcher/home`（项目、草稿、待办）')
[void]$sb.AppendLine('- 咨询师：`/consultant/dashboard`（服务订单）')
[void]$sb.AppendLine('- 接口文档：`/api/docs`')
[void]$sb.AppendLine('')
[void]$sb.AppendLine('账号：' + $state.adminAccount + '（演示库，密码取 backend\.env 的 DEMO_PASSWORD）；正式库管理员密码取 runtime\state.json 的 prodAdminPassword。')
[System.IO.File]::WriteAllText($report, $sb.ToString(), (New-Object System.Text.UTF8Encoding($false)))
Write-Ok "验收报告已生成：$report"

if ($code -ne 0) {
    Write-Fail "验收未全部通过（$($result.passed)/$($result.total)），请查看报告与 runtime\logs 下的服务日志。"
    exit 1
}
Write-Ok "第 7 步完成：$($result.passed)/$($result.total) 项全部通过"
