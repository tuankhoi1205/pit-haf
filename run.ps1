param([ValidateSet('test','lint','app','data','api','frontend','check')][string]$Task = 'app')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $pythonExe)) { throw 'Missing .venv. See README.md for setup.' }
switch ($Task) {
  'test'     { & $pythonExe -m pytest -q }
  'lint'     { & $pythonExe -m ruff check app.py src tests }
  'app'      { & $pythonExe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false }
  'api'      { & $pythonExe -m uvicorn pit_haf.api.server:app --host 0.0.0.0 --port 8000 --reload }
  'frontend' { & npm --prefix frontend run dev }
  'check'    {
    Write-Host "--- KIỂM TRA TRẠNG THÁI HỆ THỐNG PI-HAF ---" -ForegroundColor Cyan
    try {
      $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -Method Get -TimeoutSec 3
      Write-Host "[OK] Backend FastAPI: ONLINE (Service: $($resp.service), Phiên bản: $($resp.version))" -ForegroundColor Green
    } catch {
      Write-Host "[X] Backend FastAPI: CHƯA CHẠY. Vui lòng mở 1 cửa sổ PowerShell và gõ: .\run.ps1 api" -ForegroundColor Red
    }
  }
  'data'     { & $pythonExe -m pit_haf.data.vnstock_provider --symbol FPT --start 2024-01-01 --end 2024-06-30 }
}
exit $LASTEXITCODE
