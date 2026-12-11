# Start attention.py at Windows logon (HKCU Run key; Task Manager > Startup apps can turn it off).
#   powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1           add or update
#   powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1 -Remove   take it out
param([switch]$Remove)
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$name = 'AULA attention'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cmd = '"' + (Join-Path $here '.venv\Scripts\pythonw.exe') + '" "' + (Join-Path $here 'attention.py') + '" run'
if ($Remove) {
    Remove-ItemProperty -Path $key -Name $name -ErrorAction SilentlyContinue
    "removed: $name"
} else {
    Set-ItemProperty -Path $key -Name $name -Value $cmd
    "set: $name"
}
$v = (Get-ItemProperty -Path $key -ErrorAction SilentlyContinue).$name
if ($v) { "now: $v" } else { "now: not set" }
