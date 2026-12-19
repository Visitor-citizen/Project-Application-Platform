# 科创项目申报辅助平台 · 本机（Windows）部署公共函数
# 由各步骤脚本点源引用：. "$PSScriptRoot\lib\common.ps1"
# 兼容 Windows PowerShell 5.1 与 PowerShell 7。

# 原生程序（python/npm/pg_ctl/nginx）把进度写到 stderr，Windows PowerShell 5.1 在
# ErrorActionPreference=Stop 时会把 stderr 当成终止错误，因此这里改为 Continue，
# 由每个步骤显式检查 $LASTEXITCODE 并用 throw 失败。
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

# 统一控制台与子进程编码，避免中文在 GBK 控制台下显示为乱码
try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
} catch { }
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$PlatformRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$AppDir = Join-Path $PlatformRoot 'app'
$BackendDir = Join-Path $AppDir 'backend'
$FrontendDir = Join-Path $AppDir 'frontend'
$DistDir = Join-Path $FrontendDir 'dist'
$RuntimeDir = Join-Path $PlatformRoot 'runtime'
$LogDir = Join-Path $RuntimeDir 'logs'
$RunDir = Join-Path $RuntimeDir 'run'
$DownloadDir = Join-Path $RuntimeDir 'downloads'
$DataDir = Join-Path $RuntimeDir 'pgsql-data'
$GarnetDir = Join-Path $RuntimeDir 'garnet'
$NginxDir = Join-Path $RuntimeDir 'nginx'
$EnvFile = Join-Path $BackendDir '.env'
$StateFile = Join-Path $RuntimeDir 'state.json'
$PythonExe = Join-Path $BackendDir '.venv\Scripts\python.exe'

$PgPort = 5433
$RedisPort = 6379
$ApiPort = 8103
$WebPort = 8080
$HttpsPort = 8443

foreach ($dir in @($LogDir, $RunDir, $DownloadDir)) {
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
}

function Write-Step {
    param([string]$Index, [string]$Title)
    Write-Host ''
    Write-Host ("=" * 72) -ForegroundColor DarkCyan
    Write-Host ("  $Index  $Title") -ForegroundColor Cyan
    Write-Host ("=" * 72) -ForegroundColor DarkCyan
}

function Write-Ok([string]$Message) { Write-Host "  [通过] $Message" -ForegroundColor Green }
function Write-Warn([string]$Message) { Write-Host "  [提示] $Message" -ForegroundColor Yellow }
function Write-Fail([string]$Message) { Write-Host "  [失败] $Message" -ForegroundColor Red }

function Test-Port {
    param([int]$Port, [string]$TargetHost = '127.0.0.1')
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($TargetHost, $Port, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(800)) { return $false }
        $client.EndConnect($async)
        return $true
    } catch { return $false } finally { $client.Close() }
}

function Wait-Port {
    param([int]$Port, [int]$TimeoutSec = 60, [string]$Name = '服务')
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-Port -Port $Port) { Write-Ok "$Name 已监听 127.0.0.1:$Port"; return $true }
        Start-Sleep -Milliseconds 500
    }
    Write-Fail "$Name 在 $TimeoutSec 秒内未监听 127.0.0.1:$Port"
    return $false
}

function New-StrongPassword {
    param([int]$Length = 20)
    $alphabet = [char[]]((48..57) + (65..90) + (97..122))
    -join (1..$Length | ForEach-Object { $alphabet | Get-Random })
}

function Read-EnvFile {
    param([string]$Path = $EnvFile)
    $map = @{}
    if (-not (Test-Path $Path)) { return $map }
    foreach ($line in [System.IO.File]::ReadAllLines($Path, [System.Text.Encoding]::UTF8)) {
        if ($line -match '^\s*$' -or $line -match '^\s*#') { continue }
        if ($line -match '^(?<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?<value>.*)$') {
            $map[$Matches['key']] = $Matches['value'].Trim()
        }
    }
    return $map
}

function Get-State {
    if (Test-Path $StateFile) {
        return Get-Content -LiteralPath $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    return $null
}

function Save-State($State) {
    $json = $State | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText($StateFile, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Get-PgBin {
    if ($env:PG_BIN -and (Test-Path (Join-Path $env:PG_BIN 'psql.exe'))) { return $env:PG_BIN }
    $found = Get-ChildItem 'HKLM:\SOFTWARE\PostgreSQL\Installations' -ErrorAction SilentlyContinue |
        ForEach-Object { (Get-ItemProperty $_.PSPath).'Base Directory' } |
        Where-Object { $_ -and (Test-Path (Join-Path $_ 'bin\psql.exe')) } |
        Sort-Object -Descending | Select-Object -First 1
    if ($found) { return (Join-Path $found 'bin') }
    $cmd = Get-Command psql.exe -ErrorAction SilentlyContinue
    if ($cmd) { return (Split-Path $cmd.Source -Parent) }
    throw '未找到 PostgreSQL 的可执行文件目录，请设置环境变量 PG_BIN 指向 bin 目录。'
}

function Get-Managed {
    param([string]$Name)
    $pidFile = Join-Path $RunDir "$Name.pid.json"
    if (-not (Test-Path $pidFile)) { return $null }
    try { return Get-Content -LiteralPath $pidFile -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $null }
}

function Start-Managed {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @(),
        [string]$WorkDir = $PlatformRoot,
        [string]$Port = ''
    )
    $existing = Get-Managed -Name $Name
    if ($existing) {
        $proc = Get-Process -Id $existing.pid -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Warn "$Name 已在运行（PID $($existing.pid)），跳过启动"
            return $existing
        }
    }
    $outLog = Join-Path $LogDir "$Name.out.log"
    $errLog = Join-Path $LogDir "$Name.err.log"
    $proc = Start-Process -FilePath $FilePath -ArgumentList $Arguments -WorkingDirectory $WorkDir `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    $info = [pscustomobject]@{
        name      = $Name
        pid       = $proc.Id
        port      = $Port
        startedAt = (Get-Date).ToString('s')
        file      = $FilePath
    }
    $info | ConvertTo-Json | ForEach-Object {
        [System.IO.File]::WriteAllText((Join-Path $RunDir "$Name.pid.json"), $_, (New-Object System.Text.UTF8Encoding($false)))
    }
    Write-Ok "$Name 已启动（PID $($proc.Id)）"
    return $info
}

function Stop-Managed {
    param([string]$Name, [int]$WaitSec = 10)
    $info = Get-Managed -Name $Name
    $pidFile = Join-Path $RunDir "$Name.pid.json"
    if (-not $info) {
        if (Test-Path $pidFile) { Remove-Item $pidFile -Force }
        Write-Warn "$Name 未记录运行实例"
        return
    }
    $proc = Get-Process -Id $info.pid -ErrorAction SilentlyContinue
    if ($proc) {
        & taskkill.exe /PID $info.pid /T /F 2>&1 | Out-Null
        $deadline = (Get-Date).AddSeconds($WaitSec)
        while ((Get-Date) -lt $deadline -and (Get-Process -Id $info.pid -ErrorAction SilentlyContinue)) {
            Start-Sleep -Milliseconds 300
        }
        if (Get-Process -Id $info.pid -ErrorAction SilentlyContinue) {
            Write-Fail "$Name（PID $($info.pid)）未能停止"
        } else {
            Write-Ok "$Name 已停止"
        }
    } else {
        Write-Warn "$Name 进程已不存在（清理残留 PID 记录）"
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

function Start-Detached {
    param([string]$FilePath, [string[]]$Arguments = @(), [string]$WorkDir = $PlatformRoot)
    $outLog = Join-Path $LogDir 'pgctl.out.log'
    $errLog = Join-Path $LogDir 'pgctl.err.log'
    Start-Process -FilePath $FilePath -ArgumentList $Arguments -WorkingDirectory $WorkDir `
        -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog | Out-Null
}

function Start-Postgres {
    $pgBin = Get-PgBin
    if (Test-Port -Port $PgPort) {
        Write-Warn "PostgreSQL 已在 127.0.0.1:$PgPort 运行"
        return $true
    }
    $pgLog = Join-Path $LogDir 'postgres.log'
    $args = @('-D', "`"$DataDir`"", '-l', "`"$pgLog`"", '-o', "`"-p $PgPort -c listen_addresses=127.0.0.1`"", '-w', 'start')
    Start-Detached -FilePath (Join-Path $pgBin 'pg_ctl.exe') -Arguments $args
    return (Wait-Port -Port $PgPort -TimeoutSec 60 -Name 'PostgreSQL')
}

function Stop-Postgres {
    $pgBin = Get-PgBin
    if (-not (Test-Port -Port $PgPort)) {
        Write-Warn 'PostgreSQL 未在运行'
        return
    }
    Start-Detached -FilePath (Join-Path $pgBin 'pg_ctl.exe') -Arguments @('-D', "`"$DataDir`"", 'stop', '-m', 'fast')
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline -and (Test-Port -Port $PgPort)) { Start-Sleep -Milliseconds 500 }
    if (Test-Port -Port $PgPort) { Write-Fail 'PostgreSQL 未能停止' } else { Write-Ok 'PostgreSQL 已停止' }
}

function Invoke-Psql {
    param([string]$Sql, [string]$Database = 'postgres', [switch]$Quiet)
    $pgBin = Get-PgBin
    $output = & (Join-Path $pgBin 'psql.exe') -h 127.0.0.1 -p $PgPort -U postgres -d $Database -v ON_ERROR_STOP=1 -tAc $Sql 2>&1
    if ($LASTEXITCODE -ne 0) { throw "psql 执行失败：$output" }
    if (-not $Quiet) { return $output }
}

function Get-FreeDriveLetter {
    foreach ($index in 90..75) {
        $letter = [char]$index
        if (-not (Test-Path "${letter}:\")) { return "$letter" }
    }
    throw '没有可用的盘符分配给 subst 映射'
}

# Windows 版 nginx 使用 ANSI 路径，无法打开含中文的目录；用 subst 把项目根映射成盘符，
# nginx 的 prefix 与相对 root 全部落在 ASCII 路径上，静态文件与日志读写均正常。
function Ensure-WebDrive {
    $state = Get-State
    $letter = $null
    if ($state -and $state.PSObject.Properties.Name -contains 'webDrive' -and $state.webDrive) {
        $letter = $state.webDrive
    }
    if ($letter -and (Test-Path "${letter}:\app\frontend\dist")) { return $letter }
    if ($letter) { & subst.exe "${letter}:" /D 2>$null | Out-Null }
    $letter = Get-FreeDriveLetter
    & subst.exe "${letter}:" $PlatformRoot | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "subst 映射失败：$letter`:" }
    if ($state) {
        $state | Add-Member -NotePropertyName webDrive -NotePropertyValue $letter -Force
        Save-State $state
    }
    Write-Ok "已建立前端入口盘符映射 $letter`: → $PlatformRoot"
    return $letter
}

function Remove-WebDrive {
    $state = Get-State
    if ($state -and $state.PSObject.Properties.Name -contains 'webDrive' -and $state.webDrive) {
        & subst.exe "$($state.webDrive):" /D 2>$null | Out-Null
        Write-Ok "已移除盘符映射 $($state.webDrive):"
    }
}

function Start-Nginx {
    if (Test-Port -Port $WebPort) {
        Write-Warn "前端入口已在 127.0.0.1:$WebPort 运行"
        return $true
    }
    $exe = Join-Path $NginxDir 'nginx.exe'
    if (-not (Test-Path $exe)) { throw "未找到 $exe，请先执行 02 步骤。" }
    if (-not (Test-Path (Join-Path $NginxDir 'conf\nginx.conf'))) { throw '缺少 nginx.conf，请先执行 06-setup-web.ps1' }
    $letter = Ensure-WebDrive
    $prefix = "${letter}:/runtime/nginx"
    Start-Process -FilePath $exe -ArgumentList @('-p', $prefix, '-c', 'conf/nginx.conf') `
        -WorkingDirectory $NginxDir -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDir 'nginx.out.log') `
        -RedirectStandardError (Join-Path $LogDir 'nginx.err.log') | Out-Null
    return (Wait-Port -Port $WebPort -TimeoutSec 20 -Name 'Nginx 前端入口')
}

function Stop-Nginx {
    $exe = Join-Path $NginxDir 'nginx.exe'
    $running = @(Get-Process nginx -ErrorAction SilentlyContinue)
    if (-not $running) {
        Write-Warn 'Nginx 未在运行'
        return
    }
    if (Test-Port -Port $WebPort) {
        $letter = Ensure-WebDrive
        Start-Process -FilePath $exe -ArgumentList @('-p', "${letter}:/runtime/nginx", '-c', 'conf/nginx.conf', '-s', 'quit') `
            -WorkingDirectory $NginxDir -WindowStyle Hidden | Out-Null
        $deadline = (Get-Date).AddSeconds(10)
        while ((Get-Date) -lt $deadline -and (Test-Port -Port $WebPort)) { Start-Sleep -Milliseconds 300 }
    }
    # 兜底：清理残留的 master/worker，避免 Windows 上 SO_REUSEADDR 造成的双实例占端口
    Get-Process nginx -ErrorAction SilentlyContinue | Stop-Process -Force
    $deadline = (Get-Date).AddSeconds(10)
    while ((Get-Date) -lt $deadline -and (Test-Port -Port $WebPort)) { Start-Sleep -Milliseconds 300 }
    if (Test-Port -Port $WebPort) { Write-Fail 'Nginx 未能停止' } else { Write-Ok 'Nginx 已停止' }
}

function Restart-Nginx {
    Stop-Nginx
    Start-Sleep -Milliseconds 500
    return (Start-Nginx)
}

function Show-ServiceTable {
    $services = @(
        @{ Name = 'PostgreSQL'; Port = $PgPort; Url = "127.0.0.1:$PgPort" },
        @{ Name = 'Redis'; Port = $RedisPort; Url = "127.0.0.1:$RedisPort" },
        @{ Name = 'API'; Port = $ApiPort; Url = "http://127.0.0.1:$ApiPort/api/health" },
        @{ Name = 'Nginx'; Port = $WebPort; Url = "http://127.0.0.1:$WebPort" }
    )
    Write-Host ("{0,-16} {1,-8} {2,-10} {3}" -f '服务', '端口', '状态', '入口')
    foreach ($svc in $services) {
        $state = if (Test-Port -Port $svc.Port) { '运行' } else { '停止' }
        $color = if (Test-Port -Port $svc.Port) { 'Green' } else { 'DarkGray' }
        Write-Host ("{0,-16} {1,-8} {2,-10} {3}" -f $svc.Name, $svc.Port, $state, $svc.Url) -ForegroundColor $color
    }
}
