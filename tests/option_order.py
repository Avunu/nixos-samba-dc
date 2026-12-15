"""Check that attribute sets are alphabetised.

Inside every attribute set literal (``{ ... }`` and ``rec { ... }``), the bindings
ascend by name. A dotted binding is grouped by its first segment, so ``a.x`` and
``a.y`` sit together, and the same first segment may repeat. ``inherit`` lines are
not bindings and are ignored. A dynamic name (``${name} = ...``) has no place in the
order, so it is reported.

Files are read with the tree-sitter-nix grammar, loaded from its shared object,
rather than with a hand-written lexer. Names are compared as Python strings, which
for text sorts in the same order as UTF-8 bytes.

Usage::

    python3 option_order.py --grammar PARSER_SO [--self-test FIXTURE_DIR] [PATH ...]

``PATH`` is a ``.nix`` file or a directory searched recursively, and the default is
``.``. Directories named ``.git``, ``.scratch`` or ``.devenv`` are skipped, and so is
``tests/fixtures``. The exit status is 0 when every set is in order, 1 when one is
not, and 2 when the grammar cannot be loaded.

``--self-test DIR`` tests the checker itself. ``DIR/good.nix`` must have no
violations. ``DIR/bad.nix`` must have violations on exactly the lines that carry the
marker comment ``option-order-violation``.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from tree_sitter import Language, Node, Parser

ATTRSET_KINDS = frozenset({"attrset_expression", "rec_attrset_expression"})
SKIP_DIRS = frozenset({".git", ".scratch", ".devenv"})
FIXTURE_TREE = ("tests", "fixtures")
MARKER = "option-order-violation"


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def load_parser(so_path: str) -> Parser:
    """A parser for the tree-sitter-nix grammar in the shared object at ``so_path``.

    The object exports ``tree_sitter_nix()``, which returns a ``TSLanguage *``. The
    binding takes a capsule, so the pointer is wrapped in one through the C API.
    """
    lib = ctypes.CDLL(so_path)
    entry = lib.tree_sitter_nix
    entry.restype = ctypes.c_void_p
    entry.argtypes = []
    new_capsule = ctypes.pythonapi.PyCapsule_New
    new_capsule.restype = ctypes.py_object
    new_capsule.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
    capsule = new_capsule(entry(), b"tree_sitter.Language", None)
    return Parser(Language(capsule))


def _walk(root: Node) -> Iterator[Node]:
    """Every node under ``root``, root included."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(node.children)


def _syntax_errors(root: Node) -> Iterator[Node]:
    """The ERROR and MISSING nodes under ``root``."""
    stack = [root]
    while stack:
        node = stack.pop()
        if not node.has_error:
            continue
        if node.is_error or node.is_missing:
            yield node
        else:
            stack.extend(node.children)


def _first_name(binding: Node, source: bytes) -> str | None:
    """The first attribute name of ``binding``, or ``None`` when it is dynamic.

    An identifier is its own text. A quoted name is the text between its quotes, as
    written, so an escape in it is compared in its spelled form.
    """
    attrpath = binding.child_by_field_name("attrpath")
    if attrpath is None:
        return None
    attrs = attrpath.children_by_field_name("attr")
    if not attrs:
        return None
    first = attrs[0]
    if first.type == "identifier":
        return source[first.start_byte : first.end_byte].decode()
    if first.type == "string_expression" and all(
        child.type != "interpolation" for child in first.children
    ):
        return source[first.start_byte + 1 : first.end_byte - 1].decode()
    return None


def _check_set(attrset: Node, source: bytes, path: str) -> list[Violation]:
    """The bindings of one attribute set that sort before an earlier binding.

    Each name is compared with the greatest name so far, so a dotted group split by
    another binding is reported at its second part. ``inherit`` lines are skipped.
    """
    binding_set = next(
        (child for child in attrset.named_children if child.type == "binding_set"),
        None,
    )
    if binding_set is None:
        return []
    found: list[Violation] = []
    greatest: tuple[str, int] | None = None
    for child in binding_set.named_children:
        if child.type != "binding":
            continue
        line = child.start_point.row + 1
        name = _first_name(child, source)
        if name is None:
            found.append(
                Violation(
                    path,
                    line,
                    "dynamic attribute name: a name built by interpolation cannot be"
                    " checked for order",
                )
            )
            continue
        if greatest is not None and name < greatest[0]:
            found.append(
                Violation(
                    path,
                    line,
                    f'"{name}" sorts before "{greatest[0]}" (line {greatest[1]}):'
                    " keep names ascending, and group dotted names by first segment",
                )
            )
        if greatest is None or name > greatest[0]:
            greatest = (name, line)
    return found


def check_source(source: bytes, path: str, parser: Parser) -> list[Violation]:
    """The violations in one file's ``source``. A file that does not parse is one."""
    root = parser.parse(source).root_node
    if root.has_error:
        return [
            Violation(
                path,
                node.start_point.row + 1,
                "does not parse; fix the syntax before its order can be checked",
            )
            for node in _syntax_errors(root)
        ]
    found: list[Violation] = []
    for node in _walk(root):
        if node.type in ATTRSET_KINDS:
            found.extend(_check_set(node, source, path))
    return sorted(found, key=lambda violation: violation.line)


def check_file(path: Path, parser: Parser) -> list[Violation]:
    return check_source(path.read_bytes(), str(path), parser)


def _skipped_dir(path: Path) -> bool:
    return path.name in SKIP_DIRS or path.parts[-2:] == FIXTURE_TREE


def nix_files(roots: Iterable[Path]) -> Iterator[Path]:
    """Each ``.nix`` file under ``roots``, in a stable order, skipping the directories
    the module docstring names."""
    for root in roots:
        if root.is_file():
            yield root
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            here = Path(dirpath)
            dirnames[:] = sorted(
                name for name in dirnames if not _skipped_dir(here / name)
            )
            for name in sorted(filenames):
                if name.endswith(".nix"):
                    yield here / name


def self_test(parser: Parser, fixtures: Path) -> list[str]:
    """Faults in the checker, as messages. An empty list means it passed."""
    problems: list[str] = []
    good = fixtures / "good.nix"
    bad = fixtures / "bad.nix"
    for violation in check_file(good, parser):
        problems.append(f"good.nix was flagged: {violation}")
    marked = {
        number
        for number, text in enumerate(bad.read_text().splitlines(), start=1)
        if MARKER in text
    }
    if not marked:
        problems.append(f"{bad} has no line marked {MARKER}")
    reported = {violation.line for violation in check_file(bad, parser)}
    for line in sorted(marked - reported):
        problems.append(f"{bad}:{line}: marked, but not reported")
    for line in sorted(reported - marked):
        problems.append(f"{bad}:{line}: reported, but not marked")
    return problems


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(
        description="Check that attribute sets are alphabetised."
    )
    cli.add_argument(
        "--grammar",
        required=True,
        metavar="PARSER_SO",
        help="the tree-sitter-nix grammar, the shared object named parser",
    )
    cli.add_argument(
        "--self-test",
        metavar="FIXTURE_DIR",
        help="first check the checker against FIXTURE_DIR/good.nix and bad.nix",
    )
    cli.add_argument("paths", nargs="*", default=["."], metavar="PATH")
    args = cli.parse_args(argv)

    try:
        parser = load_parser(args.grammar)
    except OSError as err:
        print(f"option-order: cannot load the grammar: {err}", file=sys.stderr)
        return 2

    if args.self_test is not None:
        problems = self_test(parser, Path(args.self_test))
        for problem in problems:
            print(f"option-order self-test: {problem}", file=sys.stderr)
        if problems:
            return 1
        print(f"option-order: self-test passed on {args.self_test}")

    files = list(nix_files(Path(path) for path in args.paths))
    if not files:
        # A scan of nothing must not pass: a wrong path would otherwise look like success.
        print(
            "option-order: no .nix files found under the given paths", file=sys.stderr
        )
        return 1
    violations = [violation for path in files for violation in check_file(path, parser)]
    for violation in violations:
        print(violation)
    if violations:
        print(
            f"option-order: {len(violations)} violation(s), in {len(files)} .nix"
            " file(s) scanned",
            file=sys.stderr,
        )
        return 1
    print(
        f"option-order: {len(files)} .nix file(s) scanned, every attribute set in order"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
