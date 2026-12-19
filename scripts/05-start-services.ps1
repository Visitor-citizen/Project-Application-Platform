# 第 5 步 · 启动并托管 worker 与 API（对应服务器部署手册 §5）
# 服务器用两个 systemd 单元；本机用后台进程 + PID 文件 + 日志目录同等托管：
#   worker  → python -m local_runtime.relay（事件转发，替代 app.worker 的 RabbitMQ 传输层）
#   API     → python -m uvicorn app.main:app --host 127.0.0.1 --port 8103
param(
    [switch]$WorkerOnly,
    [switch]$ApiOnly
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '5/7' '启动并托管 worker 与 API'

if (-not (Test-Path $EnvFile)) { throw '缺少 backend\.env，请先执行第 3 步' }
if (-not (Start-Postgres)) { throw 'PostgreSQL 未就绪' }
if (-not (Test-Port -Port $RedisPort)) { throw 'Redis 未就绪，请先执行第 2 步' }

if (-not $ApiOnly) {
    $worker = Start-Managed -Name 'worker' -FilePath $PythonExe `
        -Arguments @('-m', 'local_runtime.relay') -WorkDir $BackendDir -Port ''
    Start-Sleep -Seconds 2
    $err = Join-Path $LogDir 'worker.err.log'
    if ((Test-Path $err) -and (Get-Content $err -Raw) -match 'Traceback') {
        Write-Fail 'worker 启动异常，日志：runtime\logs\worker.err.log'
        Get-Content $err -Tail 15
        throw '事件转发 worker 启动失败'
    }
    Write-Ok 'worker 已托管（事件转发：outbox → event_activity）'
}

if (-not $WorkerOnly) {
    Start-Managed -Name 'api' -FilePath $PythonExe `
        -Arguments @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$ApiPort",
                     '--proxy-headers', '--forwarded-allow-ips=127.0.0.1') -WorkDir $BackendDir -Port $ApiPort | Out-Null
    if (-not (Wait-Port -Port $ApiPort -TimeoutSec 60 -Name 'API')) {
        Write-Fail 'API 启动失败，日志：runtime\logs\api.err.log'
        Get-Content (Join-Path $LogDir 'api.err.log') -Tail 20 -ErrorAction SilentlyContinue
        throw 'API 启动失败'
    }
    $health = $null
    for ($i = 0; $i -lt 20; $i++) {
        try { $health = Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/api/health" -TimeoutSec 3; break } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $health -or $health.status -ne 'ok') { throw '/api/health 未返回 ok' }
    Write-Ok "健康检查 /api/health → status=$($health.status)"
}

Write-Ok '第 5 步完成'
