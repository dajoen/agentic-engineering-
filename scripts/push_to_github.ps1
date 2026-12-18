param(
    [string]$RepoUrl = "https://github.com/dajoen/agentic-engineering-.git"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot

try {
    Write-Host "============================================================" -ForegroundColor Yellow
    Write-Host " Pushing Agentic DevOps Framework naar: $RepoUrl" -ForegroundColor Yellow
    Write-Host "============================================================" -ForegroundColor Yellow

    if (-not (Test-Path ".git")) {
        git init -b main
    }

    $remotes = git remote
    if ($remotes -contains "origin") {
        git remote set-url origin $RepoUrl
    } else {
        git remote add origin $RepoUrl
    }

    git add .
    $staged = git diff --cached --name-only
    if ($staged) {
        git commit -m "feat: initial agentic DevOps framework (no-MCP, skills, subagents & evidence hooks)"
    } else {
        Write-Host "Geen nieuwe wijzigingen om te committen."
    }

    git rev-parse --verify HEAD | Out-Null
    git branch -M main

    git push -u origin main
    Write-Host "Klaar! Repository bijgewerkt." -ForegroundColor Green
} finally {
    Pop-Location
}
