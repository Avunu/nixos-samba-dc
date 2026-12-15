# Samba 4.25.3 built as an Active Directory domain controller.
#
# nixpkgs' samba is overridden with the DC and LDAP features on. Without enableLDAP,
# configure fails on tevent 0.17.4. The source is pinned here, so
# the version does not depend on the nixpkgs revision the flake locks.
{ pkgs }:
let
  inherit (pkgs) lib;
  version = "4.25.3";
  src = pkgs.fetchurl {
    hash = "sha256-wWCT8Bm4LDaxjiYddxnmzLOpy+TIbaPJTyR092KfDzQ=";
    url = "https://download.samba.org/pub/samba/stable/samba-${version}.tar.gz";
  };
  dc =
    (pkgs.samba.override {
      enableDomainController = true;
      enableLDAP = true;
    }).overrideAttrs
      { inherit version src; };
  sitePackages = pkgs.python3.sitePackages;
  # Samba's Python bindings (samba.*, ldb, samba.dcerpc) and tdb's bindings, which must
  # also be on PYTHONPATH. The list is what consumers that take paths one by one want, such
  # as ty's search path. The string is the same list joined with ':', for PYTHONPATH.
  pythonPaths = [
    "${dc}/${sitePackages}"
    "${pkgs.tdb}/${sitePackages}"
  ];
in
dc.overrideAttrs (old: {
  passthru = (old.passthru or { }) // {
    inherit pythonPaths;
    pythonPath = lib.concatStringsSep ":" pythonPaths;
  };
})
