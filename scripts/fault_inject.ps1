# Các kịch bản chèn lỗi khi demo
param([Parameter(Mandatory = $true)][string]$Scenario)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Stop-Matching($pattern, $label) {
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match $pattern }
    if (-not $procs) { Write-Host "Khong tim thay $label"; return }
    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force
        Write-Host "Da dung $label (PID $($p.ProcessId))" -ForegroundColor Yellow
    }
}

switch ($Scenario) {
    "kill-seeder1" { Stop-Matching "giai_doan_3_seeder.py.*9101" "Seeder S1" }
    "kill-tracker" { Stop-Matching "giai_doan_2_tracker.py" "Tracker" }
    default { Write-Host "Cac kich ban ho tro: kill-seeder1, kill-tracker" -ForegroundColor Red }
}
