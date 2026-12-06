# AVLGI AWS Deployment & Cost Control Guide

## Important Cost-Control Notice

This project is designed to run completely locally at **$0.00 cost**. Do **not** deploy to AWS until you have explicitly verified your AWS account billing alerts and budget limits.

- **No EC2 / RDS / NAT Gateway / API Gateway** (uses Lambda Function URLs).
- **DynamoDB On-Demand (`PAY_PER_REQUEST`)** avoids fixed hourly provisioned capacity costs.
- **Private S3 Bucket** with `BlockPublicAccess` enabled; access is via short-lived presigned URLs only.

## Prerequisites (Only When Ready to Deploy)

1. Install Python dependencies:
   ```bash
   pip install -r backend/requirements.txt
   ```
2. Configure AWS CLI credentials (`aws configure`) for your target region (default: `ap-south-1`).

## Step 1: Preview Deployment (Dry Run)

```bash
python3 scripts/deploy_aws.py --region ap-south-1 --bucket avlgi-assets-<unique-suffix>
```

## Step 2: Execute Deployment (Requires Explicit Flag)

```bash
python3 scripts/deploy_aws.py --region ap-south-1 --bucket avlgi-assets-<unique-suffix> --confirm-deploy
```

## Step 3: Switch `.env` to AWS Mode

Update `.env` with the printed `COGNITO_USER_POOL_ID`, `COGNITO_APP_CLIENT_ID`, and set:
```env
APP_MODE=AWS
AWS_REGION=ap-south-1
S3_BUCKET_NAME=avlgi-assets-<unique-suffix>
```

## Step 4: Seed Data & Verify Resources

```bash
python3 scripts/seed_demo_data.py
python3 scripts/verify_resources.py --mode aws --region ap-south-1 --bucket avlgi-assets-<unique-suffix>
```
