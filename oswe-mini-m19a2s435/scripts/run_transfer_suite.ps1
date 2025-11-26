# PowerShell script to run transfer suite on Windows
Write-Output "Running transfer suite..."
python .\tests\run_suite.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
