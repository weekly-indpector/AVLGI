@echo off
setlocal

cd /d "%~dp0frontend"

if not exist ".env.production.local" if not exist ".env.local" (
  echo [ERROR] AWS frontend endpoint configuration not found.
  echo Run "python deploy_aws.py wizard" first to deploy to AWS.
  exit /b 1
)

if not exist "dist" (
  echo Building frontend bundle...
  call npm run build
  if errorlevel 1 exit /b 1
)

echo ========================================================================
echo Starting AVLGI Web App (connected to your live AWS backend)
echo Open in your browser: http://127.0.0.1:4173
echo Press Ctrl+C to stop the local web preview server.
echo ========================================================================
npm run preview -- --host 127.0.0.1 --port 4173
