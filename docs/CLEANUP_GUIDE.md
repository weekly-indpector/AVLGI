# AVLGI AWS Cleanup Guide

> See also [../CLEANUP_GUIDE.md](../CLEANUP_GUIDE.md) for the full manifest-driven cleanup documentation.

Use `cleanup_aws.py` (at the repo root, or `scripts/cleanup_aws.py`) to safely remove **only AVLGI-owned resources** listed in `deployment_manifest.json`.

> **Billing Note:** Deleting resources stops future ongoing charges, but does **not** refund charges already incurred.

## Dry Run (Inspect Scope Safely)

```bash
python3 cleanup_aws.py
```

## Execute Cleanup

```bash
python3 cleanup_aws.py --confirm-cleanup
```
