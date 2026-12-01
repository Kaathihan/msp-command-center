param(
    [string]$DbPath = "$env:TEMP\msp-demo.db",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
if (Test-Path $DbPath) { Remove-Item $DbPath -Force }

& .venv\Scripts\msp-command-center.exe init-demo --db $DbPath

$proc = Start-Process -FilePath ".venv\Scripts\msp-command-center.exe" `
    -ArgumentList "serve", "--host", "127.0.0.1", "--port", "$Port", "--db", $DbPath, "--quiet" `
    -PassThru -WindowStyle Hidden

try {
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -Method Get
            break
        } catch {
            Start-Sleep -Milliseconds 200
        }
    }
    Write-Host "=== Health Check ==="
    $health | ConvertTo-Json -Depth 4

    Write-Host "=== Executive Markdown Report (acme-fin) ==="
    Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/clients/acme-fin/report?format=md" -Method Get
} finally {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force
    }
}
