"""Streamlit access gate before any project or cached store is selected."""
from __future__ import annotations

import os
from pathlib import Path
import re
import uuid
from urllib.parse import urlsplit
import streamlit as st

from .access_control import access_context, workspace_path


def enforce_workspace_access(base_dir: Path, *, language="ko"):
    def l(ko,en):return en if language=="en" else ko
    mode=os.environ.get("NTR_ACCESS_MODE","public_demo")
    provider=os.environ.get("NTR_OIDC_PROVIDER","")
    configured=False; claims={}; logged=False
    if mode=="private_oidc":
        try:
            auth=st.secrets.get("auth",{})
            p=auth.get(provider,{}) if provider else auth
            valid_provider=not provider or bool(re.fullmatch(r"[A-Za-z0-9-]{1,80}",provider))
            configured=bool(valid_provider and all(isinstance(auth.get(k),str) and auth[k].strip() for k in ("redirect_uri","cookie_secret"))
                            and all(isinstance(p.get(k),str) and p[k].strip() for k in ("client_id","client_secret","server_metadata_url")))
            if configured:
                redirect=urlsplit(auth["redirect_uri"])
                metadata=urlsplit(p["server_metadata_url"])
                cookie=auth["cookie_secret"]
                configured=bool(len(cookie)>=32 and not cookie.startswith("REPLACE_")
                    and metadata.scheme=="https" and metadata.hostname and not metadata.username and not metadata.password
                    and redirect.hostname and not redirect.username and not redirect.password
                    and (redirect.scheme=="https" or (redirect.scheme=="http" and redirect.hostname in {"localhost","127.0.0.1","::1"})))
        except Exception:
            configured=False
        if configured:
            try:
                claims=st.user.to_dict()
                logged=st.user.is_logged_in is True
            except Exception:
                claims={};logged=False
    allowed=tuple(v.strip() for v in os.environ.get("NTR_ALLOWED_OIDC_ISSUERS","").split(",") if v.strip())
    decision=access_context(mode,claims,auth_configured=configured,is_logged_in=logged,allowed_issuers=allowed)
    namespace=("private:"+decision.tenant_id) if decision.allowed and decision.tenant_id else mode if decision.allowed else "blocked"
    previous=st.session_state.get("_ntr_access_namespace")
    if (previous is not None and previous!=namespace) or (previous is None and mode=="private_oidc"):
        # Never preserve a previous principal's project, uploads or generated exports.
        st.session_state.clear()
    st.session_state["_ntr_access_namespace"]=namespace
    if not decision.allowed:
        st.session_state.pop("_ntr_workspace_db",None)
        st.error(decision.message_en if language=="en" else decision.message_ko)
        if configured and decision.login_required:
            if st.button(l("로그인", "Sign in"),key="ntr_private_signin"):
                st.login(provider or None)
        if logged and st.button(l("로그아웃", "Sign out"),key="ntr_private_signout_blocked"):
            st.session_state.clear();st.logout()
        st.stop()
    if mode=="public_demo":
        token=st.session_state.get("_ntr_demo_session_id")
        if not isinstance(token,str) or not re.fullmatch(r"[0-9a-f]{32}",token):
            token=uuid.uuid4().hex;st.session_state["_ntr_demo_session_id"]=token
        # Anonymous sessions do not enumerate the old shared public database.
        db=workspace_path(base_dir/"demo_sessions"/token,decision)
    else:
        db=workspace_path(base_dir,decision)
    if not db.resolve().is_relative_to(base_dir.resolve()):
        raise PermissionError("Workspace path escapes the configured storage root.")
    st.session_state["_ntr_workspace_db"]=str(db)
    st.session_state["_ntr_access_mode"]=mode
    return decision


def render_access_status(decision, *, language="ko"):
    def l(ko,en):return en if language=="en" else ko
    if decision.mode=="private_oidc":
        st.caption(l("비공개 모드 · 로그인 식별자별 저장 분리", "Private mode · storage per authenticated identity"))
        if st.button(l("로그아웃", "Sign out"),key="ntr_private_signout"):
            st.session_state.clear();st.logout()
    else:
        st.caption(l("공개 데모 · 세션별 작업공간. 비공개 고객자료를 입력하지 마십시오. 새로고침·재배포 전 프로젝트 JSON을 내보내세요.",
                     "Public demo · session workspace. Do not enter confidential customer data. Export project JSON before refreshing or redeployment."))
