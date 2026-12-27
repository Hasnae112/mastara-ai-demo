# Installe si besoin, puis lance MASTARA AI sur ce poste.
# L'application n'est joignable que depuis cette machine. Elle demarre aussi sans Ollama ni Tesseract.
#   -Port N                premier port essaye (8560 par defaut)
#   -SansNavigateur        n'ouvre pas le navigateur
#   -OllamaScript CHEMIN   script qui demarre Ollama, si la commande "ollama" n'est pas installee
param([string]$OllamaScript = $env:MASTARA_OLLAMA_START, [int]$Port = 8560, [switch]$SansNavigateur)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$Marque = '.venv\installe.txt'

function Test-Ollama {
    try { Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2 | Out-Null; $true } catch { $false }
}
function Test-PortLibre([int]$Numero) {
    $ecoute = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Numero)
    try { $ecoute.Start(); $true } catch { $false } finally { $ecoute.Stop() }
}

if (-not (Test-Path $Python)) {
    Write-Host 'Premiere installation : creation de l environnement Python...'
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Python 3.11 est necessaire : https://www.python.org/downloads/' }
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 est necessaire : https://www.python.org/downloads/' }
}
$Empreinte = (Get-FileHash requirements.txt).Hash
if (-not (Test-Path $Marque) -or (Get-Content $Marque) -ne $Empreinte) {
    Write-Host 'Installation des dependances, quelques minutes la premiere fois...'
    & $Python -m pip install --disable-pip-version-check -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installation des dependances impossible. Verifiez la connexion internet.' }
    Set-Content $Marque $Empreinte
}

if (-not $OllamaScript) {
    $OllamaScript = [Environment]::GetEnvironmentVariable('MASTARA_OLLAMA_START', 'User')
}
if (Test-Ollama) {
    Write-Host 'Ollama est deja demarre.'
} elseif ($OllamaScript -and (Test-Path $OllamaScript)) {
    Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$OllamaScript`""
    foreach ($i in 1..20) { if (Test-Ollama) { break }; Start-Sleep -Seconds 1 }
} elseif (Get-Command ollama -ErrorAction SilentlyContinue) {
    $env:OLLAMA_NO_CLOUD = '1'
    Start-Process ollama -ArgumentList 'serve' -WindowStyle Hidden
    foreach ($i in 1..20) { if (Test-Ollama) { break }; Start-Sleep -Seconds 1 }
} else {
    Write-Host 'Ollama introuvable : le reste de l application fonctionne.'
}

while (-not (Test-PortLibre $Port)) { $Port++ }
$Adresse = "http://127.0.0.1:$Port"
Write-Host ''
Write-Host "MASTARA AI : $Adresse"
Write-Host 'Pour arreter : Ctrl+C dans cette fenetre.'
if (-not $SansNavigateur) {
    Start-Job -ArgumentList $Adresse -ScriptBlock {
        param($Url)
        foreach ($i in 1..60) {
            try { Invoke-RestMethod "$Url/_stcore/health" -TimeoutSec 2 | Out-Null; Start-Process $Url; break }
            catch { Start-Sleep -Seconds 1 }
        }
    } | Out-Null
}
& $Python -m streamlit run app.py --server.address 127.0.0.1 --server.port $Port --server.headless true
