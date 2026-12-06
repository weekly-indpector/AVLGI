# AVLGI AWS Cleanup Guide

Use `scripts/cleanup_aws.py` to safely remove **only AVLGI-owned resources** without affecting anything else in your AWS account.

## What `cleanup_aws.py` Does

1. Exports `AVLGI_Users`, `AVLGI_Wings`, and `AVLGI_Events` to `exports/<timestamp>/`.
2. Empties all objects and versions inside the AVLGI S3 bucket before deleting the bucket.
3. Deletes the `avlgi-event-publication` Step Functions state machine.
4. Deletes the 5 `avlgi-*` Lambda functions and their Function URLs.
5. Deletes the `avlgi-*-lambda-role` IAM roles and inline policies.
6. Deletes the `AVLGI-Users-Pool` Cognito User Pool.
7. Deletes the 3 `AVLGI_*` DynamoDB tables.

## Dry Run (Inspect Scope Safely)

```bash
python3 scripts/cleanup_aws.py --region ap-south-1 --bucket avlgi-assets-<unique-suffix>
```

## Execute Cleanup

```bash
python3 scripts/cleanup_aws.py --region ap-south-1 --bucket avlgi-assets-<unique-suffix> --confirm-cleanup
```
