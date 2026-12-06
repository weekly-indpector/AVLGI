# AVLGI AWS Architecture

## Overview

AVLGI uses a purely serverless, pay-per-use AWS architecture with **zero EC2 instances, zero RDS databases, and zero VPC NAT gateways**.

| Component | Local Mode (`APP_MODE=LOCAL`) | AWS Mode (`APP_MODE=AWS`) |
|---|---|---|
| **Authentication** | `LocalCognitoService` (`data/local_auth_users.json`, PBKDF2 + HS256 JWT) | Amazon Cognito User Pool (`AVLGI-Users-Pool`) |
| **Database (3 Tables)** | Local JSON files (`AVLGI_Users.json`, `AVLGI_Wings.json`, `AVLGI_Events.json`) | Amazon DynamoDB (`PAY_PER_REQUEST`) |
| **Object Storage** | Local disk (`data/uploads/`) | Private Amazon S3 Bucket + Presigned URLs |
| **Compute / API** | `backend/local_server.py` dispatching Lambda event dicts | 5 Python AWS Lambda functions with Function URLs |
| **Workflow** | `execute_event_publication_workflow` in-process state machine | AWS Step Functions (`infrastructure/step_function_event_pub.json`) |
| **Logging** | Structured JSON to stdout + `data/local_logs.jsonl` | Amazon CloudWatch Logs (`/aws/lambda/avlgi-*`) |
| **Authorization** | RBAC guards + Least-privilege separation | AWS IAM per-Lambda least-privilege roles (`infrastructure/iam_policies.json`) |

## DynamoDB Schema (Exactly 3 Tables)

Defined in `infrastructure/dynamodb_tables.json`:
1. **`AVLGI_Users`** (`PK: user_id`) — GSIs: `email-index`, `member_id-index`, `wing_id-status-index`. Never stores passwords.
2. **`AVLGI_Wings`** (`PK: wing_id`) — GSI: `name-index`. Stores the 14 Bengaluru wings and assigned Wing Admin metadata.
3. **`AVLGI_Events`** (`PK: event_id`) — GSIs: `record_type-date-index`, `wing_id-date-index`, `recipient_id-created_at-index`. Stores Events (`EVENT`), Notifications (`NOTIFICATION`), and Announcements (`ANNOUNCEMENT`) differentiated by `record_type`.

## Step Functions Event Publication Workflow

Defined in `infrastructure/step_function_event_pub.json`:
1. `ReceiveEventRequest`
2. `ValidateEventDetails`
3. `VerifyPermissions` (Super Admin or Wing Admin of target wing)
4. `SaveEventToDynamoDB`
5. `GenerateInAppNotifications` (`WING_ONLY` vs `ALL_WINGS` audience)
6. `PublicationSucceeded` / `PublicationFailed`
