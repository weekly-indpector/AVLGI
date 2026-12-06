"""Mocked unit tests for AVLGI AWS deployment, identity validation, manifest, seeding, and cleanup safeguards.

NOTE: These tests run completely offline using mocks — zero real AWS calls are made.
"""

import io
import json
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.aws_deployment_utils import (
    apply_template_vars,
    build_resource_plan,
    check_aws_cli,
    derive_s3_bucket_name,
    load_deploy_config,
    resolve_profile_and_region,
    save_manifest,
    validate_prefix,
    validate_region,
    verify_aws_identity,
)
from cleanup_aws import cleanup_aws, format_cleanup_plan, validate_manifest_ownership
from deploy_aws import build_sample_manifest, deploy, zip_lambda_package
from seed_aws_data import build_seed_dataset, generate_secure_password, validate_cognito_password


def _install_fake_boto_modules():
    """Provide minimal boto3/botocore modules in sys.modules when boto3 isn't installed locally."""
    botocore_mod = types.ModuleType("botocore")
    botocore_exc = types.ModuleType("botocore.exceptions")

    class ClientError(Exception):
        def __init__(self, error_response, operation_name="Op"):
            self.response = error_response
            self.operation_name = operation_name
            super().__init__(str(error_response))

    class ProfileNotFound(Exception):
        pass

    class NoCredentialsError(Exception):
        pass

    class BotoCoreError(Exception):
        pass

    botocore_exc.ClientError = ClientError
    botocore_exc.ProfileNotFound = ProfileNotFound
    botocore_exc.NoCredentialsError = NoCredentialsError
    botocore_exc.BotoCoreError = BotoCoreError
    botocore_mod.exceptions = botocore_exc

    boto3_mod = types.ModuleType("boto3")
    boto3_mod.Session = MagicMock()
    return boto3_mod, botocore_mod, botocore_exc


class AvlgiAwsDeploymentTests(unittest.TestCase):
    def test_01_resource_naming_and_config_security(self) -> None:
        ok, _ = validate_prefix("avlgi-demo")
        self.assertTrue(ok)
        ok, _ = validate_prefix("AVLGI_BAD")
        self.assertFalse(ok)
        ok, _ = validate_prefix("a")
        self.assertFalse(ok)

        ok, _ = validate_region("ap-south-1")
        self.assertTrue(ok)
        ok, _ = validate_region("invalid region")
        self.assertFalse(ok)

        bucket = derive_s3_bucket_name("avlgi-demo", "123456789012", "ap-south-1")
        self.assertEqual(bucket, "avlgi-demo-assets-123456789012-ap-south-1")
        self.assertLessEqual(len(bucket), 63)

        # Reject secrets in deployment_config
        with tempfile.TemporaryDirectory() as tmp:
            bad_cfg = Path(tmp) / "bad.json"
            bad_cfg.write_text(json.dumps({"aws_access_key_id": "AKIAFAKE"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_deploy_config(bad_cfg)

        cfg = load_deploy_config(ROOT_DIR / "deployment_config.example.json")
        self.assertEqual(cfg["aws_profile"], "avlgi")
        self.assertEqual(cfg["region"], "ap-south-1")
        self.assertEqual(cfg["resource_prefix"], "avlgi-demo")

    def test_02_profile_resolution_and_sts_identity_validation(self) -> None:
        cfg = {"aws_profile": "avlgi", "region": "ap-south-1"}
        with patch.dict("os.environ", {"AWS_PROFILE": "custom-env", "AWS_DEFAULT_REGION": "us-east-1"}, clear=False):
            p, r = resolve_profile_and_region(None, None, cfg)
            self.assertEqual(p, "custom-env")
            self.assertEqual(r, "us-east-1")
            p2, r2 = resolve_profile_and_region("avlgi", "ap-south-1", cfg)
            self.assertEqual(p2, "avlgi")
            self.assertEqual(r2, "ap-south-1")

        boto3_mod, botocore_mod, botocore_exc = _install_fake_boto_modules()
        with patch.dict(sys.modules, {"boto3": boto3_mod, "botocore": botocore_mod, "botocore.exceptions": botocore_exc}):
            # Success case
            fake_sts = MagicMock()
            fake_sts.get_caller_identity.return_value = {
                "Account": "111122223333",
                "Arn": "arn:aws:iam::111122223333:user/friend",
                "UserId": "AIDATEST123",
            }
            fake_session = MagicMock()
            fake_session.client.return_value = fake_sts
            boto3_mod.Session.return_value = fake_session

            ident = verify_aws_identity("avlgi", "ap-south-1")
            boto3_mod.Session.assert_called_with(profile_name="avlgi", region_name="ap-south-1")
            self.assertEqual(ident["account_id"], "111122223333")
            self.assertEqual(ident["profile"], "avlgi")

            # Missing profile MUST fail and NEVER fall back to default
            boto3_mod.Session.side_effect = botocore_exc.ProfileNotFound("avlgi")
            with self.assertRaises(RuntimeError) as ctx:
                verify_aws_identity("avlgi", "ap-south-1")
            self.assertIn("avlgi", str(ctx.exception))

            # Expired/missing credentials MUST fail
            boto3_mod.Session.side_effect = None
            fake_sts.get_caller_identity.side_effect = botocore_exc.NoCredentialsError()
            with self.assertRaises(RuntimeError):
                verify_aws_identity("avlgi", "ap-south-1")

    def test_03_manifest_generation_iam_templates_and_lambda_zip(self) -> None:
        cfg = load_deploy_config(ROOT_DIR / "deployment_config.example.json")
        plan = build_resource_plan("111122223333", "ap-south-1", "avlgi-friend", "demo", cfg)
        self.assertEqual(plan["s3_bucket"], "avlgi-friend-assets-111122223333-ap-south-1")
        self.assertEqual(plan["lambda_functions"]["auth"], "avlgi-friend-auth")
        self.assertEqual(plan["state_machine_name"], "avlgi-friend-event-publication")
        self.assertEqual(plan["tags"]["Project"], "AVLGI")

        sample = build_sample_manifest(
            {"profile": "avlgi", "account_id": "111122223333", "arn": "arn:aws:iam::111122223333:user/friend"},
            plan,
        )
        self.assertEqual(sample["project"], "AVLGI")
        self.assertEqual(sample["cognito_user_pool_id"], "ap-south-1_PREVIEW")
        self.assertIn("events", sample["lambda_function_urls"])

        iam_raw = (ROOT_DIR / "infrastructure/iam_policies.json").read_text(encoding="utf-8")
        rendered_iam = apply_template_vars(
            iam_raw,
            {
                "AWS_REGION": "ap-south-1",
                "AWS_ACCOUNT_ID": "111122223333",
                "COGNITO_USER_POOL_ID": "ap-south-1_ABC123",
                "S3_BUCKET_NAME": plan["s3_bucket"],
                "LAMBDA_PREFIX": "avlgi-friend",
                "DYNAMODB_USERS_TABLE": "AVLGI_Users",
                "DYNAMODB_WINGS_TABLE": "AVLGI_Wings",
                "DYNAMODB_EVENTS_TABLE": "AVLGI_Events",
                "STATE_MACHINE_NAME": plan["state_machine_name"],
            },
        )
        self.assertNotIn("${", rendered_iam)
        parsed_iam = json.loads(rendered_iam)
        self.assertIn("avlgi-events-lambda-role", parsed_iam["roles"])

        sfn_raw = (ROOT_DIR / "infrastructure/step_function_event_pub.json").read_text(encoding="utf-8")
        rendered_sfn = apply_template_vars(
            sfn_raw,
            {
                "AWS_REGION": "ap-south-1",
                "AWS_ACCOUNT_ID": "111122223333",
                "LAMBDA_PREFIX": "avlgi-friend",
            },
        )
        self.assertNotIn("${", rendered_sfn)
        self.assertIn("function:avlgi-friend-events", rendered_sfn)

        pkg = zip_lambda_package("backend/lambda/events/handler.py")
        with zipfile.ZipFile(io.BytesIO(pkg), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("handler.py", names)
            self.assertIn("backend/config.py", names)
            self.assertIn("backend/services/stepfunctions_service.py", names)

    def test_04_deploy_wizard_dry_run_mode(self) -> None:
        boto3_mod, botocore_mod, botocore_exc = _install_fake_boto_modules()
        fake_client = MagicMock()
        fake_client.meta.endpoint_url = "https://example.amazonaws.com"
        fake_client.get_caller_identity.return_value = {
            "Account": "999988887777",
            "Arn": "arn:aws:iam::999988887777:user/demo-friend",
            "UserId": "AIDAFake",
        }
        fake_session = MagicMock()
        fake_session.client.return_value = fake_client
        fake_session.get_available_regions.return_value = ["ap-south-1"]
        boto3_mod.Session.return_value = fake_session

        with patch.dict(sys.modules, {"boto3": boto3_mod, "botocore": botocore_mod, "botocore.exceptions": botocore_exc}):
            with patch("deploy_aws.check_aws_cli", return_value=(True, "aws-cli/2.15.0", 2, "AWS CLI ok")):
                with patch("builtins.input", side_effect=["", "", "", "", "y"]):
                    res = deploy(dry_run=True, interactive=True)
                    self.assertTrue(res["dry_run"])
                    self.assertEqual(res["identity"]["account_id"], "999988887777")
                    self.assertEqual(res["plan"]["resource_prefix"], "avlgi-demo")
                    # Ensure dry-run never wrote a real deployment_manifest.json
                    self.assertFalse((ROOT_DIR / "deployment_manifest.json").exists())

    def test_05_cleanup_safeguards(self) -> None:
        cfg = load_deploy_config(ROOT_DIR / "deployment_config.example.json")
        plan = build_resource_plan("111122223333", "ap-south-1", "avlgi-demo", "demo", cfg)
        manifest = build_sample_manifest(
            {"profile": "avlgi", "account_id": "111122223333", "arn": "arn:aws:iam::111122223333:user/friend"},
            plan,
        )
        manifest.pop("dry_run_preview", None)

        self.assertEqual(validate_manifest_ownership(manifest), [])
        lines = "\n".join(format_cleanup_plan(manifest))
        self.assertIn("does NOT refund", lines)
        self.assertIn("avlgi-demo-assets-111122223333-ap-south-1", lines)

        # Reject tampered / foreign resource names
        bad_manifest = dict(manifest, s3_bucket="unrelated-company-bucket")
        self.assertTrue(len(validate_manifest_ownership(bad_manifest)) > 0)

        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "manifest.json"
            save_manifest(manifest, mpath)

            # Dry run deletes nothing
            dry_res = cleanup_aws(manifest_path=mpath, dry_run=True)
            self.assertTrue(dry_res["dry_run"])
            self.assertTrue(mpath.exists())

            # Account mismatch MUST refuse deletion
            with patch("cleanup_aws.verify_aws_identity", return_value={
                "account_id": "444455556666",
                "arn": "arn:aws:iam::444455556666:user/other",
                "user_id": "AIDAOTHER",
                "profile": "avlgi",
                "region": "ap-south-1",
            }):
                with self.assertRaises(RuntimeError) as ctx:
                    cleanup_aws(manifest_path=mpath, dry_run=False, interactive=False)
                self.assertIn("SAFETY STOP", str(ctx.exception))

    def test_06_aws_seed_dataset_integrity_and_password_safety(self) -> None:
        dataset = build_seed_dataset()
        self.assertEqual(len(dataset["wings"]), 14)
        self.assertEqual(len(dataset["users"]), 115)
        self.assertEqual(len(dataset["events"]), 7)
        self.assertEqual(len(dataset["announcements"]), 2)
        self.assertEqual(len(dataset["notifications"]), 232)

        for u in dataset["users"]:
            self.assertTrue(u.get("is_demo_seed"))
            self.assertEqual(u.get("account_source"), "DEMO_SEED")
            self.assertFalse(any("password" in k.lower() for k in u.keys()))

        pw = generate_secure_password()
        ok, err = validate_cognito_password(pw)
        self.assertTrue(ok, err)

    def test_07_aws_cli_check_callable(self) -> None:
        ok, ver, major, msg = check_aws_cli()
        self.assertIsInstance(ok, bool)
        self.assertIsInstance(msg, str)


if __name__ == "__main__":
    unittest.main()
