# The reconciler's unit tests, tests/test_*.py, run with unittestCheckHook against the
# package source. They cover the config contract, the planner over an
# in-memory directory, and the command line's output. They need no DC and no Samba, so
# this derivation does not depend on lib/samba.nix. The certificate checks need cryptography.
{
  pkgs,
  ...
}:

let
  inherit (pkgs) lib;

  python = pkgs.python3;

  # The release version, from the project's pyproject.toml.
  version = (builtins.fromTOML (builtins.readFile ../py/samba_dc/pyproject.toml)).project.version;

  # The test modules sit beside the flat tests/ directory, so only they are copied.
  testModules = lib.fileset.toSource {
    fileset = lib.fileset.fileFilter (file: file.hasExt "py" && lib.hasPrefix "test_" file.name) ./.;
    root = ./.;
  };
in
python.pkgs.buildPythonPackage {
  build-system = [ python.pkgs.setuptools ];
  meta = {
    description = "Unit tests for samba-dc-reconcile, without a domain controller";
    license = lib.licenses.mit;
  };
  # cryptography builds the test certificates (test_certificate.py).
  nativeCheckInputs = [
    python.pkgs.cryptography
    python.pkgs.unittestCheckHook
  ];
  # The project's own name: the metadata check looks for the package under it.
  pname = "samba-dc-reconcile";
  postPatch = ''
    mkdir tests
    cp ${testModules}/test_*.py tests/
  '';
  # The package is not installed when the check phase runs, so import it from the source.
  preCheck = ''
    export PYTHONPATH="$PWD/src:$PYTHONPATH"
  '';
  pyproject = true;
  src = ../py/samba_dc;
  unittestFlags = [
    "-s"
    "tests"
    "-v"
  ];
  inherit version;
}
