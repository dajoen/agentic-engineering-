param(
    [string]$RepoUrl = "git@github.com:dajoen/agentic-engineering-.git",
    [string]$CommitMessage = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot

try {
    Write-Host "============================================================" -ForegroundColor Yellow
    Write-Host " Pushing Agentic DevOps Framework to: $RepoUrl" -ForegroundColor Yellow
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
        $msg = if ($CommitMessage) { $CommitMessage } else { "feat: initial agentic DevOps framework (MCP & CLI, skills, subagents & evidence hooks)" }
        git commit -m $msg
    } else {
        $staged = git diff --cached --name-only
        if ($staged) {
            $msg = if ($CommitMessage) { $CommitMessage } else { "chore: update agentic DevOps framework" }
            git commit -m $msg
        } else {
            $status = git status --short
            if ($status) {
                Write-Host "Notice: unstaged changes detected (NOT auto-staged):" -ForegroundColor Yellow
                Write-Host $status
                Write-Host "Stage desired files first with 'git add <files>' and re-run this script." -ForegroundColor Yellow
            } else {
                Write-Host "No new changes to commit."
            }
        }
    }

    $currentBranch = (git rev-parse --abbrev-ref HEAD).Trim()
    Write-Host "Pushing branch '$currentBranch' to origin/$currentBranch..."
    git push -u origin $currentBranch
    Write-Host "Done! Repository updated." -ForegroundColor Green
} finally {
    Pop-Location
}
