param(
    [ValidateSet("all", "app1", "app2")]
    [string]$Target = "all"
)

$root = $PSScriptRoot

function Deploy($name, $path) {
    Write-Host "`n==> Deploying $name ..." -ForegroundColor Cyan
    Push-Location "$root\$path"
    func azure functionapp publish $name --build remote
    $ok = $?
    Pop-Location
    if ($ok) { Write-Host "==> $name OK" -ForegroundColor Green }
    else      { Write-Host "==> $name FAILED" -ForegroundColor Red }
    return $ok
}

if ($Target -eq "all" -or $Target -eq "app1") {
    Deploy "funcapp-whatsapp-ai" "apps\funcapp-whatsapp-ai"
}
if ($Target -eq "all" -or $Target -eq "app2") {
    Deploy "funcapp-sap-integration" "apps\funcapp-sap-integration"
}
