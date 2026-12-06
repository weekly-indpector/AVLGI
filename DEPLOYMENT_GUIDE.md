# AVLGI Technical Deployment Guide

This document describes the technical architecture, configuration files, and CLI flags for deploying AVLGI to AWS. For a step-by-step beginner walkthrough, see [README_FOR_FRIEND.md](README_FOR_FRIEND.md).

## Architecture Overview

- **Authentication**: Amazon Cognito User Pool (`<prefix>-users-pool`) + public Web App Client (`<prefix>-web-client`, `ALLOW_USER_PASSWORD_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`, `ALLOW_USER_SRP_AUTH`). Server-side validation via Cognito `GetUser`.
- **Database**: 3 Amazon DynamoDB tables (`PAY_PER_REQUEST`):
  - `AVLGI_Users` (`PK: user_id`, GSIs: `email-index`, `member_id-index`, `wing_id-status-index`) — never stores passwords.
  - `AVLGI_Wings` (`PK: wing_id`, GSI: `name-index`)
  - `AVLGI_Events` (`PK: event_id`, GSIs: `record_type-date-index`, `wing_id-date-index`, `recipient_id-created_at-index`)
- **Storage**: 1 private S3 bucket (`<prefix>-assets-<account_id>-<region>`) with `BlockPublicAccess` enabled, AES-256 encryption, CORS for browser presigned PUT/GET, and 5 MB poster validation.
- **Compute & Routing**: 5 Python 3.12 Lambda functions (`<prefix>-auth`, `<prefix>-members`, `<prefix>-wings`, `<prefix>-events`, `<prefix>-notifications`) exposed via Lambda Function URLs (`AuthType=NONE`, CORS configured, `lambda:InvokeFunctionUrl` + `lambda:InvokeFunction` permissions). Frontend `api.js` routes each `/api/<domain>` path to its Function URL in `AWS` mode.
- **Workflow**: AWS Step Functions `EXPRESS` state machine (`<prefix>-event-publication`) executing `infrastructure/step_function_event_pub.json` synchronously via `start_sync_execution`.
- **IAM**: 6 least-privilege IAM roles built from `infrastructure/iam_policies.json`.
- **Logging**: Structured JSON logs in CloudWatch (`/aws/lambda/<prefix>-*` and `/aws/vendedlogs/states/<prefix>-event-publication`) with 14-day retention.

## Configuration Files

- `deployment_config.example.json` — Non-secret template (`aws_profile`, `region`, `environment`, `resource_prefix`, `dynamodb_tables`, `cors_allowed_origins`, `log_retention_days`, `seed_demo_data`, `cognito_seed_scope`).
- `deployment_config.json` — Generated during deployment (gitignored; strictly rejects credential keys).
- `deployment_manifest.json` — Generated only after deployment starts/completes (gitignored; records every created AWS resource identifier/ARN/URL for verification and cleanup).
- `.env` / `frontend/.env.local` / `frontend/.env.production.local` — Non-secret mode & endpoint configuration.

## CLI Reference

### 1. Guided Setup & Deployment Wizard
```bash
./setup_aws.sh
```
Or directly with Python:
```bash
source .venv/bin/activate
python3 deploy_aws.py wizard
```

### 2. Dry-Run Preview (Zero AWS Changes)
```bash
python3 deploy_aws.py --profile avlgi --region ap-south-1 --prefix avlgi-demo --dry-run
```

### 3. Non-Interactive Flag-Driven Deployment
```bash
python3 deploy_aws.py deploy --profile avlgi --region ap-south-1 --prefix avlgi-demo --confirm-deploy --non-interactive-seed
```

### 4. Seed Demo Data Independently (Idempotent)
```bash
python3 seed_aws_data.py --profile avlgi --scope all
```
Options:
- `--scope all` (1 Super Admin + 14 Wing Admins + 100 members in Cognito) or `--scope showcase` (25 showcase users in Cognito).
- `--dry-run` to preview record counts.
- `--reset-passwords` to update passwords for already-existing Cognito demo accounts.

### 5. Post-Deployment Verification (Read-Only)
```bash
python3 verify_aws.py
```
Verifies STS identity, Cognito pool/client, DynamoDB tables & seed counts (and zero password fields), S3 BlockPublicAccess, all 5 Lambda functions + Function URLs, live HTTP `/api/wings` (200) and unauthenticated `/api/members` (401), Step Functions status, IAM roles, and CloudWatch log groups.

### 6. Run Frontend Against Live AWS Backend
```bash
./start_aws_frontend.sh
```
Opens `http://127.0.0.1:4173`.
