# ty over the reconciler and its tests, the `ty` flake check. The configuration
# is the root ty.toml: python-version 3.14, py/samba_nix/src as the first-party root, and the
# tests/test_*.py files.
#
# Samba's Python bindings are not under this tree. The check adds the Samba build's
# site-packages with --extra-search-path, and gives ty the reconciler's interpreter for the
# third-party modules that Samba's own code imports.
{
  pkgs,
  checks,
  samba ? import ../lib/samba.nix { inherit pkgs; },
}:

let
  inherit (pkgs) lib;

  reconciler = import ../lib/reconciler.nix { inherit pkgs samba; };
  inherit (reconciler.passthru) interpreter sambaPythonPaths;

  # The files ty reads: the root ty.toml, the source root, and the test modules.
  sources = lib.fileset.toSource {
    fileset = lib.fileset.unions [
      ../ty.toml
      ../py/samba_nix/src
      (lib.fileset.fileFilter (file: file.hasExt "py" && lib.hasPrefix "test_" file.name) ../tests)
    ];
    root = ../.;
  };

  searchPaths = lib.concatMapStringsSep " " (
    path: "--extra-search-path ${lib.escapeShellArg path}"
  ) sambaPythonPaths;
in
checks.script "ty"
  {
    src = sources;
    tools = [ pkgs.ty ];
  }
  ''
    ty check --python ${interpreter} ${searchPaths}
    touch "$out"
  ''
