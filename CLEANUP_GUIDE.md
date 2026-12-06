# AVLGI AWS Safe Cleanup Guide

Use `cleanup_aws.py` to safely delete **only AVLGI-owned resources** listed in `deployment_manifest.json`. Unrelated resources in your AWS account are never touched.

> **Important Billing Notice:** Deleting AWS resources stops future ongoing charges for those resources, **but does NOT refund any AWS charges already incurred**.

## Safety Checks Performed by `cleanup_aws.py`

1. Reads `deployment_manifest.json` and checks `project == "AVLGI"` plus resource prefix ownership.
2. Verifies your active AWS CLI profile (`STS get-caller-identity`) matches the `account_id` recorded in `deployment_manifest.json`. If the account ID does not match, cleanup aborts immediately.
3. Displays every resource to be deleted before taking action.
4. Defaults to `--dry-run` unless `--confirm-cleanup` is passed.

## Step 1: Preview Cleanup (Dry Run)

```bash
source .venv/bin/activate
python3 cleanup_aws.py
```

## Step 2: Execute Cleanup

```bash
python3 cleanup_aws.py --confirm-cleanup
```
Type `DELETE` when prompted to confirm.

## What Gets Deleted (In Safe Dependency Order)

1. **Exports DynamoDB data** locally to `exports/<timestamp>/` (skip with `--skip-export`).
2. **Empties and deletes the AVLGI S3 bucket** (including all object versions and delete markers).
3. **Deletes the Step Functions state machine** (`<prefix>-event-publication`).
4. **Deletes the 5 Lambda functions, Function URL configs, and URL permissions**.
5. **Deletes the 3 DynamoDB tables** (`AVLGI_Users`, `AVLGI_Wings`, `AVLGI_Events`) and waits until deletion completes.
6. **Deletes the Cognito App Client and User Pool**.
7. **Deletes the 6 AVLGI IAM roles and inline policies**.
8. **Deletes the 6 AVLGI CloudWatch Log Groups**.
9. **Resets local AWS config**: removes `frontend/.env.local`, `frontend/.env.production.local`, `.avlgi_aws_demo_credentials.txt`, restores `.env` to `LOCAL` mode from `.env.example`, and archives `deployment_manifest.json` into `exports/<timestamp>/` once all deletions succeed.

## Partial Failure Recovery

If any deletion fails (for example, temporary network error or missing permission), `cleanup_aws.py` keeps `deployment_manifest.json` updated with the error details so you can fix the permission and re-run `python3 cleanup_aws.py --confirm-cleanup`.
