# Tarea diaria en el PC: lluvia IMERG (Windows, IPv6) -> RAT en WSL -> commit y push de data/rat.
# GitHub Actions publica la página al recibir el push.
$ErrorActionPreference = 'Stop'
$repo  = 'E:\Documentos\Code\RAT\colombia-reservoir-watch'
$cache = 'E:\Documentos\Code\RAT\rat_cache'
# Ruta completa: la tarea programada puede arrancar con otro PATH.
$py    = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
New-Item -ItemType Directory -Force "$cache\logs" | Out-Null
Start-Transcript -Append "$cache\logs\diario_$(Get-Date -Format yyyyMMdd).log" | Out-Null
try {
    $hoy = Get-Date
    & $py -I "$repo\operacion\bajar_imerg_sub.py" $hoy.AddDays(-20).ToString('yyyy-MM-dd') $hoy.AddDays(-2).ToString('yyyy-MM-dd') '-77.0,1.2,-75.0,3.4' "$cache\imerg_sub"
    if ($LASTEXITCODE -ne 0) { throw "Falló la descarga de IMERG ($LASTEXITCODE)" }
    wsl -d Ubuntu -- bash /mnt/e/Documentos/Code/RAT/colombia-reservoir-watch/operacion/diario_rat.sh
    if ($LASTEXITCODE -ne 0) { throw "Falló la corrida de RAT ($LASTEXITCODE)" }
    git -C $repo pull --rebase --autostash --quiet
    git -C $repo add data/rat
    git -C $repo diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git -C $repo commit --quiet -m "Datos RAT al $($hoy.AddDays(-4).ToString('yyyy-MM-dd'))"
        git -C $repo push --quiet
        if ($LASTEXITCODE -ne 0) { throw "Falló el push ($LASTEXITCODE)" }
    } else { Write-Output 'Sin cambios en data/rat' }
} finally { Stop-Transcript | Out-Null }
