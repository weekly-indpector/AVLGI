# AVLGI — Cloud-Based Women's NGO Management System

AVLGI is a lightweight, full-stack SaaS web application built for managing a women's NGO operating across **14 geographical wings in Bengaluru**. It supports local development with synthetic data and mock authentication (`APP_MODE=LOCAL`) as well as seamless transition to serverless AWS services (`APP_MODE=AWS`) using Boto3.

## Features

- **Three Role-Based Experiences (Backend-Enforced RBAC)**:
  - **Super Admin**: Full visibility across all 14 wings, Wing Admin creation/replacement, org-wide statistics, member approvals, event management, and organizational announcements.
  - **Wing Admin**: Exactly one designated admin per wing reporting to Super Admin; manages members, pending registrations, and events strictly for their assigned wing.
  - **Member**: Personal profile editing, password change/reset, searchable member directory with contact privacy masking, shared event calendar, and in-app notifications.
- **14 Bengaluru Wings & 100 Synthetic Members**:
  - Generated deterministically via `scripts/seed_demo_data.py` (2 wings with 8 members each + 12 wings with 7 members each = 100 members, plus 14 Wing Admins and 1 Super Admin).
- **Registration & Cognito-Style Auth Flow**:
  - Full name, email (Cognito verification), phone, Instagram or Facebook ID (at least one required), occupation, assigned wing, optional LinkedIn ID.
  - Automatic 2-letter Android-contacts style initials avatar.
  - Email verification, login/logout, forgot password, password change, and admin approval workflow.
- **Event Management & Step Functions Workflow**:
  - Wing-only or All-wings visibility, poster upload (local or S3 presigned URLs), monthly calendar, and automated 6-step event publication workflow dispatching in-app notifications.

## Project Structure

```
AVLGI/
├── backend/
│   ├── config.py
│   ├── local_server.py
│   ├── requirements.txt
│   ├── models/schemas.py
│   ├── services/
│   │   ├── auth_service.py
│   │   ├── db_service.py
│   │   ├── http_utils.py
│   │   ├── logger.py
│   │   ├── stepfunctions_service.py
│   │   └── storage_service.py
│   └── lambda/
│       ├── auth/handler.py
│       ├── members/handler.py
│       ├── wings/handler.py
│       ├── events/handler.py
│       └── notifications/handler.py
├── frontend/
│   ├── src/
│   │   ├── assets/AvlgiLogo.jsx
│   │   ├── components/
│   │   ├── context/AuthContext.jsx
│   │   ├── layouts/DashboardLayout.jsx
│   │   ├── pages/
│   │   └── services/api.js
├── data/
├── infrastructure/
├── scripts/
│   ├── seed_demo_data.py
│   ├── verify_resources.py
│   ├── deploy_aws.py
│   └── cleanup_aws.py
├── docs/
├── tests/
├── .env.example
└── README.md
```

## Quick Start (Local Mode — Zero AWS Cost)

### 1. Generate Demonstration Dataset
```bash
cd ~/Projects/AVLGI
cp .env.example .env
python3 scripts/seed_demo_data.py
python3 scripts/verify_resources.py --mode local
```

### 2. Start Backend API Server
```bash
cd ~/Projects/AVLGI
python3 -m backend.local_server
```
The local Lambda-compatible API listens on `http://127.0.0.1:8000`.

### 3. Install & Start Frontend
```bash
cd ~/Projects/AVLGI/frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173` in your browser.

### Demo Credentials (Local Mode)
Password for all seeded accounts: `AvlgiDemo@2026`
- **Super Admin**: `superadmin@avlgi-demo.org`
- **Wing Admin (Jayanagar)**: `admin.jayanagar@avlgi-demo.org`
- **Member (Jayanagar)**: `harini.murthy.1@avlgi-demo.org`

The login screen also includes quick-sign-in buttons for all three roles.

## Running Tests

```bash
cd ~/Projects/AVLGI
python3 -m unittest discover -s tests -v
```

## AWS Documentation

- [AWS Architecture](docs/AWS_ARCHITECTURE.md)
- [AWS Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [AWS Cleanup Guide](docs/CLEANUP_GUIDE.md)
