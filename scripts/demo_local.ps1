# Chạy thử nghiệm các nút P2P trên từng cửa sổ PowerShell độc lập
param(
    [int]$SizeMB = 24,
    [double]$Delay = 0.0
)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Khoi dong cac tien trinh P2P tren tung cua so rieng..." -ForegroundColor Cyan

function Start-Node($title, $cmd) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command",
        "`$host.UI.RawUI.WindowTitle='$title'; Set-Location '$root'; $cmd"
}

# 1. Bật Tracker
Start-Node "TRACKER (Port 9000)" "python giai_doan_2_tracker.py --port 9000"
Start-Sleep -Seconds 2

# 2. Bật Seeder S1
Start-Node "SEEDER S1 (Port 9101)" "python giai_doan_3_seeder.py --name S1 --port 9101"
Start-Sleep -Seconds 2

# 3. Bật Leecher L1
Start-Node "LEECHER L1 (Port 9201)" "python giai_doan_4_leecher.py --name L1 --port 9201"

Write-Host "Da bat Tracker, Seeder S1 va Leecher L1!" -ForegroundColor Green
