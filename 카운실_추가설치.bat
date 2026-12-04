@echo off
cd /d "%~dp0"
where claude >nul 2>nul || winget install --id Anthropic.ClaudeCode -e --accept-package-agreements --accept-source-agreements
where codex >nul 2>nul || call npm install -g @openai/codex
where gemini >nul 2>nul || call npm install -g @google/gemini-cli
where docker >nul 2>nul || winget install --id Docker.DockerDesktop -e --accept-package-agreements --accept-source-agreements
echo Done. Log in with: claude / codex login / gemini  (open a NEW cmd window)
pause
