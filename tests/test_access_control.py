from pathlib import Path
import tempfile
import unittest

from nora.access_control import access_context, workspace_path
from nora.projects import ProjectBundle, ProjectStore


class PrivateWorkspaceTests(unittest.TestCase):
    def decision(self, subject="subject-1", issuer="https://id.example.test", **changes):
        claims = {"iss": issuer, "sub": subject, "iat": 1000, "exp": 2000, "email": "same@example.test"}
        claims.update(changes.pop("claims", {}))
        kwargs = {"auth_configured": True, "is_logged_in": True, "allowed_issuers": [issuer], "now_utc": 1500}
        kwargs.update(changes)
        return access_context("private_oidc", claims, **kwargs)

    def test_public_store_path_is_backward_compatible_with_demo_notice(self):
        with tempfile.TemporaryDirectory() as folder:
            d = access_context()
            self.assertTrue(d.allowed)
            self.assertEqual(d.storage_scope, "public_shared")
            self.assertIn("비공개", d.message_ko)
            self.assertEqual(workspace_path(folder, d), Path(folder).resolve() / "projects.db")

    def test_private_never_falls_back_when_config_or_identity_missing(self):
        for decision in [access_context("private_oidc"), self.decision(auth_configured=False),
                         self.decision(is_logged_in=False), self.decision(allowed_issuers=[]),
                         self.decision(subject=""), self.decision(claims={"iss": "https://untrusted.test"})]:
            with self.subTest(reason=decision.reason_code):
                self.assertFalse(decision.allowed)
                self.assertEqual(decision.storage_scope, "blocked")
                with self.assertRaises(PermissionError):
                    workspace_path("/tmp/ntr-blocked", decision)

    def test_invalid_mode_or_string_boolean_fail_closed(self):
        self.assertFalse(access_context("private").allowed)
        self.assertFalse(access_context("public-dem0").allowed)
        self.assertFalse(self.decision(is_logged_in="true").allowed)
        self.assertFalse(self.decision(auth_configured="true").allowed)

    def test_email_name_and_role_cannot_replace_oidc_subject(self):
        decision = self.decision(claims={"sub": None, "email": "admin@example.test", "role": "administrator"})
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, "subject_required")

    def test_invalid_unicode_identity_is_blocked_without_encoding_exception(self):
        self.assertFalse(self.decision(subject="bad\ud800subject").allowed)
        self.assertFalse(self.decision(issuer="https://bad\ud800.test").allowed)

    def test_malformed_or_insecure_issuer_configuration_blocks_without_crashing(self):
        for issuer in ["https://[", "https://issuer.test:bad", "http://issuer.test", "https://user:pass@issuer.test",
                       "https://issuer.test?q=token", "https://issuer.test/#fragment", "https://iss uer.test"]:
            with self.subTest(issuer=issuer):self.assertFalse(self.decision(issuer=issuer).allowed)
        self.assertFalse(self.decision(allowed_issuers=123).allowed)

    def test_expired_missing_or_invalid_token_time_claims_are_blocked(self):
        for change in [{"exp": 1500}, {"exp": 1499}, {"exp": None}, {"exp": "2000"},
                       {"exp": float("inf")}, {"exp": True}, {"iat": None}, {"iat": 1561},
                       {"iat": float("nan")}, {"iat": 2100}, {"iat": -1}, {"exp": 10**1000}, {"iat": 10**1000}]:
            with self.subTest(change=change):
                self.assertFalse(self.decision(claims=change).allowed)
        self.assertTrue(self.decision(claims={"iat": 1559}).allowed)

    def test_identity_keys_are_stable_and_separate_across_issuer_and_subject(self):
        first = self.decision()
        same = self.decision(claims={"email": "changed@example.test", "name": "New display name"})
        different_subject = self.decision(subject="subject-2")
        different_issuer = self.decision(issuer="https://other-id.example.test")
        self.assertEqual(first.tenant_id, same.tenant_id)
        self.assertEqual(len({first.tenant_id, different_subject.tenant_id, different_issuer.tenant_id}), 3)
        self.assertEqual(len(first.tenant_id), 64)
        self.assertNotIn("subject", first.tenant_id)

    def test_actual_stores_cannot_list_another_identitys_project(self):
        with tempfile.TemporaryDirectory() as folder:
            a = ProjectStore(workspace_path(folder, self.decision("a")))
            b = ProjectStore(workspace_path(folder, self.decision("b")))
            p = ProjectBundle.new("Private customer A")
            a.save(p)
            self.assertIsNotNone(a.load(p.project_id))
            self.assertIsNone(b.load(p.project_id))
            self.assertNotEqual(a.path, b.path)

    def test_path_like_subject_stays_an_opaque_hashed_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            d = self.decision(subject="../../other/customer")
            self.assertTrue(d.allowed)
            p = workspace_path(folder, d)
            self.assertTrue(p.is_relative_to(Path(folder).resolve()))
            self.assertNotIn("..", p.parts)

    def test_symlink_cannot_redirect_private_database_outside_root(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            d = self.decision()
            target = workspace_path(folder, d)
            target.parent.mkdir(parents=True)
            target.symlink_to(Path(outside) / "elsewhere.db")
            with self.assertRaises(PermissionError):
                workspace_path(folder, d)


if __name__ == "__main__":
    unittest.main()
