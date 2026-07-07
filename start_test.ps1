$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

for ($i = 1; $i -le 12; $i++) {
    $dir = Join-Path $projectRoot "tmp_$i"
    Start-Process powershell -WorkingDirectory $dir `
        -ArgumentList "-NoExit", "python", (Join-Path $projectRoot "src/main.py"), "ai_client"
    Start-Sleep -Milliseconds 200
}

Write-Host "Launched 12 AI clients."
