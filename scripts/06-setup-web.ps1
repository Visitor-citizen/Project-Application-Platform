# 第 6 步 · 配置域名、HTTPS 和前端入口（对应服务器部署手册 §6）
# 服务器用 nginx + 真实域名/证书；本机用同一份 nginx 完成静态站点 + /api 同源反向代理 + SPA 回退：
#   http://127.0.0.1:8080  （默认；与 .env 的 COOKIE_SECURE=false 匹配）
#   https://127.0.0.1:8443 （-EnableHttps：自签名证书，浏览器会提示不受信任）
param(
    [switch]$EnableHttps
)

. "$PSScriptRoot\lib\common.ps1"

Write-Step '6/7' '配置域名、HTTPS 和前端入口'

if (-not (Test-Path (Join-Path $DistDir 'index.html'))) { throw '缺少前端构建产物，请先执行第 1 步' }

$templatePath = Join-Path $PlatformRoot 'config\nginx.conf.template'
if (-not (Test-Path $templatePath)) { throw "缺少模板 $templatePath" }
$template = Get-Content -LiteralPath $templatePath -Raw -Encoding UTF8

$httpsBlock = ''
$httpsUrl = $null
$state = Get-State
if (-not $state) { $state = [pscustomobject]@{} }
if ($EnableHttps -and -not $state.https) {
    $state | Add-Member -NotePropertyName https -NotePropertyValue $true -Force
    Save-State $state
}
$useHttps = [bool]$EnableHttps -or [bool]$state.https
if ($useHttps) {
    $certDir = Join-Path $RuntimeDir 'certs'
    $certFile = Join-Path $certDir 'local.crt'
    $keyFile = Join-Path $certDir 'local.key'
    if (-not (Test-Path $certFile) -or -not (Test-Path $keyFile)) {
        & $PythonExe -m pip install --disable-pip-version-check --no-input -q --retries 5 --timeout 60 `
            -i 'https://pypi.tuna.tsinghua.edu.cn/simple' 'cryptography>=42' 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw '安装 cryptography 失败，无法生成自签名证书' }
        & $PythonExe (Join-Path $PSScriptRoot 'gen_cert.py') --out $certDir
        if ($LASTEXITCODE -ne 0) { throw '自签名证书生成失败' }
    }
    $httpsBlock = @'
    server {
        listen       8443 ssl;
        server_name  localhost 127.0.0.1;

        ssl_certificate      ../../certs/local.crt;
        ssl_certificate_key  ../../certs/local.key;

        root   ../../app/frontend/dist;
        index  index.html;

        location /api/ {
            proxy_pass http://127.0.0.1:{{API_PORT}};
            proxy_set_header Host $http_host;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_read_timeout 120s;
        }
        location /assets/ { try_files $uri =404; }
        location / { try_files $uri $uri/ /index.html; }
    }
'@
    $httpsBlock = $httpsBlock.Replace('{{API_PORT}}', "$ApiPort")
    $httpsUrl = "https://127.0.0.1:$HttpsPort"
    Write-Ok "已生成本机自签名证书：runtime\certs（仅用于本机验证 HTTPS）"
}

$nginxConf = $template.Replace('{{WEB_PORT}}', "$WebPort").Replace('{{API_PORT}}', "$ApiPort").Replace('{{HTTPS_SERVER}}', $httpsBlock)
$confPath = Join-Path $NginxDir 'conf\nginx.conf'
[System.IO.File]::WriteAllText($confPath, $nginxConf, (New-Object System.Text.UTF8Encoding($false)))
Write-Ok "已生成 Nginx 配置：$confPath"

$letter = Ensure-WebDrive
$prefix = "${letter}:/runtime/nginx"
Push-Location $NginxDir
try {
    $test = & .\nginx.exe -p $prefix -c conf/nginx.conf -t 2>&1
    $test | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    if ($LASTEXITCODE -ne 0) { throw 'nginx 配置检查未通过' }
} finally { Pop-Location }
Write-Ok 'nginx -t 配置检查通过'

if (Test-Port -Port $WebPort) {
    Write-Warn '检测到 Nginx 已在运行，按新配置重启'
    if (-not (Restart-Nginx)) { throw 'Nginx 重启失败，请查看 runtime\nginx\logs\nginx-error.log' }
} elseif (-not (Start-Nginx)) {
    throw 'Nginx 启动失败，请查看 runtime\nginx\logs\nginx-error.log'
}

$health = $null
for ($i = 0; $i -lt 20; $i++) {
    try { $health = Invoke-RestMethod -Uri "http://127.0.0.1:$WebPort/api/health" -TimeoutSec 5; break } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $health -or $health.status -ne 'ok') { throw '通过前端入口访问 /api/health 失败（检查 API 是否已启动）' }
Write-Ok "经前端入口访问 /api/health → status=$($health.status)"

try {
    $deep = Invoke-WebRequest -Uri "http://127.0.0.1:$WebPort/researcher/home" -UseBasicParsing -TimeoutSec 10
    $contentType = [string]$deep.Headers['Content-Type']
    if ($deep.StatusCode -ne 200 -or $contentType -notmatch 'text/html') { throw "深链接返回 $($deep.StatusCode) $contentType" }
    Write-Ok "前端深链接 /researcher/home → $($deep.StatusCode) $contentType"
} catch {
    throw "前端深链接校验失败：$($_.Exception.Message)"
}

Write-Host ''
Write-Host '  平台入口：' -ForegroundColor Cyan
Write-Host "    http://127.0.0.1:$WebPort" -ForegroundColor White
if ($httpsUrl) { Write-Host "    $httpsUrl （自签名证书，浏览器需手动信任）" -ForegroundColor White }
Write-Host "  接口文档：http://127.0.0.1:$WebPort/api/docs"
Write-Host '  同源说明：页面与 /api/ 都由 8080 提供，Cookie 与 Origin 校验行为与线上一致。'
Write-Ok '第 6 步完成'
