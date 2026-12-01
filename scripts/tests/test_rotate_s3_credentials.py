# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "rotate-s3-credentials.py"
spec = importlib.util.spec_from_file_location("rotate_s3", path)
rotation = importlib.util.module_from_spec(spec)
# The CLI depends on python-ovh; these unit tests use no cloud SDK or credentials.
with patch.dict(sys.modules, {"ovh": Mock()}):
    spec.loader.exec_module(rotation)


class TestRotation(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.client = Mock()
        self.cloud = {"old-1122": "previous"}
        self.github = {rotation.ACCESS_SECRET_NAME: "old-1122", rotation.SECRET_SECRET_NAME: "previous"}
        self.stream = io.StringIO()
        self.stack.enter_context(contextlib.redirect_stdout(self.stream))
        self.stack.enter_context(contextlib.redirect_stderr(self.stream))
        self.stack.enter_context(patch.object(rotation, "make_ovh_client", return_value=self.client))
        self.stack.enter_context(patch.object(rotation, "list_access_keys", side_effect=lambda *a: list(self.cloud)))
        self.stack.enter_context(patch.object(rotation, "create_credentials", side_effect=self.create))
        self.stack.enter_context(patch.object(rotation, "revoke_credentials", side_effect=self.revoke))
        self.verify = self.stack.enter_context(patch.object(rotation, "verify_credentials"))
        self.publish = self.stack.enter_context(patch.object(rotation, "gh_set_secret", side_effect=self.write))
        self.confirm = self.stack.enter_context(patch.object(rotation, "gh_confirm_secrets"))
        self.client.post.side_effect = lambda path: {"secret": self.cloud[path.split("/")[-2]]}

    def create(self, *_):
        self.assertNotIn("new-3344", self.cloud)
        self.cloud["new-3344"] = "new-secret-value"
        return "new-3344", self.cloud["new-3344"]

    def revoke(self, client, project, user, keys):
        for key in keys:
            del self.cloud[key]

    def write(self, name, value, *_):
        self.github[name] = value

    def execute(self, *args):
        argv = ["rotate", "--project", "test", "--user-id", "test", "--repo", "org/repo",
                "--bucket", "test", "--region", "test", "--endpoint", "https://example.invalid", *args]
        with patch.object(sys, "argv", argv):
            return rotation.main()

    def test_partial_or_unacknowledged_publication_can_be_resumed(self):
        for name in (rotation.ACCESS_SECRET_NAME, rotation.SECRET_SECRET_NAME):
            for committed in (False, True):
                with self.subTest(name=name, committed=committed):
                    self.cloud = {"old-1122": "previous"}
                    self.github = {rotation.ACCESS_SECRET_NAME: "old-1122", rotation.SECRET_SECRET_NAME: "previous"}

                    def fail(target, value, *args):
                        if target != name or committed:
                            self.write(target, value)
                        if target == name:
                            raise RuntimeError("response lost")

                    self.publish.side_effect = fail
                    self.assertEqual(self.execute(), 1)
                    self.assertEqual(set(self.cloud), {"old-1122", "new-3344"})
                    self.publish.side_effect = self.write
                    self.assertEqual(self.execute("--resume", "3344"), 0)
                    self.assertEqual(set(self.cloud), {"old-1122", "new-3344"})
                    key = self.github[rotation.ACCESS_SECRET_NAME]
                    self.assertEqual(self.github[rotation.SECRET_SECRET_NAME], self.cloud[key])
        self.assertNotIn("new-secret-value", self.stream.getvalue())

    def test_verification_failure_revokes_only_unpublished_new_key(self):
        self.verify.side_effect = RuntimeError("failed")
        self.assertEqual(self.execute(), 1)
        self.assertEqual(self.cloud, {"old-1122": "previous"})
        self.publish.assert_not_called()

    def test_confirmation_failure_preserves_working_published_key(self):
        self.confirm.side_effect = RuntimeError("confirmation unavailable")
        self.assertEqual(self.execute(), 1)
        key = self.github[rotation.ACCESS_SECRET_NAME]
        self.assertEqual(self.github[rotation.SECRET_SECRET_NAME], self.cloud[key])

    def test_resume_rejects_ambiguous_suffix_and_dry_run_does_not_read_secret(self):
        self.cloud["extra-1122"] = "separate"
        self.assertEqual(self.execute("--resume", "1122"), 1)
        self.assertEqual(self.execute("--resume", "old-1122", "--dry-run"), 0)
        self.client.post.assert_not_called()
        self.publish.assert_not_called()

    def test_successful_rotation_retires_old_key(self):
        self.assertEqual(self.execute(), 0)
        self.assertEqual(self.cloud, {"new-3344": "new-secret-value"})
