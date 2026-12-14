[CmdletBinding()]
param([ValidateSet("Status","Enable","Disable")][string]$Action = "Status")

# Current user's Startup folder only. Never replace a different installation.
$ErrorActionPreference = 'Stop'
$directory = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
if (!$directory -or !(Test-Path -LiteralPath $directory -PathType Container)) {
    throw 'Windows Startup folder is unavailable.'
}
$shortcut = Join-Path $directory 'IDOS Local Research.lnk'
$python = Join-Path $PSScriptRoot 'upgrade\.venv\Scripts\pythonw.exe'
$launcher = Join-Path $PSScriptRoot 'start_background.py'
$parameters = '"' + $launcher + '"'
$shell = New-Object -ComObject WScript.Shell
function Test-IdosLoginShortcut {
    if (!(Test-Path -LiteralPath $shortcut -PathType Leaf)) { return $false }
    $current = $shell.CreateShortcut($shortcut)
    if ($current.TargetPath -ne $python -or $current.Arguments -ne $parameters) {
        throw 'A different shortcut uses this name. It has not been changed.'
    }
    return $true
}
$installed = Test-IdosLoginShortcut
if ($Action -eq 'Enable' -and !$installed) {
    if (!(Test-Path -LiteralPath $python -PathType Leaf) -or !(Test-Path -LiteralPath $launcher -PathType Leaf)) {
        throw 'Install the local Python environment and IDOS launcher first.'
    }
    $link = $shell.CreateShortcut($shortcut)
    $link.TargetPath = $python
    $link.Arguments = $parameters
    $link.WorkingDirectory = $PSScriptRoot
    $link.Description = 'Start IDOS locally at Windows sign-in. No browser or AI call.'
    $link.Save()
    if (!(Test-IdosLoginShortcut)) { throw 'Shortcut verification failed.' }
} elseif ($Action -eq 'Disable' -and $installed) {
    Remove-Item -LiteralPath $shortcut
}
[PSCustomObject]@{Installed=(Test-IdosLoginShortcut); Shortcut=$shortcut; Project=$PSScriptRoot}
