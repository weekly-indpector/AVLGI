# AVLGI AWS Quick-Start Checklist

> **Security & Cost Notice:** Never share AWS passwords, MFA codes, or access keys. AWS resources are **not** guaranteed free; charges depend on your account eligibility, region, usage, and pricing.

## 1. Install Prerequisites
- **Arch Linux**: `sudo pacman -Syu --needed python python-pip nodejs npm aws-cli-v2 git`
- **Ubuntu/Debian**: `sudo apt update && sudo apt install -y python3 python3-venv python3-pip nodejs npm curl unzip git` + AWS CLI v2

## 2. Configure Your `avlgi` AWS Profile
- **SSO**: `aws configure sso --profile avlgi` (then `aws sso login --profile avlgi`)
- **OR IAM Keys**: `aws configure --profile avlgi` (Region: `ap-south-1`, Format: `json`)

## 3. Verify AWS Account
```bash
aws sts get-caller-identity --profile avlgi
```

## 4. Deploy Everything (Interactive Wizard)
```bash
cd ~/Projects/AVLGI
./setup_aws.sh
```
- Review Account ID, Region (`ap-south-1`), Resource List, and Cost Notice.
- Confirm your account (`y`), type `DEPLOY` to approve, and set/auto-generate your Cognito demo password.

## 5. Open the App & View Demo Credentials
```bash
cat .avlgi_aws_demo_credentials.txt
./start_aws_frontend.sh
```
Open `http://127.0.0.1:4173` in your browser.

## 6. Verify Health Anytime
```bash
source .venv/bin/activate
python3 verify_aws.py
```

## 7. Clean Up After Your Demo
```bash
source .venv/bin/activate
python3 cleanup_aws.py                    # Dry-run preview
python3 cleanup_aws.py --confirm-cleanup  # Deletes AVLGI AWS resources & resets local .env
```
*(Deleting resources stops future charges, but does not refund charges already incurred.)*
