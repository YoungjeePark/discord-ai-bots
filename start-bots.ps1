$ErrorActionPreference = "Stop"

$gptScript   = Join-Path $PSScriptRoot "start-gpt-bot.ps1"
$geminiScript = Join-Path $PSScriptRoot "start-gemini-bot.ps1"

$wt = (Get-Command wt -ErrorAction SilentlyContinue).Source

if ($wt) {
    # Windows Terminal: open each bot in its own tab
    # `;` must be backtick-escaped so PowerShell passes it literally to wt
    & $wt new-tab --title "GPT Bot" powershell -ExecutionPolicy Bypass -NoExit -File "$gptScript" `; new-tab --title "Gemini Bot" powershell -ExecutionPolicy Bypass -NoExit -File "$geminiScript"
    Write-Host "Opened GPT Bot and Gemini Bot as tabs in Windows Terminal."
} else {
    # Fallback: separate windows
    $powershellExe = (Get-Command powershell -ErrorAction SilentlyContinue).Source
    Start-Process -FilePath $powershellExe -ArgumentList @(
        "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $gptScript
    )
    Start-Process -FilePath $powershellExe -ArgumentList @(
        "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $geminiScript
    )
    Write-Host "Windows Terminal not found. Opened bots in separate windows."
}
