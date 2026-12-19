# 第 2 步 · 准备数据库、会话存储和消息队列（对应服务器部署手册 §2）
# 本机落地方式：
#   PostgreSQL  —— 用本机 PostgreSQL 18 的二进制，在 runtime\pgsql-data 初始化平台独立实例（127.0.0.1:5433）
#   Redis       —— local_runtime.session_store（fakeredis 的 RESP 服务端，Redis 7 命令集，127.0.0.1:6379）
#   RabbitMQ    —— 本机不装 Erlang/AMQP，改用 local_runtime.relay 承担 outbox → activity 的发布/消费
param(
    [string]$NginxVersion = '1.27.4'
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '2/7' '准备数据库、会话存储和消息队列'

if (-not (Test-Path $PythonExe)) { throw '缺少 Python 虚拟环境，请先执行 01-install-deps.ps1' }

$state = Get-State
if (-not $state) { $state = [pscustomobject]@{} }
$defaults = [ordered]@{
    pgPort          = $PgPort
    redisPort       = $RedisPort
    apiPort         = $ApiPort
    webPort         = $WebPort
    demoDatabase    = 'innovation'
    prodDatabase    = 'innovation_prod'
    rabbitVhost     = 'innovation'
    adminAccount    = 'admin'
    createdAt       = (Get-Date).ToString('s')
}
foreach ($key in $defaults.Keys) {
    if ($state.PSObject.Properties.Name -notcontains $key) {
        $state | Add-Member -NotePropertyName $key -NotePropertyValue $defaults[$key]
    }
}
# 密码只在首次生成，重复执行不会改变已有数据库、.env 与账号
foreach ($key in @('pgPassword', 'demoPassword', 'prodAdminPassword')) {
    if (-not $state.$key) {
        $length = if ($key -eq 'pgPassword') { 20 } else { 16 }
        $state | Add-Member -NotePropertyName $key -NotePropertyValue (New-StrongPassword $length) -Force
    }
}
if ($state.PSObject.Properties.Name -notcontains 'redisPassword') {
    $state | Add-Member -NotePropertyName redisPassword -NotePropertyValue ''
}

# ---------- Nginx（前端入口，第 6 步使用） ----------
if (-not (Test-Path (Join-Path $NginxDir 'nginx.exe'))) {
    Write-Host "  · 下载 Nginx for Windows $NginxVersion"
    $zip = Join-Path $DownloadDir "nginx-$NginxVersion.zip"
    if (-not (Test-Path $zip)) {
        & curl.exe -L --retry 3 --max-time 300 -s -S -o $zip "https://nginx.org/download/nginx-$NginxVersion.zip"
        if ($LASTEXITCODE -ne 0) { throw 'nginx 下载失败，请检查网络。' }
    }
    Expand-Archive -Path $zip -DestinationPath $NginxDir -Force
    $nested = Get-ChildItem $NginxDir -Directory | Select-Object -First 1
    if ($nested -and (Test-Path (Join-Path $nested.FullName 'nginx.exe'))) {
        Get-ChildItem $nested.FullName -Force | Move-Item -Destination $NginxDir -Force
        Remove-Item $nested.FullName -Recurse -Force
    }
    Write-Ok 'Nginx 已就绪（runtime\nginx）'
} else { Write-Warn 'Nginx 已存在，跳过下载' }

# ---------- PostgreSQL 平台独立实例 ----------
$pgBin = Get-PgBin
Write-Ok "使用 PostgreSQL 二进制：$pgBin"

if (-not (Test-Path (Join-Path $DataDir 'PG_VERSION'))) {
    Write-Host "  · 初始化平台独立数据目录 $DataDir"
    & (Join-Path $pgBin 'initdb.exe') -D $DataDir -U postgres -A trust -E UTF8 --locale=C 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'initdb 失败' }
    Write-Ok '数据目录初始化完成（仅监听 127.0.0.1:5433）'
} else { Write-Warn 'PostgreSQL 数据目录已存在，保留现有数据' }

if (-not (Start-Postgres)) { throw 'PostgreSQL 启动失败，请查看 runtime\logs\postgres.log' }

$pgPassword = $state.pgPassword
Write-Host '  · 创建/更新平台数据库账号 jp_innovation'
Invoke-Psql -Sql "do `$`$ begin if not exists (select from pg_roles where rolname = 'jp_innovation') then create role jp_innovation login password '$pgPassword'; else alter role jp_innovation login password '$pgPassword'; end if; end `$`$;" | Out-Null
Write-Ok 'PostgreSQL 账号 jp_innovation 就绪'

foreach ($database in @($state.demoDatabase, $state.prodDatabase)) {
    $exists = Invoke-Psql -Sql "select 1 from pg_database where datname = '$database'"
    if (-not $exists) {
        Invoke-Psql -Sql "create database $database owner jp_innovation" | Out-Null
        Write-Ok "已创建数据库 $database（所有者 jp_innovation）"
    } else {
        Write-Warn "数据库 $database 已存在，保留现有数据"
    }
}
$shown = Invoke-Psql -Sql "select datname || ' -> ' || pg_get_userbyid(datdba) from pg_database where datname in ('$($state.demoDatabase)','$($state.prodDatabase)')"
Write-Host ('    实例 127.0.0.1:{0}  数据库：{1}' -f $PgPort, ($shown -join '，'))

# ---------- Redis 会话存储 ----------
& $PythonExe -m pip install --disable-pip-version-check --no-input -q --retries 5 --timeout 60 `
    -i 'https://pypi.tuna.tsinghua.edu.cn/simple' 'fakeredis==2.41.0' 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'fakeredis 安装失败' }

if (-not (Test-Port -Port $RedisPort)) {
    Start-Managed -Name 'redis' -FilePath $PythonExe -Arguments @('-m', 'local_runtime.session_store', '--port', "$RedisPort") `
        -WorkDir $BackendDir -Port $RedisPort | Out-Null
    if (-not (Wait-Port -Port $RedisPort -TimeoutSec 30 -Name 'Redis 会话存储')) {
        Write-Fail 'Redis 会话存储启动失败，日志：runtime\logs\redis.err.log'
        Get-Content (Join-Path $LogDir 'redis.err.log') -Tail 15 -ErrorAction SilentlyContinue
        throw 'Redis 不可用'
    }
} else { Write-Warn "Redis 已在 127.0.0.1:$RedisPort 运行" }

$probe = & $PythonExe -c @"
import redis
client = redis.Redis(host='127.0.0.1', port=$RedisPort, db=2, decode_responses=True)
client.set('innovation:probe', 'ok', ex=30)
value = client.get('innovation:probe')
pipeline = client.pipeline(transaction=True)
pipeline.set('innovation:probe2', 'ready', ex=30)
pipeline.execute()
print('PING', client.ping(), 'GET', value, 'GETDEL', client.getdel('innovation:probe2'))
"@
if ($probe -notmatch 'PING True') {
    Write-Fail "Redis 探测失败：$probe"
    throw 'Redis 会话存储不可用'
}
Write-Ok "Redis 会话存储可用（$probe）"
Write-Warn '本机 Redis 未启用密码，仅绑定回环地址；服务器部署按手册设置 requirepass'

Write-Host ''
Write-Warn 'RabbitMQ：本机未安装 Erlang/AMQP 服务，事件链路改由 local_runtime.relay 承担'
Write-Host '    服务器部署时仍使用 amqp://jp_innovation:密码@127.0.0.1:5672/innovation 与 app.worker；'
Write-Host '    本机 .env 保留 RABBITMQ_URL 以便随时切回原版 worker。'

Save-State $state
Write-Ok '第 2 步完成（PostgreSQL、Redis 就绪；事件转发在第 5 步随 worker 一起启动）'
