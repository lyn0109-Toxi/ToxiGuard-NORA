from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import nora.access_workbench as workbench
from nora.access_control import access_context


ROOT = Path(__file__).resolve().parents[1]


class Stopped(RuntimeError):
    pass


class LoggedOut(RuntimeError):
    pass


class FakeStreamlit:
    def __init__(self, *, claims=None, configured=True, logged=True, session=None, clicks=()):
        self.session_state = {} if session is None else session
        self.secrets = {"auth": {"redirect_uri": "https://app.test/oauth2callback",
                                 "cookie_secret": "not-an-actual-secret-software-fixture-only-64characters",
                                 "client_id": "test-client", "client_secret": "test-fixture",
                                 "server_metadata_url": "https://id.example.test/.well-known/openid-configuration"}} if configured else {}
        self.user = SimpleNamespace(to_dict=lambda: claims or {}, is_logged_in=logged)
        self.clicks = set(clicks)
        self.logins = []
        self.errors = []
        self.captions = []
        self.logout_count = 0

    def button(self, _label, *, key):
        return key in self.clicks

    def error(self, message):
        self.errors.append(message)

    def caption(self, message):
        self.captions.append(message)

    def login(self, provider):
        self.logins.append(provider)

    def logout(self):
        self.logout_count += 1
        raise LoggedOut()

    def stop(self):
        raise Stopped()


class AccessWorkbenchTests(unittest.TestCase):
    def claims(self, subject="one", **changes):
        now = time.time()
        values = {"iss": "https://id.example.test", "sub": subject, "iat": now-120, "exp": now+300}
        values.update(changes)
        return values

    def run_gate(self, fake, folder, mode="private_oidc", **env):
        variables = {"NTR_ACCESS_MODE": mode, "NTR_OIDC_PROVIDER": "",
                     "NTR_ALLOWED_OIDC_ISSUERS": "https://id.example.test", **env}
        with patch.object(workbench, "st", fake), patch.dict(os.environ, variables):
            return workbench.enforce_workspace_access(Path(folder))

    def test_new_public_sessions_have_distinct_paths_and_cannot_enumerate_legacy_store(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = Path(folder)/"projects.db"
            legacy.write_bytes(b"legacy-store-sentinel")
            first, second = FakeStreamlit(), FakeStreamlit()
            self.run_gate(first, folder, "public_demo")
            self.run_gate(second, folder, "public_demo")
            a, b = map(Path, [first.session_state["_ntr_workspace_db"], second.session_state["_ntr_workspace_db"]])
            self.assertNotEqual(a, b)
            self.assertIn("demo_sessions", a.parts)
            self.assertNotEqual(a, legacy)
            self.assertEqual(legacy.read_bytes(), b"legacy-store-sentinel")
            self.assertFalse(a.exists() or b.exists())  # Access selection alone does not open a DB.

    def test_same_public_session_preserves_path_and_live_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit()
            self.run_gate(fake, folder, "public_demo")
            path = fake.session_state["_ntr_workspace_db"]
            fake.session_state["nora_project"] = {"edited": "own session"}
            self.run_gate(fake, folder, "public_demo")
            self.assertEqual(fake.session_state["_ntr_workspace_db"], path)
            self.assertEqual(fake.session_state["nora_project"], {"edited": "own session"})

    def test_public_to_private_and_principal_change_clear_all_prior_customer_state(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit(claims=self.claims())
            self.run_gate(fake, folder, "public_demo")
            fake.session_state.update(nora_project="public project", assessment_result="old result", upload="old bytes")
            self.run_gate(fake, folder)
            first_path = fake.session_state["_ntr_workspace_db"]
            self.assertNotIn("nora_project", fake.session_state)
            self.assertNotIn("assessment_result", fake.session_state)
            self.assertNotIn("upload", fake.session_state)
            fake.session_state.update(nora_project="private one", generated_pdf="private bytes")
            fake.user = SimpleNamespace(to_dict=lambda: self.claims("two"), is_logged_in=True)
            self.run_gate(fake, folder)
            self.assertNotEqual(fake.session_state["_ntr_workspace_db"], first_path)
            self.assertNotIn("nora_project", fake.session_state)
            self.assertNotIn("generated_pdf", fake.session_state)

    def test_private_failure_clears_previous_identity_before_stopping(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit(claims=self.claims())
            self.run_gate(fake, folder)
            fake.session_state.update(nora_project="private data", upload="private upload")
            fake.user = SimpleNamespace(to_dict=lambda: self.claims(exp=time.time()-1), is_logged_in=True)
            with self.assertRaises(Stopped):
                self.run_gate(fake, folder)
            self.assertNotIn("nora_project", fake.session_state)
            self.assertNotIn("upload", fake.session_state)
            self.assertNotIn("_ntr_workspace_db", fake.session_state)
            self.assertEqual(fake.session_state["_ntr_access_namespace"], "blocked")
            self.assertFalse(list(Path(folder).rglob("projects.db")))

    def test_private_first_run_does_not_reuse_previously_unbound_state(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit(claims=self.claims(), session={"nora_project": "pre-auth data", "upload": b"bytes"})
            self.run_gate(fake, folder)
            self.assertNotIn("nora_project", fake.session_state)
            self.assertNotIn("upload", fake.session_state)

    def test_private_invalid_configuration_blocks_without_reading_user_claims(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit(configured=False)
            fake.user = SimpleNamespace(to_dict=lambda: (_ for _ in ()).throw(AssertionError("user read before config")))
            with self.assertRaises(Stopped):
                self.run_gate(fake, folder)
            self.assertTrue(fake.errors)
            self.assertNotIn("_ntr_workspace_db", fake.session_state)
            self.assertFalse(list(Path(folder).rglob("projects.db")))

    def test_insecure_callback_or_metadata_and_placeholder_cookie_fail_closed(self):
        for field,value in [("redirect_uri","http://remote.example.test/oauth2callback"),
                            ("server_metadata_url","http://id.example.test/.well-known/openid-configuration"),
                            ("cookie_secret","short"),
                            ("cookie_secret","REPLACE_WITH_A_LONG_RANDOM_SECRET")]:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as folder:
                fake=FakeStreamlit(claims=self.claims())
                fake.secrets["auth"][field]=value
                with self.assertRaises(Stopped):self.run_gate(fake,folder)
                self.assertNotIn("_ntr_workspace_db",fake.session_state)

    def test_signin_and_logout_controls_do_not_preserve_project_state(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = FakeStreamlit(logged=False, clicks={"ntr_private_signin"})
            with self.assertRaises(Stopped):self.run_gate(fake, folder)
            self.assertEqual(fake.logins, [None])
            fake = FakeStreamlit(claims=self.claims(), clicks={"ntr_private_signout"})
            decision = self.run_gate(fake, folder)
            fake.session_state["nora_project"] = "private data"
            with patch.object(workbench, "st", fake), self.assertRaises(LoggedOut):
                workbench.render_access_status(decision)
            self.assertEqual(fake.session_state, {})
            self.assertEqual(fake.logout_count, 1)

    def test_actual_private_app_stops_before_project_creation_or_storage_open(self):
        script = """
from pathlib import Path
import os
from streamlit.testing.v1 import AppTest
app=AppTest.from_file('streamlit_app.py',default_timeout=60).run()
assert not app.exception,[x.message for x in app.exception]
assert app.error,[x.value for x in app.error]
assert 'nora_project' not in app.session_state
assert '_ntr_workspace_db' not in app.session_state
assert not list(Path(os.environ['NORA_DATA_DIR']).rglob('projects.db'))
"""
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                env={**os.environ, "NTR_ACCESS_MODE": "private_oidc", "NTR_OIDC_PROVIDER": "missing-test-provider",
                     "NTR_ALLOWED_OIDC_ISSUERS": "https://id.example.test", "NORA_DATA_DIR": folder,
                     "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True,text=True,timeout=90)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__ == "__main__":
    unittest.main()
