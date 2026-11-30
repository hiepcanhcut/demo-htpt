# Khởi động giao diện Web Dashboard cho demo DS02
param([int]$Port = 8888)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "   KHOI DONG WEB DEMO P2P (PORT $Port)   " -ForegroundColor Yellow
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Dia chi truy cap: http://127.0.0.1:$Port"
Start-Process "http://127.0.0.1:$Port"
python visual_demo.py
