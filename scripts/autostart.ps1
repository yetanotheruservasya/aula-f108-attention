# Start the attention service at Windows logon (HKCU Run key; Task Manager > Startup apps can turn it off).
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\autostart.ps1           add or update
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\autostart.ps1 -Remove   take it out
param([switch]$Remove)
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$name = 'AULA attention'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
# The folder itself is run (attention\__main__.py): "-m attention" would need the repository as the current folder
$cmd = '"' + (Join-Path $root '.venv\Scripts\pythonw.exe') + '" "' + (Join-Path $root 'attention') + '" run'
if ($Remove) {
    Remove-ItemProperty -Path $key -Name $name -ErrorAction SilentlyContinue
    "removed: $name"
} else {
    Set-ItemProperty -Path $key -Name $name -Value $cmd
    "set: $name"
}
$v = (Get-ItemProperty -Path $key -ErrorAction SilentlyContinue).$name
if ($v) { "now: $v" } else { "now: not set" }
