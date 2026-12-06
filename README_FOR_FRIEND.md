# AVLGI — Complete Beginner's Guide to Deploying on Your Own AWS Account

Welcome! This guide walks you step by step through taking the **AVLGI Women's NGO Management System**, connecting **your own AWS account**, deploying the complete serverless cloud backend, loading the synthetic Bengaluru demo data, demonstrating the live app, and cleaning up everything afterward.

You do **not** need prior AWS architecture knowledge, and you will **not** manually click through the AWS Console to create individual databases, buckets, or functions. An automated wizard handles the setup after showing you everything and asking for your explicit confirmation.

---

## Important Security Rules (Read First!)

> **NEVER share your AWS credentials with anyone — not even the friend who sent you this project.**
> - **NEVER share** your AWS root or IAM password.
> - **NEVER share** your MFA (Multi-Factor Authentication) 6-digit codes.
> - **NEVER share** your AWS Access Key ID or Secret Access Key.
> - **NEVER paste** AWS keys into project files (`.env`, `deployment_config.json`, or source code).
> - The AVLGI web app and deployment wizard will **never** ask you to type an AWS password, MFA code, Access Key, or Secret Key. Authentication happens strictly through the official **AWS CLI** on your own machine.

## Important AWS Cost Warning (Read Before Deploying!)

> **AWS services are NOT guaranteed to be free.**
> - Do **not** assume your AWS account is Free Tier eligible or has promotional credits.
> - Actual AWS charges depend on **your account's eligibility, the AWS region you choose, API usage, storage, data transfer, and current AWS pricing**.
> - To keep costs as low as possible during a college demo, AVLGI uses **pay-per-use serverless services only** (DynamoDB On-Demand `PAY_PER_REQUEST`, Lambda, S3, Cognito, Step Functions Express, CloudWatch Logs) and deploys **zero EC2 servers, zero RDS databases, zero NAT Gateways, and zero Docker clusters**.
> - Deleting resources later stops **future** ongoing charges for those resources, **but does NOT refund charges already incurred**. See [COST_GUIDE.md](COST_GUIDE.md) for details.

---

## 1. What AVLGI Is & What This Deployment Package Does

**AVLGI** is a full-stack SaaS application built for a women's NGO operating across **14 Bengaluru community wings** with three role-based experiences:
- **Super Admin**: Org-wide dashboard across all 14 wings, Wing Admin creation/replacement, member approvals, events, and org-wide announcements.
- **Wing Admin**: Manages members, pending approvals, and events strictly for their own assigned wing (wing-level isolation).
- **Member**: Searchable member directory (with phone/email privacy masking for other wings), shared event calendar, event posters, notifications, and personal profile.

**What the deployment package creates automatically in your AWS account (after your confirmation):**
1. **Amazon Cognito User Pool & App Client** (real user sign-up, email verification, login, and password reset).
2. **3 Amazon DynamoDB Tables** (`AVLGI_Users`, `AVLGI_Wings`, `AVLGI_Events` using `PAY_PER_REQUEST` billing).
3. **1 Private Amazon S3 Bucket** (for event posters, with **Block Public Access** enabled and presigned URLs).
4. **5 AWS Lambda Functions + Function URLs** (`auth`, `members`, `wings`, `events`, `notifications`).
5. **6 Least-Privilege IAM Roles** (scoped strictly to AVLGI resources).
6. **1 AWS Step Functions EXPRESS State Machine** (the 6-step event publication & notification workflow).
7. **Amazon CloudWatch Log Groups** (with 14-day automatic log retention).
8. **Synthetic Demo Dataset Import**: 14 Bengaluru wings, 1 Super Admin, 14 Wing Admins, 100 synthetic members (96 active + 4 pending approval), 7 sample events, 2 announcements, and 232 notifications.

---

## 2. Prerequisites

You need:
1. **An active AWS Account** (with permissions to create IAM roles, Lambda, DynamoDB, S3, Cognito, Step Functions, and CloudWatch Logs).
2. **AWS CLI v2** (recommended; v2.15+ works smoothly on Linux).
3. **Python 3.10 or newer** (with `venv` and `pip`).
4. **Node.js 18 or newer** and **npm**.
5. **Git** (or a copied/unzipped copy of the `AVLGI` folder).

### Install Prerequisites on Arch Linux / Manjaro / EndeavourOS
```bash
sudo pacman -Syu --needed python python-pip nodejs npm aws-cli-v2 git
```
*(Note: If `aws-cli-v2` is unavailable in your pacman mirror, you can install the official AWS CLI v2 zip bundle below or `yay -S aws-cli-v2`.)*

### Install Prerequisites on Ubuntu / Debian / Linux Mint
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm curl unzip git
```
Install AWS CLI v2 (official AWS installer):
```bash
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "/tmp/awscliv2.zip"
unzip -q /tmp/awscliv2.zip -d /tmp
sudo /tmp/aws/install
rm -rf /tmp/aws /tmp/awscliv2.zip
```

### Install Prerequisites on Fedora / RHEL
```bash
sudo dnf install -y python3 python3-pip nodejs npm curl unzip git
```
Then install AWS CLI v2 using the same official `curl` / `unzip` / `sudo /tmp/aws/install` commands above.

Verify everything is installed:
```bash
aws --version
python3 --version
node --version
npm --version
```

---

## 3 & 4. Sign In to Your AWS Account & Configure a Separate `avlgi` Profile

Always use a dedicated named AWS CLI profile (`avlgi`) so AVLGI never touches your `default` or other AWS profiles.

Choose **Option A** (if your AWS organization uses IAM Identity Center / SSO) or **Option B** (standard AWS Account with IAM User Access Keys):

### Option A: IAM Identity Center (SSO) — Recommended if available
```bash
aws configure sso --profile avlgi
```
Follow the AWS CLI prompts for your SSO start URL, SSO region, account, and role, then set the default region to `ap-south-1` and output format to `json`. Whenever your SSO session expires later, refresh it with:
```bash
aws sso login --profile avlgi
```

### Option B: Standard IAM User Access Keys
1. In the **AWS Console** -> **IAM** -> **Users** -> create (or select) an IAM user for deployment with permissions for Cognito, DynamoDB, S3, Lambda, IAM, Step Functions, CloudWatch Logs, and STS.
2. Create an **Access Key** (select "Command Line Interface (CLI)") and keep it private!
3. Run:
```bash
aws configure --profile avlgi
```
Enter when prompted by AWS CLI:
- **AWS Access Key ID**: *(paste your key ID)*
- **AWS Secret Access Key**: *(paste your secret key)*
- **Default region name**: `ap-south-1`
- **Default output format**: `json`

---

## 5. Verify Your Authenticated AWS Account

Run this exact command to confirm AWS CLI is logged in to **your** account under the `avlgi` profile:
```bash
aws sts get-caller-identity --profile avlgi
```
Expected output looks like:
```json
{
    "UserId": "AIDA...",
    "Account": "123456789012",
    "Arn": "arn:aws:iam::123456789012:user/your-user"
}
```
Check that `"Account"` is **your** 12-digit AWS account ID. If this command fails, **do not continue** — fix your AWS CLI login first (see Section 17 Troubleshooting).

---

## 6. How to Select the Region

- The default region is **`ap-south-1` (Mumbai)**, which is closest to Bengaluru and supports all required services (Cognito, DynamoDB, S3, Lambda, Step Functions, CloudWatch).
- You can use another region (for example `us-east-1` or `ap-southeast-1`) when prompted by the wizard, or by setting `AWS_DEFAULT_REGION`.
- Keep the **same region** for deployment, seeding, verification, and cleanup!

---

## 7. Download / Copy the Project & Install Dependencies

If you received the project folder or zip, move into the project directory:
```bash
cd ~/Projects/AVLGI
```
*(Or replace `~/Projects/AVLGI` with wherever you extracted/cloned the `AVLGI` folder.)*

Run the automated setup check & dependency installer (optional preview — or let `./setup_aws.sh` do this automatically in Step 8):
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend && npm install && cd ..
```

---

## 8. Run the AVLGI Deployment Wizard

From inside the `AVLGI` project folder, run **one command**:

```bash
./setup_aws.sh
```

*(Want to preview everything without creating any AWS resources first? Run `./setup_aws.sh --dry-run`.)*

---

## 9. What Prompts You Will See & What to Enter

The wizard walks you through step by step:

1. **Prerequisite & Environment Check** *(Automatic)*:
   Checks `python3`, `node`, `npm`, `aws` CLI, creates `.venv`, installs `boto3`, and installs frontend packages.
2. **Configuration Prompts** *(Press `Enter` to accept defaults)*:
   - `AWS CLI profile name [avlgi]:` -> Press `Enter` (or type a custom profile name).
   - `AWS region [ap-south-1]:` -> Press `Enter` (or type e.g. `us-east-1`).
   - `Resource prefix [avlgi-demo]:` -> Press `Enter` (must be 3–20 lowercase letters, digits, or hyphens; e.g., `avlgi-alice`).
   - `Environment tag [demo]:` -> Press `Enter`.
3. **Account Confirmation Prompt** *(Requires your `y`)*:
   Displays your authenticated `Account ID` and `Principal ARN` from STS and asks:
   `Confirm this is the correct AWS account (123456789012) and region (ap-south-1)? [y/N]:`
   -> Type `y` and press `Enter` ONLY if the Account ID is yours!
4. **Deployment Review & Cost Warning** *(Requires typing `DEPLOY`)*:
   Displays every AWS resource to be created and the billing/cost warning.
5. **Demo User Password Prompt** *(During seeding, hidden input)*:
   Asks you to enter a password for the seeded Cognito demo accounts (min 8 chars with uppercase, lowercase, and a number) **OR** press `Enter` to auto-generate a strong random password.
   - Nothing is echoed to the screen or saved in logs/DynamoDB.
   - It is saved only on your local machine in `.avlgi_aws_demo_credentials.txt` (with strict `chmod 600` file permissions).

---

## 10 & 11. Understanding the Cost & Resource Summary and Approving Deployment

Before creating anything, the wizard displays:
- **Account ID, Caller ARN, Region, Prefix**
- **Exact Resource List**:
  - 3 DynamoDB tables (`AVLGI_Users`, `AVLGI_Wings`, `AVLGI_Events`) in `PAY_PER_REQUEST` mode
  - 1 private S3 bucket (`<prefix>-assets-<account_id>-<region>`) with Block Public Access enabled
  - 1 Cognito User Pool + 1 App Client
  - 6 least-privilege IAM roles
  - 5 Lambda functions + 5 Function URLs
  - 1 Step Functions EXPRESS state machine
  - 6 CloudWatch log groups (14-day retention)
- **Cost & Billing Notice**: Explains pay-per-use billing and warns that deployment is not guaranteed free.

**Approval**:
To approve deployment, type **`DEPLOY`** (all caps) and press `Enter`. Anything else cancels safely with zero resources created.

---

## 12. How AWS Services Are Created Automatically

Once you type `DEPLOY`, the orchestrator (`deploy_aws.py`) automatically runs in order, waiting for each dependency to become ready:
1. Creates DynamoDB tables and waits until each is `ACTIVE`.
2. Creates the globally-unique private S3 bucket, enables **Block Public Access**, enables AES-256 encryption, and sets CORS for browser presigned poster uploads.
3. Creates the Cognito User Pool and Web App Client.
4. Creates CloudWatch Log Groups with 14-day retention.
5. Creates least-privilege IAM roles and waits for IAM propagation.
6. Packages and deploys the 5 Python 3.12 Lambda functions, waits for them to become `Active`, creates Function URLs, and configures public Function URL invocation permissions.
7. Creates the Step Functions EXPRESS state machine and wires `STEP_FUNCTION_ARN` into the Events Lambda.
8. Saves `deployment_manifest.json` (recording every created resource ID/ARN) and writes public endpoints into `frontend/.env.local` and `frontend/.env.production.local` (never storing AWS credentials!).
9. Builds the production frontend (`frontend/dist`).

---

## 13. How Synthetic Demo Data Is Imported

Right after the infrastructure finishes, the wizard automatically runs `seed_aws_data.py` to import:
- **14 Bengaluru wings** (`WING-01` to `WING-14`)
- **1 Super Admin** (`superadmin@avlgi-demo.org`)
- **14 Wing Admins** (`admin.<wing>@avlgi-demo.org`)
- **100 synthetic members** (96 `ACTIVE`, 4 `PENDING_APPROVAL` for demonstrating approvals)
- **7 sample events**, **2 organizational announcements**, and **232 notifications**
- Corresponding **Amazon Cognito** demo accounts using secure temporary-password handling.

> **Note:** No passwords are ever stored in DynamoDB `AVLGI_Users`, displayed in terminal logs, or committed to source files. Seeded accounts are tagged with `is_demo_seed: true` (`account_source: DEMO_SEED`) to distinguish them from real member registrations (`SELF_REGISTERED`).

You can also re-run seeding safely anytime (it is repeatable and will not create duplicate records):
```bash
source .venv/bin/activate
python3 seed_aws_data.py
```

---

## 14. Retrieve & Open the Live Application URL

After deployment completes, `verify_aws.py` runs automatically and prints the live Lambda Function URLs (also stored in `deployment_manifest.json`).

To view your live API endpoints anytime:
```bash
source .venv/bin/activate
python3 verify_aws.py
```

To open the AVLGI web application connected to your live AWS backend:
```bash
./start_aws_frontend.sh
```
Then open your browser to:
```text
http://127.0.0.1:4173
```

To get your demo login password (stored only locally on your computer):
```bash
cat .avlgi_aws_demo_credentials.txt
```
Use any of these showcase accounts:
- **Super Admin**: `superadmin@avlgi-demo.org`
- **Wing Admin (Jayanagar)**: `admin.jayanagar@avlgi-demo.org`
- **Member (Jayanagar)**: `harini.murthy.1@avlgi-demo.org`

---

## 15. How to Verify Every Feature After Opening the App

Walk through this checklist in the browser at `http://127.0.0.1:4173`:

1. **Login (Cognito Auth)**:
   - Sign in as **Super Admin** (`superadmin@avlgi-demo.org`) using the password from `.avlgi_aws_demo_credentials.txt`.
   - Confirm the Dashboard loads stats for 14 wings, 100 members, 14 Wing Admins, and upcoming events.
2. **Member Directory & Contact Privacy Masking**:
   - Open **View Members**. Search for `AVLGI-M-001` or `Jayanagar`.
   - Sign out and sign in as **Member** (`harini.murthy.1@avlgi-demo.org`).
   - Open **View Members** and filter to another wing (e.g., `Indiranagar`). Verify phone numbers and emails are **masked** (`+91 ••••• •XXXX`).
3. **Wing Isolation & Approvals**:
   - Sign in as **Wing Admin (Jayanagar)** (`admin.jayanagar@avlgi-demo.org`).
   - Open **Approvals** — verify you only see pending registrations for Jayanagar (not other wings). Approve a pending member if desired.
4. **Events, S3 Posters & Step Functions**:
   - In **Events**, click **Publish Event**, upload an image poster (uploads directly to your private S3 bucket via presigned URL!), fill in title/date/time/venue, and publish.
   - Verify the **Step Functions Publication Succeeded** banner appears showing all 6 workflow steps and notification count!
5. **Calendar & Notifications**:
   - Open **Event Calendar** and verify events appear on their dates.
   - Open **Notifications** (top bell icon or sidebar) and verify unread notifications load and can be marked read.
6. **Optional — Real Registration Test**:
   - Sign out -> click **Register Member** -> register with a real email you can check -> enter the 6-digit verification code sent by Amazon Cognito -> sign in as that wing's Wing Admin -> approve the new member -> sign in as the new member!

---

## 16. How to Stop or Clean Up the Deployment

When your college demonstration is complete, **clean up all AVLGI AWS resources** so you do not keep paying for storage or logs.

1. **Preview what will be deleted (safe dry-run — deletes nothing):**
```bash
source .venv/bin/activate
python3 cleanup_aws.py
```
2. **Execute cleanup (exports DynamoDB tables to `exports/`, deletes all AVLGI AWS resources listed in `deployment_manifest.json`, and resets local `.env` back to `LOCAL` mode):**
```bash
python3 cleanup_aws.py --confirm-cleanup
```
When prompted, type **`DELETE`** and press `Enter`.

> **Reminder:** Deleting resources stops future ongoing charges, but does **not** refund any AWS charges already incurred. Also double-check the AWS Billing & Cost Management console a day later to verify zero unexpected usage remains.

---

## 17. Troubleshooting Common Issues

| Issue / Error | Likely Cause | Fix |
|---|---|---|
| `AWS CLI profile 'avlgi' was not found` | Profile not created yet | Run `aws configure --profile avlgi` (or `aws configure sso --profile avlgi`). |
| `No active credentials` or `ExpiredToken` | SSO session expired or keys missing | Run `aws sso login --profile avlgi`, then re-run `aws sts get-caller-identity --profile avlgi`. |
| `AccessDeniedException` during deploy | IAM user lacks permissions | Ensure your IAM user/role can manage Cognito, DynamoDB, S3, Lambda, IAM (`CreateRole`, `PutRolePolicy`, `PassRole`), Step Functions, and CloudWatch Logs. |
| `S3 bucket name already exists in another AWS account` | Global S3 bucket name collision | Re-run `./setup_aws.sh` and choose a unique `Resource prefix` (e.g., `avlgi-yourname`). |
| `Cognito email limit exceeded` | Cognito default email sender limit (50 emails/day) | Seeded accounts are already verified; only real self-registrations send emails. Wait 24h or configure SES if testing >50 signups/day. |
| `python3 -m venv` or `pip` error on Arch Linux | Missing venv/pip or PEP 668 | Always use `./setup_aws.sh` or `source .venv/bin/activate` instead of `sudo pip install`. |
| Region mismatch / missing resources | Ran `verify_aws.py` or `cleanup_aws.py` with different region | Pass `--profile avlgi` and let it read `deployment_manifest.json` automatically. |
| Frontend shows `LOCAL` quick-login or fails to connect | Frontend built before AWS deploy | Run `./setup_aws.sh` or `cd frontend && npm run build`, then `./start_aws_frontend.sh`. |
| Port `4173` already in use | Previous preview still running | Press `Ctrl+C` in the other terminal or run `cd frontend && npm run preview -- --port 4174`. |

---

## 18. Security Checklist Recap

- Keep `~/.aws/credentials` and `~/.aws/config` private on your own machine.
- Never commit `.env`, `frontend/.env.local`, `frontend/.env.production.local`, `deployment_manifest.json`, or `.avlgi_aws_demo_credentials.txt` (all are in `.gitignore`).
- Never share AWS passwords, MFA codes, Access Keys, or Secret Keys with anyone.
- Run `python3 cleanup_aws.py --confirm-cleanup` once your demo is finished.
