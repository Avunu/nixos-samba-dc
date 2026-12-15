"""The command line and its output, without a DC.

The live half (samba_nix.directory) is replaced by a fake for the run tests, so the exit
codes and the JSON lines are checked with the real plan and the real config checks.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest import mock

import samba_nix
from samba_nix import cli
from samba_nix.config import Config, parse_config
from samba_nix.model import Change, Directory
from samba_nix.plan import plan

BASE = "DC=ad,DC=example,DC=com"
OU = "OU=Staff,DC=ad,DC=example,DC=com"


def small_declaration() -> dict[str, Any]:
    return {
        "schema": 1,
        "baseDn": BASE,
        "usersOu": OU,
        "groups": [
            {
                "name": "staff",
                "description": "All staff",
                "gidNumber": 10002,
                "members": ["alice"],
            }
        ],
        "users": [
            {
                "name": "alice",
                "displayName": "Alice Example",
                "mail": "alice@example.com",
                "uidNumber": 10001,
                "gidNumber": 10002,
                "loginShell": "/bin/bash",
                "unixHome": "/home/alice",
                "groups": ["staff"],
                "disabled": False,
            }
        ],
    }


def fake_directory_module(fail_on: str | None) -> types.SimpleNamespace:
    """Stands in for samba_nix.directory. The live state is always empty."""

    class RecordingApplier:
        def __init__(self, db: object, config: Config, live: Directory) -> None:
            self.config = config

        def apply(self, change: Change) -> None:
            if change.kind == fail_on:
                raise RuntimeError("refused by the fake")

    return types.SimpleNamespace(
        connect=_connect,
        read_directory=_read_directory,
        Applier=RecordingApplier,
    )


def _connect(smb_conf: object, url: object) -> object:
    return object()


def _read_directory(db: object, base_dn: object) -> Directory:
    return Directory()


@contextlib.contextmanager
def fake_live(fail_on: str | None = None) -> Generator[None]:
    module = fake_directory_module(fail_on)
    with (
        mock.patch.dict(sys.modules, {"samba_nix.directory": module}),
        mock.patch.object(samba_nix, "directory", module, create=True),
    ):
        yield


class RecordTest(unittest.TestCase):
    def test_the_record_has_a_fixed_set_of_keys(self) -> None:
        change = Change(
            "create", "user", "alice", f"CN=alice,{OU}", new={"disabled": False}
        )
        self.assertEqual(
            set(change.record(applied=True)),
            {"action", "applied", "attribute", "dn", "kind", "name", "new", "old"},
        )

    def test_applied_is_passed_through(self) -> None:
        change = Change("create", "ou", OU, OU)
        self.assertIs(change.record(applied=False)["applied"], False)
        self.assertIs(change.record(applied=True)["applied"], True)

    def test_a_created_user_is_written_without_a_password(self) -> None:
        change = Change(
            "create",
            "user",
            "alice",
            f"CN=alice,{OU}",
            new={"disabled": False, "mail": "a@b.c"},
        )
        text = json.dumps(change.record(applied=True), sort_keys=True)
        self.assertNotIn("password", text.lower())


class EmitTest(unittest.TestCase):
    def test_one_sorted_json_object_per_line(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._emit({"b": 1, "a": 2})
        self.assertEqual(out.getvalue(), '{"a": 2, "b": 1}\n')


class ArgumentTest(unittest.TestCase):
    def test_config_is_required(self) -> None:
        # A usage error is exit 1, not 2: 2 is reserved for changes pending on a dry run.
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            cli.main([])
        self.assertEqual(raised.exception.code, 1)

    def test_dry_run_is_a_flag(self) -> None:
        args = cli.build_parser().parse_args(["--config", "x.json", "--dry-run"])
        self.assertTrue(args.dry_run)
        self.assertIsNone(args.url)
        self.assertIsNone(args.smb_conf)


class ConfigErrorTest(unittest.TestCase):
    def test_a_missing_file_exits_1_with_a_message(self) -> None:
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(err):
            rc = cli.main(["--config", str(Path(tmp) / "absent.json")])
        self.assertEqual(rc, 1)
        self.assertIn("invalid config: cannot read", err.getvalue())

    def test_an_invalid_declaration_exits_1_before_samba_is_touched(self) -> None:
        bad = small_declaration()
        bad["users"][0]["uidNumber"] = 0
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "directory.json"
            path.write_text(json.dumps(bad), encoding="utf-8")
            with (
                contextlib.redirect_stderr(err),
                mock.patch.dict(sys.modules, {"samba": None}),
            ):
                rc = cli.main(["--config", str(path)])
        self.assertEqual(rc, 1)
        self.assertIn("users[0].uidNumber must be between 1", err.getvalue())

    def test_an_unreadable_directory_exits_1(self) -> None:
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "directory.json"
            path.write_text(json.dumps(small_declaration()), encoding="utf-8")
            with (
                contextlib.redirect_stderr(err),
                mock.patch.dict(sys.modules, {"samba": None}),
            ):
                rc = cli.main(["--config", str(path), "--url", "ldapi:///nonexistent"])
        self.assertEqual(rc, 1)
        self.assertIn("cannot read the directory", err.getvalue())


class RunTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "directory.json"
        self.path.write_text(json.dumps(small_declaration()), encoding="utf-8")
        self.config = parse_config(small_declaration())
        self.expected = plan(self.config, Directory())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cli(
        self, *args: str, fail_on: str | None = None
    ) -> tuple[int, list[dict[str, object]], str]:
        out = io.StringIO()
        err = io.StringIO()
        with (
            fake_live(fail_on),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            rc = cli.main(["--config", str(self.path), *args])
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        return rc, lines, err.getvalue()

    def test_a_dry_run_with_pending_changes_exits_2_and_writes_nothing(self) -> None:
        rc, lines, _ = self.run_cli("--dry-run")
        self.assertEqual(rc, 2)
        self.assertEqual(len(lines), len(self.expected))
        self.assertTrue(all(line["applied"] is False for line in lines))

    def test_a_run_that_applies_everything_exits_0_with_one_line_per_change(
        self,
    ) -> None:
        rc, lines, err = self.run_cli()
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(lines), len(self.expected))
        self.assertTrue(all(line["applied"] is True for line in lines))
        self.assertEqual(lines[0]["kind"], "ou")

    def test_a_failed_change_stops_the_run_with_exit_1(self) -> None:
        rc, lines, err = self.run_cli(fail_on="user")
        self.assertEqual(rc, 1)
        # The OU and the group were made before the user failed, and they are reported.
        self.assertEqual([line["kind"] for line in lines], ["ou", "group"])
        self.assertIn(
            "create user 'alice' failed: RuntimeError: refused by the fake", err
        )


if __name__ == "__main__":
    unittest.main()
