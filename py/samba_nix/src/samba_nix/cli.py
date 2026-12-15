"""samba-nix-reconcile: the command line.

    samba-nix-reconcile --config PATH [--url URL] [--smb-conf PATH] [--dry-run]

Exit codes:
    0  converged: nothing was pending, or every pending change was applied
    1  error: the config is invalid, the DC cannot be read, or a change failed
    2  changes pending on a dry run (nothing was written)

stdout holds one JSON object per change, and nothing else. stderr holds error text.
No output holds a password: a new user's generated password is never kept.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from samba_nix.config import Config, ConfigError, load_config
from samba_nix.model import Change
from samba_nix.plan import plan

PROG = "samba-nix-reconcile"
EXIT_CONVERGED = 0
EXIT_ERROR = 1
EXIT_PENDING = 2


class _Parser(argparse.ArgumentParser):
    """Exit 1 on a usage error. Exit 2 means changes are pending on a dry run, so argparse's
    default of 2 would make a bad invocation look like a successful dry run."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_ERROR, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog=PROG,
        description="Make a running Samba AD DC match the declared samba-nix directory.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        metavar="PATH",
        help="the declared directory, as JSON (the file modules/server.nix renders)",
    )
    parser.add_argument(
        "--url",
        metavar="URL",
        help=(
            "the DC's ldapi URL (default: the privileged socket, ldap_priv/ldapi, "
            "under the DC's private directory)"
        ),
    )
    parser.add_argument(
        "--smb-conf",
        metavar="PATH",
        help="the smb.conf to read (default: SMB_CONF_PATH, or Samba's default path)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="plan only: write nothing, and exit 2 if any change is pending",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        return _fail(f"invalid config: {exc}")
    return _run(config, args)


def _run(config: Config, args: argparse.Namespace) -> int:
    # Samba is imported here, not at module level, so the config checks above run on any
    # machine, and a missing Samba is reported as an error rather than a traceback.
    try:
        from samba_nix import directory

        db = directory.connect(args.smb_conf, args.url)
        live = directory.read_directory(db, config.base_dn)
    except Exception as exc:  # noqa: BLE001 -- any failure to reach the DC is exit 1
        return _fail(f"cannot read the directory: {_describe(exc)}")

    changes = plan(config, live)
    if args.dry_run:
        for change in changes:
            _emit(change.record(applied=False))
        return EXIT_PENDING if changes else EXIT_CONVERGED

    applier = directory.Applier(db, config, live)
    for change in changes:
        try:
            applier.apply(change)
        except Exception as exc:  # noqa: BLE001 -- a failed change stops the run with exit 1
            return _fail(f"{_label(change)} failed: {_describe(exc)}")
        _emit(change.record(applied=True))
    return EXIT_CONVERGED


def _emit(record: dict[str, object]) -> None:
    print(json.dumps(record, sort_keys=True), flush=True)


def _fail(message: str) -> int:
    print(f"{PROG}: {message}", file=sys.stderr)
    return EXIT_ERROR


def _label(change: Change) -> str:
    return f"{change.action} {change.kind} {change.name!r}"


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"
