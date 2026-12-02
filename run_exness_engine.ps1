$ErrorActionPreference = "Continue"
$WorkDir = "C:\Users\user\forex-quant-risk-engine"
$Mt5Exe = "C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe"
$PythonExe = (Get-Command python).Source

Set-Location $WorkDir

$mt5Proc = Get-Process -Name "terminal64" -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Mt5Exe }
if (-not $mt5Proc) {
    Start-Process -FilePath $Mt5Exe
    Start-Sleep -Seconds 12
}

& $PythonExe "$WorkDir\multi_forex_quant_bot.py"
& $PythonExe "$WorkDir\analyze_performance.py"

# Sync live telemetry files to GitHub master for Streamlit Cloud
git add -f live_account_snapshot.json fqre_rich_audit.csv execution_audit_report.txt trade_log.csv bot_execution.log 2>$null
$staged = git diff --cached --name-only
if ($staged) {
    git commit -m "chore(telemetry): live local MT5 snapshot & console sync" 2>$null | Out-Null
    git pull --rebase --autostash origin master 2>$null | Out-Null
    git push origin master 2>$null | Out-Null
}
exit 0
