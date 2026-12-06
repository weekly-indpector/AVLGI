# AVLGI AWS Deployment & Cost Control Guide

> **Note:** For a complete beginner-friendly walkthrough, see [../README_FOR_FRIEND.md](../README_FOR_FRIEND.md), [../DEPLOYMENT_GUIDE.md](../DEPLOYMENT_GUIDE.md), and [../COST_GUIDE.md](../COST_GUIDE.md).

## Important Cost-Control Notice

This project runs locally at **$0.00 AWS cost** (`APP_MODE=LOCAL`). Do **not** assume Free Tier eligibility or AWS credits when deploying to AWS; charges depend on your account eligibility, region, usage, storage, and current pricing.

- **No EC2 / RDS / NAT Gateway / Docker** (uses Lambda Function URLs).
- **DynamoDB On-Demand (`PAY_PER_REQUEST`)** avoids fixed hourly provisioned capacity costs.
- **Private S3 Bucket** with `BlockPublicAccess` enabled; access is via short-lived presigned URLs only.

## Quick Deployment Using the Wizard

1. Configure an `avlgi` AWS CLI profile (`aws configure sso --profile avlgi` or `aws configure --profile avlgi`).
2. Verify identity:
   ```bash
   aws sts get-caller-identity --profile avlgi
   ```
3. Run the one-command setup and deployment wizard:
   ```bash
   ./setup_aws.sh
   ```
4. Launch the frontend against your live AWS backend:
   ```bash
   ./start_aws_frontend.sh
   ```
