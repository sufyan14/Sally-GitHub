# Makes Sally's standby start when you sign in to Windows, and starts it now.
$here = $PSScriptRoot
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Sally standby.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = "$here\venv\Scripts\pythonw.exe"
$s.Arguments = 'standby.py'
$s.WorkingDirectory = $here
$s.Description = 'Waits for "wake up Sally"'
$s.Save()
Start-Process $link
Start-Sleep 12
$running = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -match 'standby\.py' }).Count -gt 0
"Starts with Windows: $(Test-Path $link)"
"Standby listening now: $running"
