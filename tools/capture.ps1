# Tüm USBPcap hub'larını aynı anda kaydeder. Yönetici olarak çalışmalı.
# Durdurmak için: <OutDir>\STOP dosyasını oluştur (ya da MaxSeconds dolsun).
param(
    [string]$OutDir = "$PSScriptRoot\..\captures\session",
    [int]$MaxSeconds = 900
)
$ErrorActionPreference = "Stop"
$u = "C:\Program Files\Wireshark\extcap\USBPcapCMD.exe"
New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
Remove-Item "$OutDir\STOP" -ErrorAction SilentlyContinue
"basladi $(Get-Date -Format o)" | Set-Content "$OutDir\status.txt"

$procs = foreach ($i in 1..5) {
    Start-Process $u -ArgumentList "-d", "\\.\USBPcap$i", "-o", "`"$OutDir\hub$i.pcap`"", "-A" `
        -WindowStyle Hidden -PassThru
}
$end = (Get-Date).AddSeconds($MaxSeconds)
while ((Get-Date) -lt $end -and -not (Test-Path "$OutDir\STOP")) { Start-Sleep -Milliseconds 500 }
Start-Sleep -Seconds 1
$procs | ForEach-Object { try { Stop-Process -Id $_.Id -Force } catch {} }
"bitti $(Get-Date -Format o)" | Add-Content "$OutDir\status.txt"
