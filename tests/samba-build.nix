# The Samba build as an Active Directory domain controller, checked without a VM.
# A nixpkgs bump that changes the build's inputs rebuilds Samba. This check then fails if the
# build lacks what the module runs: the pinned version, the binaries, the DC services, the
# command-line flags, shared libraries that resolve, the Python names, the samba-tool
# subcommands, and the interpreter that samba_dnsupdate runs under.
#
# It does not start the DC and does not check samba-tool option names or Python call
# signatures. The Samba source is pinned (lib/samba.nix), so a lock bump cannot change those.
# The VM tests run the DC, the smb.conf, the admin script and the reconciler (server-vm,
# reconciler). Linux only.
{
  pkgs,
  checks,
  samba ? import ../lib/samba.nix { inherit pkgs; },
}:

let
  inherit (pkgs) lib;

  # The interpreter of the admin script (modules/server.nix, pythonEnv).
  python = pkgs.python3.withPackages (ps: [
    ps.cryptography
    ps.dnspython
    ps.markdown
  ]);

  # The Samba names the admin script (modules/server.nix:160-173) and directory.py import.
  # tdb is not imported by either: samba.provision reaches it through samba3, so the
  # reconciler's PYTHONPATH needs it (lib/samba.nix pythonPaths).
  imports = pkgs.writeText "samba-imports.py" ''
    import ldb
    import tdb
    from samba.auth import system_session
    from samba.credentials import Credentials
    from samba.dcerpc import security
    from samba.dsdb import (
        DS_DOMAIN_FUNCTION_2012,
        DS_DOMAIN_FUNCTION_2012_R2,
        DS_DOMAIN_FUNCTION_2016,
        GTYPE_SECURITY_GLOBAL_GROUP,
    )
    from samba.functional_level import string_to_level
    from samba.ndr import ndr_unpack
    from samba.param import LoadParm
    from samba.provision import provision
    from samba.samdb import SamDB

    assert string_to_level("2016") == DS_DOMAIN_FUNCTION_2016
  '';
in
checks.script "samba-build"
  {
    tools = [
      pkgs.coreutils
      pkgs.gnugrep
      (lib.getBin pkgs.glibc)
    ];
  }
  ''
    set -eu
    dc=${samba}

    # The binary reports the pinned release (lib/samba.nix version).
    test "$("$dc/sbin/samba" -V)" = "Version ${samba.version}"

    # The binaries the module runs: the DC (modules/server.nix ExecStart), samba-tool and
    # smbcontrol, and samba_dnsupdate, which the DC runs at start.
    for f in sbin/samba bin/samba-tool bin/smbcontrol bin/samba_dnsupdate; do
      test -x "$dc/$f"
    done

    # The services an AD domain controller loads. The module does not list them: they are
    # Samba's defaults for server role = active directory domain controller.
    for s in dns drepl kcc kdc ldap ntp_signd; do
      test -f "$dc/lib/samba/service/$s.so"
    done

    # Shared libraries resolve for the DC binary and every service, so a dependency that a
    # nixpkgs bump drops fails here, not when the DC starts.
    for f in "$dc"/sbin/samba "$dc"/lib/samba/service/*.so; do
      if ldd "$f" | grep -q 'not found'; then
        ldd "$f" >&2
        exit 1
      fi
    done

    # The DC's ExecStart options (modules/server.nix). --help must exit 0.
    "$dc/sbin/samba" --help > samba-help.txt
    grep -q -e '--configfile' samba-help.txt
    grep -q -e '--foreground' samba-help.txt
    grep -q -e '--no-process-group' samba-help.txt

    # samba_dnsupdate's wrapper adds the site packages it needs (dnspython among them), and
    # the script imports them before it parses arguments. --help therefore loads them without
    # creating a DNS resolver or making an update.
    "$dc/bin/samba_dnsupdate" --help > dnsupdate-help.txt

    # The smbcontrol message that reloads certificates after ACME renewal (modules/server.nix).
    # This only shows the name is in the binary, not that the DC handles it.
    grep -a -q -F reload-certs "$dc/bin/smbcontrol"

    # The Python names, with the interpreter and path the module uses.
    PYTHONPATH=${lib.escapeShellArg samba.passthru.pythonPath} ${python}/bin/python3 ${imports}

    # The samba-tool subcommands the admin script runs.
    "$dc/bin/samba-tool" domain passwordsettings set --help > /dev/null
    "$dc/bin/samba-tool" dsacl get --help > /dev/null
    "$dc/bin/samba-tool" dsacl set --help > /dev/null

    touch "$out"
  ''
