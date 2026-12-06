# AVLGI AWS Cost & Billing Protection Guide

> **Important:** Do **not** assume your AWS account is Free Tier eligible or has AWS credits. AWS charges depend on your account's eligibility, selected region, usage volume, data stored, data transfer, and current AWS pricing.

## Design Choices Made to Minimize Cost

AVLGI intentionally avoids always-on hourly infrastructure:
- **No EC2 instances**
- **No RDS databases**
- **No VPC NAT Gateways**
- **No ECS / EKS / Docker clusters**
- **No API Gateway fixed overhead** (uses AWS Lambda Function URLs directly)

## Resource-by-Resource Cost Breakdown

| AWS Service | AVLGI Resource(s) | Billing Model | Cost Notes & Considerations |
|---|---|---|---|
| **Amazon DynamoDB** | `AVLGI_Users`, `AVLGI_Wings`, `AVLGI_Events` (with GSIs) | On-Demand (`PAY_PER_REQUEST`) | Billed per read/write request unit and GB stored. Idle tables with ~360 demo items use negligible storage, though GSI writes add write request units during seeding/updates. |
| **AWS Lambda** | 5 functions (`auth`, `members`, `wings`, `events`, `notifications`) + Function URLs | Pay-per-invocation + GB-seconds | Billed only while handling requests (256 MB memory, 20s timeout). Idle cost is $0.00. |
| **Amazon S3** | 1 private bucket (`<prefix>-assets-<account>-<region>`) | Storage (GB-month) + PUT/GET requests + data transfer | Stores uploaded event posters (5 MB limit enforced). Keep bucket empty/deleted after demo to avoid ongoing monthly storage charges. |
| **Amazon Cognito** | 1 User Pool + 1 Web App Client | Monthly Active Users (MAUs) + email delivery | Standard pricing scales with MAUs. Demo accounts created for 1–2 test sessions generate minimal MAUs, but check your region's current Cognito pricing. |
| **AWS Step Functions** | 1 `EXPRESS` state machine (`<prefix>-event-publication`) | Per execution + duration + state transitions | Triggered only when publishing a new event. Express workflows are short-lived (milliseconds to a few seconds). |
| **Amazon CloudWatch Logs** | 6 log groups (5 Lambdas + 1 Step Functions) | GB ingested + GB archived | Configured with **14-day retention** automatically so old logs expire instead of growing forever. |
| **AWS IAM** | 6 least-privilege roles & inline policies | No charge | IAM roles and policies have no direct hourly cost. |

## Cost Protection Guardrails Built Into AVLGI

1. **Zero automated billing changes**: Scripts never modify account billing settings, budgets, or support plans.
2. **Dry-run default**: `deploy_aws.py` and `cleanup_aws.py` preview changes without modifying AWS unless explicit confirmation is given.
3. **Explicit pre-deploy cost summary**: Shows all resources and cost notices before creating anything.
4. **Manifest-driven cleanup**: `cleanup_aws.py` removes every billable AVLGI resource recorded in `deployment_manifest.json`.

## Cleanup & Billing Reminder

- Run `python3 cleanup_aws.py --confirm-cleanup` as soon as your demonstration ends.
- **Deleting resources stops future ongoing charges**, **but does NOT refund charges already incurred**.
- Check **AWS Console -> Billing and Cost Management -> Bills** 24 hours after cleanup to verify no unexpected charges remain.
