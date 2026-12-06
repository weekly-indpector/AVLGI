#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================================================"
echo "AVLGI Women's NGO Management System — AWS Deployment Setup Wizard"
echo "========================================================================"

DISTRO="unknown"
if [[ -f /etc/os-release ]]; then
  # shellcheck disable=SC1091
  source /etc/os-release
  DISTRO="${ID:-unknown}"
fi
echo "Detected OS/Distro: $DISTRO ($(uname -s))"

missing=0

check_cmd() {
  local cmd="$1"
  local label="$2"
  if command -v "$cmd" >/dev/null 2>&1; then
    echo "  [OK] $label: $(command -v "$cmd")"
  else
    echo "  [MISSING] $label ($cmd)"
    missing=1
  fi
}

echo ""
echo "[1/4] Checking prerequisites..."
check_cmd python3 "Python 3"
check_cmd node "Node.js"
check_cmd npm "npm"
check_cmd aws "AWS CLI"

if [[ "$missing" -ne 0 ]]; then
  echo ""
  echo "Please install the missing prerequisite(s) and re-run ./setup_aws.sh:"
  case "$DISTRO" in
    arch|endeavouros|manjaro)
      echo "  sudo pacman -S --needed python python-pip nodejs npm aws-cli-v2"
      echo "  (If aws-cli-v2 is not in your pacman repos, install AWS CLI v2 from https://aws.amazon.com/cli/ or AUR: yay -S aws-cli-v2)"
      ;;
    ubuntu|debian|pop|linuxmint)
      echo "  sudo apt update && sudo apt install -y python3 python3-venv python3-pip nodejs npm unzip curl"
      echo "  Install AWS CLI v2: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"
      ;;
    fedora|rhel|centos|rocky)
      echo "  sudo dnf install -y python3 python3-pip nodejs npm unzip curl"
      echo "  Install AWS CLI v2: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"
      ;;
    *)
      echo "  Install Python 3.10+, Node.js 18+, npm, and AWS CLI v2, then re-run ./setup_aws.sh."
      ;;
  esac
  exit 1
fi

echo ""
echo "[2/4] Checking AWS CLI version..."
aws --version || true

echo ""
echo "[3/4] Setting up Python virtual environment (.venv) & Boto3..."
if [[ ! -d ".venv" ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install -r backend/requirements.txt

echo ""
echo "[4/4] Checking frontend dependencies..."
if [[ ! -d "frontend/node_modules" ]]; then
  echo "  Installing frontend npm packages..."
  (cd frontend && npm install)
else
  echo "  [OK] frontend/node_modules already present."
fi

echo ""
echo "Launching AVLGI AWS Deployment Wizard..."
echo "Tip: Pass --dry-run to preview without creating any AWS resources."
echo ""
exec python3 deploy_aws.py wizard "$@"
