# samba-dc-pkinit-check: the KDC's PKINIT files, refused before the DC starts when they cannot work
# (lib/pkinit-check.sh). The module runs it as ExecStartPre beside samba-dc-tls-check, and
# tests/pkinit-check.nix runs it on generated files.
{ pkgs }:
pkgs.writeShellApplication {
  name = "samba-dc-pkinit-check";
  runtimeInputs = [
    pkgs.coreutils
    pkgs.gnugrep
    pkgs.openssl
    pkgs.gnused
  ];
  text = builtins.readFile ./pkinit-check.sh;
}
