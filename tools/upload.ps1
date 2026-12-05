<#
  LG6121H 救砖资料 —— 一键上传到 GitHub

  用法：双击仓库根目录的「一键上传.cmd」
  依赖：仓库内自带的 tools\gh（GitHub CLI 2.106.1）与 tools\git（MinGit 2.56.1）
        不需要系统里装过 git / gh，也不需要手动建 PAT。
#>
[CmdletBinding()]
param(
    [string]$RepoName = 'LG6121H-flash-rescue',
    [string]$Tag      = 'v1.0',
    [string]$Title    = 'v1.0 - LG6121H 救砖包（实测验证）',
    [switch]$Private,
    [switch]$NoRelease
)

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root    = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Gh      = Join-Path $Root 'tools\gh\bin\gh.exe'
$GitDir  = Join-Path $Root 'tools\git\cmd'
$Dist    = Join-Path $Root 'dist'
$Notes   = Join-Path $Root 'RELEASE_NOTES_v1.0.md'

function Say { param([string]$m,[string]$c='Gray') Write-Host $m -ForegroundColor $c }
function Step { param([string]$m) Write-Host ''; Write-Host "== $m" -ForegroundColor Cyan }
function Fail { param([string]$m) Write-Host "!! $m" -ForegroundColor Red; exit 1 }

if (-not (Test-Path $Gh))     { Fail "找不到 tools\gh\bin\gh.exe，仓库不完整" }
if (-not (Test-Path "$GitDir\git.exe")) { Fail "找不到 tools\git\cmd\git.exe，仓库不完整" }
$env:PATH = "$GitDir;" + (Join-Path $Root 'tools\gh\bin') + ";" + $env:PATH

Say "仓库目录 : $Root"
Say "gh       : $((& $Gh --version | Select-Object -First 1))"
Say "git      : $((& git --version))"

# ---------- 1. 登录 ----------
Step '1/5 检查 GitHub 登录状态'
& $Gh auth status *> $null
if ($LASTEXITCODE -ne 0) {
    Say '还没有登录。接下来会自动打开浏览器，' Yellow
    Say '页面上确认一次 Authorize 就行（你网页已经登录，不用输密码）。' Yellow
    Say ''
    & $Gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key
    if ($LASTEXITCODE -ne 0) { Fail '登录没有完成' }
}
& $Gh auth setup-git 2>&1 | Out-Null
$Me = (& $Gh api user --jq .login).Trim()
if (-not $Me) { Fail '拿不到 GitHub 用户名' }
Say "已登录 : $Me" Green

$Full = "$Me/$RepoName"

# ---------- 2. 建仓或复用 ----------
Step "2/5 准备仓库 $Full"
& $Gh repo view $Full --json name *> $null
$Exists = ($LASTEXITCODE -eq 0)

Push-Location $Root
try {
    if (-not $Exists) {
        $vis = if ($Private) { '--private' } else { '--public' }
        & $Gh repo create $Full $vis --source . --remote origin --push `
            --description 'FiberHome LG6121H (MT6890V) SP Flash Tool rescue packages, verified on hardware'
        if ($LASTEXITCODE -ne 0) { Fail '建仓失败' }
        Say "已创建 : https://github.com/$Full" Green
    }
    else {
        Say "仓库已存在，改为推送更新" Yellow
        & $Gh repo set-default $Full 2>&1 | Out-Null
        $remotes = & git remote
        if ($remotes -notcontains 'origin') {
            & git remote add origin "https://github.com/$Full.git"
        } else {
            & git remote set-url origin "https://github.com/$Full.git"
        }
        & git branch --show-current | ForEach-Object { $null = $_ }
        & git push -u origin HEAD 2>&1 | ForEach-Object { Say "  $_" }
        if ($LASTEXITCODE -ne 0) { Fail '推送失败' }
    }

    # ---------- 3. 确认工作区干净 ----------
    Step '3/5 检查本地改动'
    $dirty = & git status --porcelain
    if ($dirty) {
        Say '有未提交的改动，自动提交：' Yellow
        $dirty | ForEach-Object { Say "  $_" }
        & git add -A
        $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm'
        & git commit -q -m "update $stamp"
        & git push -u origin HEAD 2>&1 | ForEach-Object { Say "  $_" }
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
            Say '（先把三个包放进 dist\：rescue-full / rescue-min / stock-partitions）' Yellow
        }
        else {
            $zips | ForEach-Object { Say ("  {0,-40} {1,8:N1} MB" -f $_.Name, ($_.Length/1MB)) }
            & $Gh release view $Tag --repo $Full *> $null
            if ($LASTEXITCODE -eq 0) {
                Say "Release $Tag 已存在，覆盖同名附件" Yellow
                & $Gh release upload $Tag @($zips.FullName) --repo $Full --clobber
            } else {
                $args = @('release','create',$Tag) + @($zips.FullName) +
                        @('--repo',$Full,'--title',$Title)
                if (Test-Path $Notes) { $args += @('--notes-file',$Notes) }
                else                  { $args += @('--notes','LG6121H flash-tool rescue packages') }
                & $Gh @args
            }
            if ($LASTEXITCODE -ne 0) { Fail 'Release 上传失败' }
            Say 'Release 完成' Green
        }
    } else {
        Step '4/5 已跳过 Release（-NoRelease）'
    }
}
finally { Pop-Location }

# ---------- 5. 打开页面 ----------
Step '5/5 打开仓库页面'
$url = "https://github.com/$Full"
Say "仓库  : $url" Green
Say "Release: $url/releases" Green
Start-Process $url
Say ''
Say '全部完成。' Cyan