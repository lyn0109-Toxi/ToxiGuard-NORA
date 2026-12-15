"""Fail-closed private deployment boundary for trusted Streamlit OIDC claims.

This module does not validate an ID token or implement an authentication
provider. The application must supply claims from its verified server-side
OIDC session, never from an uploaded project, query string or browser form.
Private storage is per OIDC identity; organizational sharing/RBAC, encrypted
storage and operational retention controls require separate deployment work.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import time
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    mode: str
    reason_code: str
    message_ko: str
    message_en: str
    tenant_id: str | None = None
    storage_scope: str = "blocked"
    login_required: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _blocked(reason: str, ko: str, en: str, *, mode: str = "private_oidc", login: bool = False) -> AccessDecision:
    return AccessDecision(False, mode, reason, ko, en, login_required=login)


def _valid_issuer(value: Any) -> bool:
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 2048:
        return False
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return False
    try:
        parsed = urlsplit(value)
        # Accessing port also detects malformed/non-numeric port declarations.
        port = parsed.port
        return bool(parsed.scheme == "https" and parsed.hostname and not parsed.username
                    and not parsed.password and not parsed.query and not parsed.fragment
                    and (port is None or 1 <= port <= 65535))
    except ValueError:
        return False


def access_context(mode: str = "public_demo", user_claims: Mapping[str, Any] | None = None, *,
                   auth_configured: bool = False, is_logged_in: bool = False,
                   allowed_issuers: Sequence[str] = (), now_utc: float | None = None,
                   clock_skew_seconds: float = 60) -> AccessDecision:
    """Authorize storage from configured mode and a verified identity session.

    A missing/invalid private configuration never falls back to public storage.
    Email, name, role strings, uploaded owner and project IDs are not identities.
    ``is_logged_in`` must be the verified Streamlit session property.
    """
    if mode == "public_demo":
        return AccessDecision(True, mode, "public_shared_demo",
            "공개 데모입니다. 세션 분리만으로 기밀성이 보장되지는 않습니다. 비공개 고객 구조·보고서를 입력하지 마십시오.",
            "Public demo. Session isolation alone does not assure confidentiality. Do not enter confidential customer structures or reports.",
            storage_scope="public_shared")
    if mode != "private_oidc":
        return _blocked("invalid_access_mode", "접근 모드 설정이 올바르지 않아 데이터 접근을 차단했습니다.",
                        "Invalid access mode; data access is blocked.", mode=str(mode)[:40])
    if auth_configured is not True:
        return _blocked("auth_not_configured", "비공개 모드의 OIDC 인증 설정이 필요합니다. 공유 저장소로 전환하지 않습니다.",
                        "Private OIDC authentication is not configured. No fallback to shared storage.")
    if (not isinstance(allowed_issuers, Sequence) or isinstance(allowed_issuers, (str, bytes))
            or not allowed_issuers or not all(_valid_issuer(v) for v in allowed_issuers)):
        return _blocked("issuer_allowlist_required", "신뢰할 OIDC issuer 허용목록을 설정해야 합니다.",
                        "A trusted OIDC issuer allowlist is required.")
    if is_logged_in is not True:
        return _blocked("login_required", "비공개 작업공간은 로그인 후 사용할 수 있습니다.",
                        "Sign in to use a private workspace.", login=True)
    claims = user_claims if isinstance(user_claims, Mapping) else {}
    issuer, subject = claims.get("iss"), claims.get("sub")
    if not _valid_issuer(issuer) or issuer not in allowed_issuers:
        return _blocked("untrusted_issuer", "허용된 발급자의 검증된 로그인 정보가 필요합니다.",
                        "Verified identity claims from an allowed issuer are required.")
    if (not isinstance(subject, str) or not subject.strip() or subject != subject.strip()
            or len(subject) > 512 or any(ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF for ch in subject)):
        return _blocked("subject_required", "검증된 OIDC subject 식별자가 없어 접근을 차단했습니다.",
                        "A verified OIDC subject identifier is required; access is blocked.")
    # Streamlit's long-lived identity cookie need not expire with an ID token.
    # Check temporal claims on every server rerun before selecting a store.
    now = time.time() if now_utc is None else now_utc
    def number(value: Any) -> bool:
        try:
            return type(value) in {int, float} and math.isfinite(value)
        except (OverflowError, ValueError, TypeError):
            return False
    if not number(now) or not number(clock_skew_seconds) or not 0 <= clock_skew_seconds <= 300:
        raise ValueError("Invalid access-check clock configuration.")
    issued, expires = claims.get("iat"), claims.get("exp")
    if not number(issued) or not number(expires) or issued <= 0 or expires <= issued:
        return _blocked("token_time_claims_required", "로그인의 발급·만료 시각을 확인할 수 없어 접근을 차단했습니다.",
                        "Valid token issue and expiry claims are required; access is blocked.")
    if expires <= now:
        return _blocked("token_expired", "로그인이 만료되었습니다. 다시 인증해야 합니다.",
                        "The identity token has expired. Authenticate again.", login=True)
    if issued > now + clock_skew_seconds:
        return _blocked("token_issued_in_future", "로그인 발급 시각이 올바르지 않아 접근을 차단했습니다.",
                        "The token issue time is in the future; access is blocked.")
    identity = json.dumps({"iss": issuer, "sub": subject}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    tenant = sha256(("ntr-private-identity-v1:" + identity).encode("utf-8")).hexdigest()
    return AccessDecision(True, mode, "authenticated_identity_workspace",
        "로그인 식별자별 저장공간입니다. 조직 공유·보존·암호화 정책은 배포 환경에서 별도 관리합니다.",
        "Storage is isolated per authenticated identity. Organization sharing, retention and encryption are deployment controls.",
        tenant_id=tenant, storage_scope="oidc_identity")


def workspace_path(base_dir: str | Path, decision: AccessDecision) -> Path:
    """Select a database path without accepting any user-controlled path key."""
    if not isinstance(decision, AccessDecision) or not decision.allowed:
        raise PermissionError("Workspace access is blocked.")
    base = Path(base_dir).expanduser().resolve()
    if decision.mode == "public_demo" and decision.storage_scope == "public_shared" and decision.tenant_id is None:
        target = base / "projects.db"
    elif (decision.mode == "private_oidc" and decision.storage_scope == "oidc_identity"
          and isinstance(decision.tenant_id, str) and len(decision.tenant_id) == 64
          and all(ch in "0123456789abcdef" for ch in decision.tenant_id)):
        target = base / "private" / decision.tenant_id / "projects.db"
    else:
        raise PermissionError("Workspace decision is invalid.")
    if not target.resolve().is_relative_to(base):
        raise PermissionError("Workspace path escapes its configured storage root.")
    return target
