"""Authentication service abstracting Local Mock Cognito and Amazon Cognito."""

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.config import settings
from backend.services.logger import log_event

_AUTH_LOCK = threading.RLock()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


class LocalCognitoService:
    """Local mock Cognito User Pool storing credentials separately from AVLGI_Users."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.auth_file = self.data_dir / "local_auth_users.json"

    def _read(self) -> Dict[str, Dict[str, Any]]:
        with _AUTH_LOCK:
            if not self.auth_file.exists():
                return {}
            try:
                data = json.loads(self.auth_file.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                return {}

    def _write(self, records: Dict[str, Dict[str, Any]]) -> None:
        with _AUTH_LOCK:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.auth_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(records, indent=2), encoding="utf-8")
            tmp.replace(self.auth_file)

    def sign_up(
        self, email: str, password: str, user_id: str, auto_verify: bool = False
    ) -> Dict[str, Any]:
        email = email.strip().lower()
        with _AUTH_LOCK:
            records = self._read()
            if email in records:
                raise ValueError("An account with this email already exists.")
            code = f"{secrets.randbelow(900000) + 100000}"
            records[email] = {
                "sub": user_id,
                "email": email,
                "password_hash": _hash_password(password),
                "email_verified": auto_verify,
                "enabled": True,
                "verification_code": None if auto_verify else code,
                "reset_code": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self._write(records)
        log_event(
            "INFO",
            "auth",
            "SIGN_UP",
            f"Cognito mock sign_up for {email} (verified={auto_verify})",
            actor_id=user_id,
        )
        return {"sub": user_id, "email": email, "verification_code": None if auto_verify else code}

    def confirm_sign_up(self, email: str, code: str) -> bool:
        email = email.strip().lower()
        with _AUTH_LOCK:
            records = self._read()
            rec = records.get(email)
            if not rec:
                raise ValueError("Account not found.")
            if rec.get("email_verified"):
                return True
            if rec.get("verification_code") != code.strip():
                raise ValueError("Invalid verification code.")
            rec["email_verified"] = True
            rec["verification_code"] = None
            records[email] = rec
            self._write(records)
        return True

    def resend_verification(self, email: str) -> str:
        email = email.strip().lower()
        with _AUTH_LOCK:
            records = self._read()
            rec = records.get(email)
            if not rec:
                raise ValueError("Account not found.")
            code = f"{secrets.randbelow(900000) + 100000}"
            rec["verification_code"] = code
            records[email] = rec
            self._write(records)
        return code

    def authenticate(self, email: str, password: str) -> Tuple[str, Dict[str, Any]]:
        email = email.strip().lower()
        records = self._read()
        rec = records.get(email)
        if not rec or not _verify_password(password, rec.get("password_hash", "")):
            raise ValueError("Invalid email or password.")
        if not rec.get("enabled", True):
            raise PermissionError("This account has been deactivated.")
        if not rec.get("email_verified", False):
            raise PermissionError("EMAIL_NOT_VERIFIED")
        token = self.issue_token(rec["sub"], email)
        return token, {"sub": rec["sub"], "email": email}

    def issue_token(self, user_id: str, email: str, ttl_seconds: int = 86400) -> str:
        now = int(time.time())
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "sub": user_id,
            "email": email,
            "iss": "avlgi-local-cognito",
            "iat": now,
            "exp": now + ttl_seconds,
        }
        h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        sig = hmac.new(
            settings.LOCAL_AUTH_SECRET.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"

    def verify_token(self, token: str) -> Dict[str, Any]:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid token format.")
        h_b64, p_b64, s_b64 = parts
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.LOCAL_AUTH_SECRET.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid token signature.")
        claims = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        if claims.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired.")
        return claims

    def forgot_password(self, email: str) -> str:
        email = email.strip().lower()
        with _AUTH_LOCK:
            records = self._read()
            rec = records.get(email)
            if not rec:
                raise ValueError("No account found with that email.")
            code = f"{secrets.randbelow(900000) + 100000}"
            rec["reset_code"] = code
            records[email] = rec
            self._write(records)
        return code

    def confirm_forgot_password(self, email: str, code: str, new_password: str) -> bool:
        email = email.strip().lower()
        if len(new_password) < 8:
            raise ValueError("New password must be at least 8 characters.")
        with _AUTH_LOCK:
            records = self._read()
            rec = records.get(email)
            if not rec or not rec.get("reset_code"):
                raise ValueError("No password reset pending for this email.")
            if rec["reset_code"] != code.strip():
                raise ValueError("Invalid reset code.")
            rec["password_hash"] = _hash_password(new_password)
            rec["reset_code"] = None
            records[email] = rec
            self._write(records)
        return True

    def change_password(self, email: str, current_password: str, new_password: str) -> bool:
        email = email.strip().lower()
        if len(new_password) < 8:
            raise ValueError("New password must be at least 8 characters.")
        with _AUTH_LOCK:
            records = self._read()
            rec = records.get(email)
            if not rec or not _verify_password(current_password, rec.get("password_hash", "")):
                raise ValueError("Current password is incorrect.")
            rec["password_hash"] = _hash_password(new_password)
            records[email] = rec
            self._write(records)
        return True

    def set_enabled(self, email: str, enabled: bool) -> None:
        email = email.strip().lower()
        with _AUTH_LOCK:
            records = self._read()
            if email in records:
                records[email]["enabled"] = enabled
                self._write(records)


class AwsCognitoService:
    """Amazon Cognito User Pool integration via Boto3."""

    def __init__(self) -> None:
        import boto3

        self.client = boto3.client("cognito-idp", region_name=settings.AWS_REGION)

    @staticmethod
    def _translate_error(exc: Exception) -> Exception:
        from botocore.exceptions import ClientError

        if not isinstance(exc, ClientError):
            return exc
        code = exc.response.get("Error", {}).get("Code", "")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        if code == "UsernameExistsException":
            return ValueError("An account with this email already exists.")
        if code == "UserNotConfirmedException":
            return PermissionError("EMAIL_NOT_VERIFIED")
        if code in {"NotAuthorizedException", "UserNotFoundException"}:
            if "disabled" in msg.lower():
                return PermissionError("This account has been deactivated.")
            return ValueError("Invalid email or password.")
        if code in {"CodeMismatchException", "ExpiredCodeException"}:
            return ValueError("Invalid or expired verification code.")
        if code == "InvalidPasswordException":
            return ValueError(msg)
        if code == "PasswordResetRequiredException":
            return PermissionError("Password reset is required for this account.")
        return ValueError(msg)

    def sign_up(
        self, email: str, password: str, user_id: str, auto_verify: bool = False
    ) -> Dict[str, Any]:
        email = email.strip().lower()
        try:
            if auto_verify:
                self.client.admin_create_user(
                    UserPoolId=settings.COGNITO_USER_POOL_ID,
                    Username=email,
                    TemporaryPassword=password,
                    UserAttributes=[
                        {"Name": "email", "Value": email},
                        {"Name": "email_verified", "Value": "true"},
                        {"Name": "custom:user_id", "Value": user_id},
                    ],
                    MessageAction="SUPPRESS",
                )
                self.client.admin_set_user_password(
                    UserPoolId=settings.COGNITO_USER_POOL_ID,
                    Username=email,
                    Password=password,
                    Permanent=True,
                )
                return {"sub": user_id, "email": email, "verification_code": None}

            resp = self.client.sign_up(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                Username=email,
                Password=password,
                UserAttributes=[
                    {"Name": "email", "Value": email},
                    {"Name": "custom:user_id", "Value": user_id},
                ],
            )
            return {"sub": resp.get("UserSub", user_id), "email": email, "verification_code": None}
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def confirm_sign_up(self, email: str, code: str) -> bool:
        try:
            self.client.confirm_sign_up(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                Username=email.strip().lower(),
                ConfirmationCode=code.strip(),
            )
            return True
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def resend_verification(self, email: str) -> str:
        try:
            self.client.resend_confirmation_code(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                Username=email.strip().lower(),
            )
            return "SENT_VIA_COGNITO_EMAIL"
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def authenticate(self, email: str, password: str) -> Tuple[str, Dict[str, Any]]:
        try:
            resp = self.client.initiate_auth(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                AuthFlow="USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": email.strip().lower(), "PASSWORD": password},
            )
            if resp.get("ChallengeName") == "NEW_PASSWORD_REQUIRED":
                raise PermissionError(
                    "Temporary password must be replaced before sign-in. Use Forgot Password or contact your administrator."
                )
            auth_result = resp.get("AuthenticationResult")
            if not auth_result or "AccessToken" not in auth_result:
                raise PermissionError("Additional authentication challenge is required by Cognito.")
            return auth_result["AccessToken"], {"email": email.strip().lower()}
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def verify_token(self, token: str) -> Dict[str, Any]:
        if not token or token.count(".") != 2:
            raise ValueError("Invalid token format.")
        # Quick pre-check of JWT issuer/expiry before calling Cognito GetUser
        try:
            claims = json.loads(_b64url_decode(token.split(".")[1]).decode("utf-8"))
        except Exception as exc:
            raise ValueError("Malformed JWT payload.") from exc
        if settings.COGNITO_USER_POOL_ID:
            expected_iss = (
                f"https://cognito-idp.{settings.AWS_REGION}.amazonaws.com/{settings.COGNITO_USER_POOL_ID}"
            )
            if claims.get("iss") and claims["iss"] != expected_iss:
                raise ValueError("Token issuer does not match AVLGI Cognito User Pool.")
        try:
            resp = self.client.get_user(AccessToken=token)
        except Exception as exc:
            raise ValueError("Cognito token validation failed.") from exc
        attrs = {a["Name"]: a["Value"] for a in resp.get("UserAttributes", [])}
        return {
            "sub": attrs.get("custom:user_id") or attrs.get("sub") or resp.get("Username"),
            "email": attrs.get("email", "").lower(),
        }

    def forgot_password(self, email: str) -> str:
        try:
            self.client.forgot_password(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                Username=email.strip().lower(),
            )
            return "SENT_VIA_COGNITO_EMAIL"
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def confirm_forgot_password(self, email: str, code: str, new_password: str) -> bool:
        try:
            self.client.confirm_forgot_password(
                ClientId=settings.COGNITO_APP_CLIENT_ID,
                Username=email.strip().lower(),
                ConfirmationCode=code.strip(),
                Password=new_password,
            )
            return True
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def change_password(self, email: str, current_password: str, new_password: str) -> bool:
        try:
            token, _ = self.authenticate(email, current_password)
            self.client.change_password(
                PreviousPassword=current_password,
                ProposedPassword=new_password,
                AccessToken=token,
            )
            return True
        except Exception as exc:
            raise self._translate_error(exc) from exc

    def set_enabled(self, email: str, enabled: bool) -> None:
        try:
            if enabled:
                self.client.admin_enable_user(
                    UserPoolId=settings.COGNITO_USER_POOL_ID, Username=email.strip().lower()
                )
            else:
                self.client.admin_disable_user(
                    UserPoolId=settings.COGNITO_USER_POOL_ID, Username=email.strip().lower()
                )
        except Exception as exc:
            raise self._translate_error(exc) from exc


class AuthService:
    def __init__(self) -> None:
        self._impl: Any = None

    @property
    def impl(self):
        if settings.is_aws:
            if not isinstance(self._impl, AwsCognitoService):
                self._impl = AwsCognitoService()
        else:
            if not isinstance(self._impl, LocalCognitoService):
                self._impl = LocalCognitoService(settings.DATA_DIR)
        return self._impl

    def __getattr__(self, name: str):
        return getattr(self.impl, name)


auth_service = AuthService()
