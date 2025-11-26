# PowerShell script to run transfer suite
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Definition)
python $RepoRoot\tests\run_suite.py --scenarios $RepoRoot\tests\integration\transfer_cases.json
