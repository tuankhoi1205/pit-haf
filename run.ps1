param(
  [ValidateSet('test','lint','app','streamlit','frontend-install','frontend-build','frontend-dev','data','pit-demo','doctor','pilot-data','corpus-merge','corpus-coverage','llm-pilot','quote-audit','company-report','development-cases','development-evaluate','retrieval-study','table-evidence','ocr-preview','ocr-numeric-audit','ocr-cell-links','backtest-synthetic','backtest-timed','backtest-corporate','market-snapshot','index-crosscheck','calendar-audit','corporate-actions','event-catalog','price-witness','trade-prices','price-conflicts','price-panel','execution-costs','agent-workflow','scoped-agent-workflow','qualified-agent-workflow','structured-worker','structured-coverage','readable-coverage','qualified-table-coverage','panel-caption-coverage','prepared-cell-selection','cell-order-diagnostic','guarded-cell-review','concept-cell-review','statement-probe','statement-probe-v02','final-market','publication-evidence','publication-evidence-v11','publication-evidence-v12','final-statement-tool','final-pipeline','final-evaluation','final-evaluation-v11','final-claim-labels','final-pipeline-reports-only','final-pipeline-thinking','final-pipeline-instruct','final-pipeline-v2','final-debias','final-claim-check','final-claim-replication','final-price-line','final-number-check','final-citation-repair','final-number-format','final-statement-units','final-portfolio-frictions','final-field-order','final-rerun-noise','final-runtime-diagnostic','final-test-lock')]
  [string]$Task = 'app',
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$TaskArgs
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.venv312\Scripts\python.exe')) {
  $pythonExe = Join-Path $PSScriptRoot '.venv312\Scripts\python.exe'
}
if (!(Test-Path -LiteralPath $pythonExe)) { throw 'Missing .venv. See README.md for setup.' }
switch ($Task) {
  'test' {
    $pitTestRoot = Join-Path $PSScriptRoot 'outputs\test-tmp'
    $pitRunTemp = Join-Path $pitTestRoot ([guid]::NewGuid().ToString('N'))
    if (Test-Path -LiteralPath $pitRunTemp) { throw 'Test temporary directory already exists.' }
    New-Item -ItemType Directory -Path $pitRunTemp -Force | Out-Null
    $pitOriginalTemp = $env:TEMP
    $pitOriginalTmp = $env:TMP
    try {
      $env:TEMP = $pitRunTemp
      $env:TMP = $pitRunTemp
      & $pythonExe -m pytest -q --basetemp (Join-Path $pitRunTemp 'pytest') -p no:cacheprovider @TaskArgs
    } finally {
      $env:TEMP = $pitOriginalTemp
      $env:TMP = $pitOriginalTmp
    }
  }
  'lint' { & $pythonExe -m ruff check app.py src tests }
  'app' {
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'frontend\dist\index.html'))) {
      throw 'Missing frontend build. Run pnpm install --frozen-lockfile and pnpm build inside frontend. See README.md.'
    }
    & $pythonExe -m uvicorn pit_haf.ui.api:app --host 127.0.0.1 --port 8501 @TaskArgs
  }
  'streamlit' { & $pythonExe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502 --browser.gatherUsageStats false }
  'frontend-install' { & (Join-Path $PSScriptRoot 'scripts\frontend.ps1') -Mode install }
  'frontend-build' { & (Join-Path $PSScriptRoot 'scripts\frontend.ps1') -Mode build }
  'frontend-dev' { & (Join-Path $PSScriptRoot 'scripts\frontend.ps1') -Mode dev }
  'data' { & $pythonExe -m pit_haf.data.vnstock_provider --symbol FPT --start 2024-01-01 --end 2024-06-30 }
  'pit-demo' { & $pythonExe -m pit_haf.data.point_in_time --demo }
  'doctor' { & $pythonExe -m pit_haf.research.doctor @TaskArgs }
  'pilot-data' { & $pythonExe -m pit_haf.data.pilot @TaskArgs }
  'corpus-coverage' { & $pythonExe -m pit_haf.data.coverage @TaskArgs }
  'corpus-merge' { & $pythonExe -m pit_haf.data.corpus @TaskArgs }
  'llm-pilot' { & $pythonExe -m pit_haf.llm.pilot @TaskArgs }
  'quote-audit' { & $pythonExe -m pit_haf.research.quote_replay @TaskArgs }
  'company-report' { & $pythonExe -X utf8 -m pit_haf.research.reports @TaskArgs }
  'development-cases' { & $pythonExe -X utf8 -m pit_haf.research.casepack @TaskArgs }
  'development-evaluate' { & $pythonExe -X utf8 -m pit_haf.research.evaluation @TaskArgs }
  'retrieval-study' { & $pythonExe -X utf8 -m pit_haf.research.retrieval_study @TaskArgs }
  'table-evidence' { & $pythonExe -X utf8 -m pit_haf.research.table_evidence @TaskArgs }
  'ocr-preview' { & $pythonExe -X utf8 -m pit_haf.research.ocr_preview @TaskArgs }
  'ocr-numeric-audit' { & $pythonExe -X utf8 -m pit_haf.research.ocr_numeric @TaskArgs }
  'ocr-cell-links' { & $pythonExe -X utf8 -m pit_haf.research.ocr_cell_links @TaskArgs }
  'backtest-synthetic' { & $pythonExe -X utf8 -m pit_haf.backtest.runner @TaskArgs }
  'backtest-timed' { & $pythonExe -X utf8 -m pit_haf.backtest.timed_runner @TaskArgs }
  'backtest-corporate' { & $pythonExe -X utf8 -m pit_haf.backtest.corporate_execution_runner @TaskArgs }
  'market-snapshot' { & $pythonExe -X utf8 -m pit_haf.research.market_snapshot @TaskArgs }
  'index-crosscheck' { & $pythonExe -X utf8 -m pit_haf.research.index_crosscheck @TaskArgs }
  'calendar-audit' { & $pythonExe -X utf8 -m pit_haf.research.calendar_audit @TaskArgs }
  'corporate-actions' { & $pythonExe -X utf8 -m pit_haf.research.corporate_runner @TaskArgs }
  'event-catalog' { & $pythonExe -X utf8 -m pit_haf.research.event_catalog @TaskArgs }
  'price-witness' { & $pythonExe -X utf8 -m pit_haf.research.price_witnesses @TaskArgs }
  'trade-prices' { & $pythonExe -X utf8 -m pit_haf.research.trade_prices @TaskArgs }
  'price-conflicts' { & $pythonExe -X utf8 -m pit_haf.research.price_conflicts @TaskArgs }
  'price-panel' { & $pythonExe -X utf8 -m pit_haf.research.price_panel @TaskArgs }
  'execution-costs' { & $pythonExe -X utf8 -m pit_haf.research.execution_costs @TaskArgs }
  'guarded-cell-review' { & $pythonExe -X utf8 -m pit_haf.research.guarded_cell_review @TaskArgs }
  'concept-cell-review' { & $pythonExe -X utf8 -m pit_haf.research.concept_cell_review @TaskArgs }
  'statement-probe' { & $pythonExe -X utf8 -m pit_haf.research.statement_probe @TaskArgs }
  'statement-probe-v02' { & $pythonExe -X utf8 -m pit_haf.research.statement_probe_v02 @TaskArgs }
  'final-market' { & $pythonExe -X utf8 -m pit_haf.research.final_market @TaskArgs }
  'publication-evidence' { & $pythonExe -X utf8 -m pit_haf.research.publication_evidence @TaskArgs }
  'publication-evidence-v11' { & $pythonExe -X utf8 -m pit_haf.research.publication_evidence_v11 @TaskArgs }
  'publication-evidence-v12' { & $pythonExe -X utf8 -m pit_haf.research.publication_evidence_v12 @TaskArgs }
  'final-statement-tool' { & $pythonExe -X utf8 -m pit_haf.research.final_statement_tool @TaskArgs }
  'final-pipeline' { & $pythonExe -X utf8 -m pit_haf.research.final_pipeline @TaskArgs }
  'final-evaluation' { & $pythonExe -X utf8 -m pit_haf.research.final_evaluation @TaskArgs }
  'final-evaluation-v11' { & $pythonExe -X utf8 -m pit_haf.research.final_evaluation_v11 @TaskArgs }
  'final-claim-labels' { & $pythonExe -X utf8 -m pit_haf.research.final_claim_labels @TaskArgs }
  'final-pipeline-reports-only' { & $pythonExe -X utf8 -m pit_haf.research.final_pipeline_reports_only @TaskArgs }
  'final-test-lock' { & $pythonExe -X utf8 -m pit_haf.research.final_test_lock @TaskArgs }
  'final-pipeline-thinking' { & $pythonExe -X utf8 -m pit_haf.research.final_pipeline_thinking @TaskArgs }
  'final-pipeline-instruct' { & $pythonExe -X utf8 -m pit_haf.research.final_pipeline_instruct @TaskArgs }
  'final-pipeline-v2' { & $pythonExe -X utf8 -m pit_haf.research.final_pipeline_v2 @TaskArgs }
  'final-debias' { & $pythonExe -X utf8 -m pit_haf.research.final_debias @TaskArgs }
  'final-claim-check' { & $pythonExe -X utf8 -m pit_haf.research.final_claim_check @TaskArgs }
  'final-claim-replication' { & $pythonExe -X utf8 -m pit_haf.research.final_claim_replication @TaskArgs }
  'final-price-line' { & $pythonExe -X utf8 -m pit_haf.research.final_price_line @TaskArgs }
  'final-number-check' { & $pythonExe -X utf8 -m pit_haf.research.final_number_check @TaskArgs }
  'final-citation-repair' { & $pythonExe -X utf8 -m pit_haf.research.final_citation_repair @TaskArgs }
  'final-number-format' { & $pythonExe -X utf8 -m pit_haf.research.final_number_format @TaskArgs }
  'final-statement-units' { & $pythonExe -X utf8 -m pit_haf.research.final_statement_units @TaskArgs }
  'final-portfolio-frictions' { & $pythonExe -X utf8 -m pit_haf.research.final_portfolio_frictions @TaskArgs }
  'final-field-order' { & $pythonExe -X utf8 -m pit_haf.research.final_field_order @TaskArgs }
  'final-rerun-noise' { & $pythonExe -X utf8 -m pit_haf.research.final_rerun_noise @TaskArgs }
  'final-runtime-diagnostic' { & $pythonExe -X utf8 -m pit_haf.research.final_runtime_diagnostic @TaskArgs }
  'cell-order-diagnostic' { & $pythonExe -X utf8 -m pit_haf.research.cell_order_diagnostic @TaskArgs }
  'prepared-cell-selection' { & $pythonExe -X utf8 -m pit_haf.research.prepared_cell_selection @TaskArgs }
  'panel-caption-coverage' { & $pythonExe -X utf8 -m pit_haf.research.panel_caption_coverage @TaskArgs }
  'qualified-table-coverage' { & $pythonExe -X utf8 -m pit_haf.research.qualified_table_coverage @TaskArgs }
  'readable-coverage' { & $pythonExe -X utf8 -m pit_haf.research.readable_coverage @TaskArgs }
  'structured-coverage' { & $pythonExe -X utf8 -m pit_haf.research.structured_coverage @TaskArgs }
  'structured-worker' { & $pythonExe -X utf8 -m pit_haf.research.structured_worker @TaskArgs }
  'qualified-agent-workflow' { & $pythonExe -X utf8 -m pit_haf.research.qualified_agent_workflow @TaskArgs }
  'scoped-agent-workflow' { & $pythonExe -X utf8 -m pit_haf.research.scoped_agent_workflow @TaskArgs }
  'agent-workflow' { & $pythonExe -X utf8 -m pit_haf.research.agent_workflow @TaskArgs }
}
exit $LASTEXITCODE
