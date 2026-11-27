$dir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
Set-Location $dir

# Xoa file ket qua cu
Remove-Item -Path "$dir\down_L1.bin", "$dir\down_L2.bin", "$dir\down_L3_hashfail.bin" -Force -ErrorAction SilentlyContinue

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   DANG KHOI CHAY 5 CUA SO TERMINAL DEMO P2P BITTORRENT   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Tracker
Write-Host "[1/5] Mo TRACKER (Port 9000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$dir'; `$Host.UI.RawUI.WindowTitle='TRACKER'; Write-Host '=== TRACKER (Port 9000) ===' -ForegroundColor Cyan; python p2p.py tracker --port 9000"
Start-Sleep -Seconds 2

# 2. Seeder 1
Write-Host "[2/5] Mo SEEDER 1 (S1 - Port 9101)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$dir'; `$Host.UI.RawUI.WindowTitle='S1'; Write-Host '=== SEEDER 1 (S1) ===' -ForegroundColor Green; python p2p.py seed --name S1 --meta test.meta.json --file test.bin --port 9101"
Start-Sleep -Seconds 1

# 3. Seeder 2
Write-Host "[3/5] Mo SEEDER 2 (S2 - Port 9102)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$dir'; `$Host.UI.RawUI.WindowTitle='S2'; Write-Host '=== SEEDER 2 (S2) ===' -ForegroundColor Green; Write-Host '>>> LUU Y: Khi L1 dat khoang 40%, hay bam Ctrl+C tai cua so nay de test Churn!' -ForegroundColor Yellow; python p2p.py seed --name S2 --meta test.meta.json --file test.bin --port 9102"
Start-Sleep -Seconds 2

# 4. Leecher 1
Write-Host "[4/5] Mo LEECHER 1 (L1 - Port 9201)..." -ForegroundColor Magenta
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$dir'; `$Host.UI.RawUI.WindowTitle='L1'; Write-Host '=== LEECHER 1 (L1) ===' -ForegroundColor Magenta; python p2p.py leech --name L1 --meta test.meta.json --out down_L1.bin --port 9201"
Start-Sleep -Seconds 6

# 5. Leecher 2
Write-Host "[5/5] Mo LEECHER 2 (L2 - Port 9202)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$dir'; `$Host.UI.RawUI.WindowTitle='L2'; Write-Host '=== LEECHER 2 (L2) ===' -ForegroundColor Yellow; python p2p.py leech --name L2 --meta test.meta.json --out down_L2.bin --port 9202"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   DA MO DU 5 CUA SO TERMINAL! KIEM TRA TREN MAN HINH     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
