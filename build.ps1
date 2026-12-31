# Builds the LoxBerry plugin ZIP: PNG icons, LF line endings, unix permissions.
#
# Automatic plugin updates via LoxBerry (optional):
#   .\build.ps1 -RepoUrl https://github.com/<owner>/<repo>      (remembered in update-source.txt)
#   .\build.ps1 -PreRelease                                     (writes prerelease.cfg instead of release.cfg)
# The ZIP then points LoxBerry to <repo>/<branch>/release.cfg; after the build:
#   1. commit/push release.cfg (or prerelease.cfg)
#   2. create the GitHub release "v<version>" and attach dist/loxberry-goe-<version>.zip
# LoxBerry checks the file regularly and offers/installs the update (Plugin-Verwaltung).
param(
    [string]$RepoUrl = '',
    [string]$Branch = 'main',
    [switch]$PreRelease
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$srcFile = Join-Path $root 'update-source.txt'
if ($RepoUrl) { Set-Content $srcFile $RepoUrl.TrimEnd('/') -Encoding ascii }
elseif (Test-Path $srcFile) { $RepoUrl = (Get-Content $srcFile -TotalCount 1).Trim() }
if ($RepoUrl -and $RepoUrl -notmatch '^https://github\.com/[^/]+/[^/]+$') { throw "RepoUrl muss https://github.com/<owner>/<repo> sein" }
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

# --- PNG icons (mirrors icon.svg)
foreach ($size in 64, 128, 256, 512) {
    $bmp = New-Object System.Drawing.Bitmap $size, $size
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.ScaleTransform($size / 512.0, $size / 512.0)
    $c = { param($h) [System.Drawing.ColorTranslator]::FromHtml($h) }
    $bg = New-Object System.Drawing.Drawing2D.GraphicsPath
    $bg.AddArc(0, 0, 192, 192, 180, 90); $bg.AddArc(320, 0, 192, 192, 270, 90); $bg.AddArc(320, 320, 192, 192, 0, 90); $bg.AddArc(0, 320, 192, 192, 90, 90)
    $bg.CloseFigure()
    $g.FillPath((New-Object System.Drawing.SolidBrush (& $c '#006eb8')), $bg)
    $body = New-Object System.Drawing.Drawing2D.GraphicsPath
    $body.AddArc(146, 66, 220, 220, 180, 180); $body.AddArc(146, 226, 220, 220, 0, 180); $body.CloseFigure()
    $g.FillPath([System.Drawing.Brushes]::White, $body)
    $blue = New-Object System.Drawing.SolidBrush (& $c '#006eb8')
    $g.FillEllipse($blue, 190, 262, 132, 132)
    $g.FillEllipse($blue, 176, 200, 40, 40)
    $g.Dispose()
    $bmp.Save((Join-Path $root "icons\icon_$size.png"), [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}
$version = (Select-String -Path plugin.cfg -Pattern '^VERSION=(.+)$').Matches[0].Groups[1].Value.Trim()
$dist = Join-Path $root 'dist'
New-Item -ItemType Directory -Force $dist | Out-Null
$zipPath = Join-Path $dist "loxberry-goe-$version.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }

$include = @('plugin.cfg', 'README.md', 'LICENSE', 'preupgrade.sh', 'postinstall.sh', 'postupgrade.sh', 'postroot.sh',
             'bin', 'config', 'cron', 'daemon', 'dpkg', 'icons', 'templates', 'uninstall', 'webfrontend')
$textExt = @('.cfg', '.sh', '.py', '.php', '.json', '.md', '.svg', '.html', '.js', '.css', '.txt', '')
$execNames = @('preupgrade.sh', 'postinstall.sh', 'postupgrade.sh', 'postroot.sh', 'goe.py', 'goe.sh', 'cron.01min', 'daemon', 'uninstall')

$zip = [System.IO.Compression.ZipFile]::Open($zipPath, 'Create')
try {
    foreach ($item in $include) {
        $files = if ((Get-Item $item).PSIsContainer) { Get-ChildItem $item -Recurse -File } else { Get-Item $item }
        foreach ($f in $files) {
            if ($f.FullName -match '__pycache__') { continue }
            $rel = $f.FullName.Substring($root.Length + 1).Replace('\', '/')
            $entry = $zip.CreateEntry($rel, 'Optimal')
            $mode = if ($execNames -contains $f.Name) { 0x81ED } else { 0x81A4 }
            $entry.ExternalAttributes = $mode -shl 16
            $bytes = [System.IO.File]::ReadAllBytes($f.FullName)
            if ($textExt -contains $f.Extension.ToLower()) {
                $txt = [System.Text.Encoding]::UTF8.GetString($bytes).Replace("`r`n", "`n")
                if ($txt.Length -gt 0 -and $txt[0] -eq [char]0xFEFF) { $txt = $txt.Substring(1) }
                if ($txt -match '/opt/loxberry') { throw "Hardcoded path in $rel" }
                if ($rel -eq 'plugin.cfg' -and $RepoUrl) {
                    $raw = $RepoUrl -replace '^https://github\.com/', 'https://raw.githubusercontent.com/'
                    $txt = $txt -replace '(?m)^AUTOMATIC_UPDATES=.*$', 'AUTOMATIC_UPDATES=true' `
                                -replace '(?m)^RELEASECFG=.*$', "RELEASECFG=$raw/$Branch/release.cfg" `
                                -replace '(?m)^PRERELEASECFG=.*$', $(if ($PreRelease -or (Test-Path (Join-Path $root 'prerelease.cfg'))) { "PRERELEASECFG=$raw/$Branch/prerelease.cfg" } else { 'PRERELEASECFG=' })
                }
                $bytes = (New-Object System.Text.UTF8Encoding $false).GetBytes($txt)
            }
            $s = $entry.Open(); $s.Write($bytes, 0, $bytes.Length); $s.Close()
        }
    }
} finally { $zip.Dispose() }

# mark entries as "made by Unix" so Linux unzip applies the 0755/0644 modes
$b = [IO.File]::ReadAllBytes($zipPath)
$eocd = -1
for ($i = $b.Length - 22; $i -ge 0; $i--) {
    if ($b[$i] -eq 0x50 -and $b[$i + 1] -eq 0x4b -and $b[$i + 2] -eq 5 -and $b[$i + 3] -eq 6) { $eocd = $i; break }
}
if ($eocd -lt 0) { throw "End of central directory not found" }
$count = [BitConverter]::ToUInt16($b, $eocd + 10)
$p = [BitConverter]::ToUInt32($b, $eocd + 16)
for ($k = 0; $k -lt $count; $k++) {
    if ([BitConverter]::ToUInt32($b, $p) -ne 0x02014b50) { throw "Bad central directory entry $k" }
    $b[$p + 4] = 20; $b[$p + 5] = 3
    $p += 46 + [BitConverter]::ToUInt16($b, $p + 28) + [BitConverter]::ToUInt16($b, $p + 30) + [BitConverter]::ToUInt16($b, $p + 32)
}
[IO.File]::WriteAllBytes($zipPath, $b)
Write-Output "Built $zipPath"

if ($RepoUrl) {
    $cfgName = if ($PreRelease) { 'prerelease.cfg' } else { 'release.cfg' }
    $rc = "[AUTOUPDATE]`nVERSION=$version`nARCHIVEURL=$RepoUrl/releases/download/v$version/loxberry-goe-$version.zip`nINFOURL=$RepoUrl/releases/tag/v$version`n"
    [IO.File]::WriteAllText((Join-Path $root $cfgName), $rc, (New-Object System.Text.UTF8Encoding $false))
    Write-Output "Wrote $cfgName (Update-Quelle $RepoUrl, Branch $Branch)"
}
