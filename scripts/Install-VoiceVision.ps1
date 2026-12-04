param([string]$Python='python')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
if ($Python -eq 'python') {
    $bundled=Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if(Test-Path -LiteralPath $bundled){$Python=$bundled}
}
$environment=Join-Path $projectRoot '.tools\service-env'
$servicePython=Join-Path $environment 'Scripts\python.exe'
if(-not (Test-Path -LiteralPath $servicePython)) {
    & $Python -m venv --system-site-packages $environment
    if($LASTEXITCODE -ne 0){throw 'Could not create local service environment'}
}
& $servicePython -m pip install -r (Join-Path $projectRoot 'server\requirements.txt')
if($LASTEXITCODE -ne 0){throw 'Voice/vision dependency installation failed'}
$env:AR_WHISPER_INSTALL_PATH=Join-Path $projectRoot '.tools\models\whisper-base'
& $servicePython -c "import os; from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-base',local_dir=os.environ['AR_WHISPER_INSTALL_PATH'],allow_patterns=['config.json','model.bin','tokenizer.json','vocabulary.*'])"
if($LASTEXITCODE -ne 0){throw 'Local speech-model installation failed'}
Write-Host 'Local voice recognition and tangram vision dependencies are ready.'
