$ErrorActionPreference = "Stop"
$env:PATH = "d:\Development\.tools\node;$env:PATH"

Write-Host "Starting Project Connect Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "d:\Development\backend\.venv\Scripts\uvicorn.exe" `
    -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory "d:\Development\backend" `
    -PassThru

Write-Host "Starting Project Connect Frontend (http://localhost:5173)..." -ForegroundColor Cyan
$frontend = Start-Process -FilePath "d:\Development\.tools\node\npm.cmd" `
    -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173" `
    -WorkingDirectory "d:\Development\frontend" `
    -PassThru

Write-Host "Both servers running. Press Ctrl+C to stop." -ForegroundColor Green
try {
    Wait-Process -Id $backend.Id, $frontend.Id
} finally {
    if (!$backend.HasExited) { Stop-Process -Id $backend.Id -Force }
    if (!$frontend.HasExited) { Stop-Process -Id $frontend.Id -Force }
}
