param(
    [string]$RepoUrl = "https://github.com/dajoen/agentic-engineering-.git",
    [string]$CommitMessage = ""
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

    git rev-parse --verify HEAD 2>$null | Out-Null
    $hasCommits = ($LASTEXITCODE -eq 0)

    if (-not $hasCommits) {
        git add .
        $msg = if ($CommitMessage) { $CommitMessage } else { "feat: initial agentic DevOps framework (no-MCP, skills, subagents & evidence hooks)" }
        git commit -m $msg
    } else {
        $staged = git diff --cached --name-only
        if ($staged) {
            $msg = if ($CommitMessage) { $CommitMessage } else { "chore: update agentic DevOps framework" }
            git commit -m $msg
        } else {
            $status = git status --short
            if ($status) {
                Write-Host "Let op: er zijn niet-gestagede wijzigingen (worden NIET blind toegevoegd):" -ForegroundColor Yellow
                Write-Host $status
                Write-Host "Stage gewenste bestanden eerst met 'git add <bestanden>' en draai dit script opnieuw." -ForegroundColor Yellow
            } else {
                Write-Host "Geen nieuwe wijzigingen om te committen."
            }
        }
    }

    $currentBranch = (git rev-parse --abbrev-ref HEAD).Trim()
    Write-Host "Nu pushen van branch '$currentBranch' naar origin/$currentBranch..."
    git push -u origin $currentBranch
    Write-Host "Klaar! Repository bijgewerkt." -ForegroundColor Green
} finally {
    Pop-Location
}
