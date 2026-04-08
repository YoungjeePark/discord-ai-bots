$ErrorActionPreference = "Stop"

function Get-PythonLauncher {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        return @{ Command = "py"; Prefix = @("-3") }
    }

    if (Get-Command python -ErrorAction SilentlyContinue) {
        return @{ Command = "python"; Prefix = @() }
    }

    throw "Python 3 executable was not found. Install Python 3 first."
}

$python = Get-PythonLauncher
$root = $PSScriptRoot
$bots = @("gpt-bot", "gemini-bot")

foreach ($bot in $bots) {
    $botDir = Join-Path $root $bot
    $venvPython = Join-Path $botDir ".venv\Scripts\python.exe"
    $envFile = Join-Path $botDir ".env"
    $envExample = Join-Path $botDir ".env.example"

    Write-Host ""
    Write-Host "==> Configuring $bot"

    if (-not (Test-Path $venvPython)) {
        Write-Host "Creating virtualenv: $bot"
        $createVenvArgs = $python.Prefix + @("-m", "venv", (Join-Path $botDir ".venv"))
        & $python.Command @createVenvArgs
    }

    Write-Host "Upgrading pip: $bot"
    & $venvPython -m pip install --upgrade pip

    Write-Host "Installing dependencies: $bot"
    & $venvPython -m pip install -r (Join-Path $botDir "requirements.txt")

    $pythonVersion = & $venvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ([version]$pythonVersion -ge [version]"3.13") {
        Write-Host "Installing Python 3.13 audioop compatibility package: $bot"
        & $venvPython -m pip install audioop-lts
    }

    if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
        Copy-Item $envExample $envFile
        Write-Host "Created .env from template: $bot"
    }
}

Write-Host ""
Write-Host "Done: virtualenv creation and dependency installation finished for both bots."
Write-Host "Fill in the real tokens and API keys in each .env file before starting the bots."
