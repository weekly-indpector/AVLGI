#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/frontend"

if [[ ! -f ".env.production.local" ]] && [[ ! -f ".env.local" ]]; then
  echo "[ERROR] AWS frontend endpoint configuration not found."
  echo "Run ./setup_aws.sh (or python3 deploy_aws.py wizard) first to deploy to AWS."
  exit 1
fi

if [[ ! -d "dist" ]]; then
  echo "Building frontend bundle..."
  npm run build
fi

echo "========================================================================"
echo "Starting AVLGI Web App (connected to your live AWS backend)"
echo "Open in your browser: http://127.0.0.1:4173"
echo "Press Ctrl+C to stop the local web preview server."
echo "========================================================================"
exec npm run preview -- --host 127.0.0.1 --port 4173
