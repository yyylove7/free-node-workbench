param(
  [ValidateSet('clash','shadowrocket','xray')][string]$Format = 'clash',
  [switch]$IPv6,
  [string]$Usque = ''
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$argsList = @('client/bootstrap_warp.py','--format',$Format)
if ($IPv6) { $argsList += '--ipv6' }
if ($Usque) { $argsList += @('--usque',$Usque) }
if (Get-Command py -ErrorAction SilentlyContinue) {
  & py -3 @argsList
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  & python @argsList
} else {
  throw '需要 Python 3。装好后重新运行本脚本；脚本本身不装系统软件。'
}
exit $LASTEXITCODE
