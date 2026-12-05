<#
  LG6121H 救砖资料 —— 一键上传到 GitHub

  用法：双击仓库根目录的「一键上传.cmd」
  依赖：仓库内自带 tools\gh（GitHub CLI 2.106.1）与 tools\git（MinGit 2.56.1）
        系统里不需要装 git / gh，也不需要手动建 PAT。

  说明：PowerShell 5.1 会把原生命令写到 stderr 的内容当成错误，
        所以这里统一用 RunNative 包一层，只看 exit code。
#>
[CmdletBinding()]
param(
    [string]$RepoName = 'LG6121H-flash-rescue',
    [string]$Tag      = 'v1.0',
    [string]$Title    = 'v1.0 - LG6121H 救砖包（实测验证）',
    [switch]$Private,
    [switch]$NoRelease
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$ProgressPreference = 'SilentlyContinue'

$Root   = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Gh     = Join-Path $Root 'tools\gh\bin\gh.exe'
$GitDir = Join-Path $Root 'tools\git\cmd'
$Dist   = Join-Path $Root 'dist'
$Notes  = Join-Path $Root 'RELEASE_NOTES_v1.0.md'

function Say  { param([string]$m,[string]$c='Gray') Write-Host $m -ForegroundColor $c }
function Step { param([string]$m) Write-Host ''; Write-Host "== $m" -ForegroundColor Cyan }
function Die  { param([string]$m) Write-Host "!! $m" -ForegroundColor Red; Write-Host ''; exit 1 }

# 跑原生命令：返回 @{Code=...; Out=@(...)}，不因 stderr 抛错
function RunNative {
    param([string]$Exe, [string[]]$ArgList, [switch]$Capture, [switch]$Direct)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $lines = @()
    try {
        if ($Capture) {
            $lines = @(& $Exe @ArgList 2>&1 | ForEach-Object { "$_" })
        } elseif ($Direct) {
            # 直接执行，不重定向：保留交互提示、一次性代码、进度条
            & $Exe @ArgList
        } else {
            & $Exe @ArgList 2>&1 | Out-Null
        }
        $code = $LASTEXITCODE
    } catch {
        $code = 1
        $lines += "$_"
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{ Code = $code; Out = $lines }
}

if (-not (Test-Path $Gh))                 { Die "找不到 tools\gh\bin\gh.exe，仓库不完整" }
if (-not (Test-Path "$GitDir\git.exe"))   { Die "找不到 tools\git\cmd\git.exe，仓库不完整" }
$env:PATH = "$GitDir;" + (Join-Path $Root 'tools\gh\bin') + ";" + $env:PATH

Say "仓库目录 : $Root"
Say "gh       : $((RunNative $Gh @('--version') -Capture).Out[0])"
Say "git      : $((RunNative 'git' @('--version') -Capture).Out[0])"

# ---------- 1. 登录 ----------
Step '1/5 检查 GitHub 登录状态'
$st = RunNative $Gh @('auth','status') -Capture
if ($st.Code -ne 0) {
    Say ''
    Say '还没登录。接下来会自动打开浏览器，' Yellow
    Say '页面上点一次 Authorize 就行（你网页已经登录，不用输密码）。' Yellow
    Say '如果浏览器没自动打开，手动访问 https://github.com/login/device 并输入屏幕上的 8 位码。' Yellow
    Say ''
    $r = RunNative $Gh @('auth','login','--hostname','github.com','--git-protocol','https','--web','--skip-ssh-key') -Direct
    if ($r.Code -ne 0) {
        Write-Host ''
        Say '授权没有完成。常见原因与对策：' Yellow
        Say '  1) 一次性代码过期了        -> 直接再运行一次，会重新生成新代码' Yellow
        Say '  2) 出现 HTTP 5xx 之类的错   -> GitHub 侧瞬时故障，等半分钟重试' Yellow
        Say '  3) 浏览器没弹出             -> 手动开 https://github.com/login/device 输入屏幕上的 8 位码' Yellow
        Say '  4) 公司网络拦截             -> 改用 PAT：' Yellow
        Say '     https://github.com/settings/tokens/new?scopes=repo,workflow' Yellow
        Say '     然后  tools\gh\bin\gh.exe auth login --with-token < token.txt' Yellow
        Die '登录没有完成'
    }
    $st = RunNative $Gh @('auth','status') -Capture
    if ($st.Code -ne 0) { Die '登录状态仍然无效' }
}
RunNative $Gh @('auth','setup-git') | Out-Null

$meRes = RunNative $Gh @('api','user','--jq','.login') -Capture
$Me = ($meRes.Out | Where-Object { $_ -and $_ -notmatch '^\s*$' } | Select-Object -Last 1)
if ($Me) { $Me = $Me.Trim() }
if (-not $Me) { Die "拿不到 GitHub 用户名（gh api user 返回码 $($meRes.Code)）" }
Say "已登录 : $Me" Green

$Full = "$Me/$RepoName"

# ---------- 2. 建仓或复用 ----------
Step "2/5 准备仓库 $Full"
$viewRes = RunNative $Gh @('repo','view',$Full,'--json','name') -Capture
$Exists = ($viewRes.Code -eq 0)

Push-Location $Root
try {
    if (-not $Exists) {
        $vis = if ($Private) { '--private' } else { '--public' }
        Say "正在创建仓库 ..."
        $c = RunNative $Gh @('repo','create',$Full,$vis,'--source','.','--remote','origin','--push',
                             '--description','FiberHome LG6121H (MT6890V) SP Flash Tool rescue packages, verified on hardware') -Direct
        if ($c.Code -ne 0) { Die '建仓失败' }
        Say "已创建 : https://github.com/$Full" Green
    }
    else {
        Say '仓库已存在，改为推送更新' Yellow
        RunNative $Gh @('repo','set-default',$Full) | Out-Null
        $remotes = (RunNative 'git' @('remote') -Capture).Out
        if ($remotes -notcontains 'origin') {
            RunNative 'git' @('remote','add','origin',"https://github.com/$Full.git") | Out-Null
        } else {
            RunNative 'git' @('remote','set-url','origin',"https://github.com/$Full.git") | Out-Null
        }
        $p = RunNative 'git' @('push','-u','origin','HEAD') -Direct
        if ($p.Code -ne 0) { Die '推送失败' }
    }

    # ---------- 3. 本地改动 ----------
    Step '3/5 检查本地改动'
    $dirty = (RunNative 'git' @('status','--porcelain') -Capture).Out
    if ($dirty -and $dirty.Count -gt 0) {
        Say '有未提交的改动，自动提交：' Yellow
        $dirty | ForEach-Object { Say "   $_" }
        RunNative 'git' @('add','-A') | Out-Null
        $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
        $cm = RunNative 'git' @('commit','-q','-m',"update $stamp") -Direct
        $p2 = RunNative 'git' @('push','-u','origin','HEAD') -Direct
        if ($p2.Code -ne 0) { Die '推送失败' }
    } else {
        Say '工作区干净，无需提交' Green
    }

    # ---------- 4. Release ----------
    if (-not $NoRelease) {
        Step "4/5 上传附件到 Release $Tag"
        $zips = @()
        if (Test-Path $Dist) { $zips = @(Get-ChildItem $Dist -Filter '*.zip' | Sort-Object Name) }
        if ($zips.Count -eq 0) {
            Say 'dist\ 里没有 zip，跳过 Release。' Yellow
            Say '（把三个包放进 dist\：rescue-full / rescue-min / stock-partitions）' Yellow
        }
        else {
            $zips | ForEach-Object { Say ("   {0,-42} {1,8:N1} MB" -f $_.Name, ($_.Length/1MB)) }
            $rv = RunNative $Gh @('release','view',$Tag,'--repo',$Full) -Capture
            if ($rv.Code -eq 0) {
                Say "Release $Tag 已存在，覆盖同名附件" Yellow
                $up = @('release','upload',$Tag) + @($zips.FullName) + @('--repo',$Full,'--clobber')
                $u = RunNative $Gh $up -Direct
                if ($u.Code -ne 0) { Die '附件上传失败' }
            } else {
                $mk = @('release','create',$Tag) + @($zips.FullName) + @('--repo',$Full,'--title',$Title)
                if (Test-Path $Notes) { $mk += @('--notes-file',$Notes) }
                else                  { $mk += @('--notes','LG6121H flash-tool rescue packages') }
                $m = RunNative $Gh $mk -Direct
                if ($m.Code -ne 0) { Die 'Release 创建失败' }
            }
            Say 'Release 完成' Green
        }
    } else {
        Step '4/5 已跳过 Release（-NoRelease）'
    }
}
finally { Pop-Location }

# ---------- 5. 收尾 ----------
Step '5/5 打开页面'
$url = "https://github.com/$Full"
Say "仓库    : $url" Green
Say "Release : $url/releases" Green
Say ''
Say '全部完成。' Cyan
try { Start-Process $url } catch { Say "（无法自动打开浏览器，手动访问上面的地址）" Yellow }