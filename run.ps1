param([ValidateSet('test','lint','app','data','snapshot','universe','market','catalog','decisions','adjustment-audit','labels','pilot','retrieval-full','corpus-select','attachments','snapshot-manifest','snapshot-inventory')][string]$Task = 'app')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $pythonExe)) { throw 'Missing .venv. See README.md for setup.' }
switch ($Task) {
  'test' { & $pythonExe -m pytest -q tests }
  'lint' { & $pythonExe -m ruff check app.py src tests }
  'app' { & $pythonExe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false }
  'data' { & $pythonExe -m pit_haf.data.vnstock_provider --symbol FPT --start 2024-01-01 --end 2024-06-30 }
  'universe' { & $pythonExe -m pit_haf.data.vn30_universe }
  'market' { & $pythonExe -m pit_haf.data.market_panel }
  'catalog' { & $pythonExe -m pit_haf.ingestion.hose_catalog }
  'decisions' { & $pythonExe -m pit_haf.evaluation.decision_points }
  'adjustment-audit' { & $pythonExe -m pit_haf.evaluation.price_adjustment_audit }
  'labels' { & $pythonExe -m pit_haf.evaluation.outcome_labels }
  'corpus-select' { & $pythonExe -m pit_haf.ingestion.corpus_selection }
  'attachments' { & $pythonExe -m pit_haf.ingestion.attachment_resolver }
  'snapshot-manifest' { & $pythonExe -m pit_haf.ingestion.attachment_manifest }
  'snapshot-inventory' { & $pythonExe -m pit_haf.ingestion.snapshot_inventory }
  'pilot' { & $pythonExe -m pit_haf.evaluation.pilot_retrieval }
  'retrieval-full' {
    & $pythonExe -m pit_haf.evaluation.pilot_retrieval `
      --all-tickers `
      --pilot-decisions data/experiments/vn30_full_retrieval_decision_points.csv `
      --audit data/experiments/vn30_full_retrieval_audit.csv `
      --summary data/experiments/vn30_full_retrieval_summary.json
  }
  'snapshot' {
    & $pythonExe -m pit_haf.ingestion.raw_snapshot `
      --manifest data/documents/fpt_official_2024.jsonl `
      --output data/raw `
      --ticker FPT `
      --allowed-host fpt.com
  }
}
exit $LASTEXITCODE
