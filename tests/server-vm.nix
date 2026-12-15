# The domain controller in a NixOS VM: the configure checks, run against the module.
# checks.nixosTest "server-vm" gives the check
# vm-test-run-samba-nix-server-vm.
#
# The test stands in for the deployment, in fixtures/server-vm/prep.sh: the DC's address,
# a node-specific address that must not be advertised, and the certificates. It does not
# change the module. The reconciler is switched off, so that this test checks the server.
{ pkgs, checks }:
let
  samba = import ../lib/samba.nix { inherit pkgs; };
  inherit (samba) pythonPath;
  pythonEnv = pkgs.python3.withPackages (ps: [
    ps.cryptography
    ps.dnspython
    ps.markdown
  ]);
  prep = pkgs.writeShellApplication {
    name = "samba-test-prep";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.iproute2
      pkgs.openssl
    ];
    text = builtins.readFile ./fixtures/server-vm/prep.sh;
  };
in
checks.nixosTest "server-vm" {
  nodes.dc = {
    environment = {
      etc = {
        "samba-test/checks.py".source = ./fixtures/server-vm/checks.py;
        "samba-test/ldapmodify".text = "${pkgs.openldap}/bin/ldapmodify";
        "samba-test/writer.py".source = ./fixtures/server-vm/writer.py;
      };
      systemPackages = [
        pythonEnv
        pkgs.iproute2
        pkgs.krb5
        pkgs.openldap
        pkgs.openssl
        pkgs.procps
      ];
    };
    imports = [ ../modules/server.nix ];
    networking.firewall.enable = false;
    services.samba-nix.server = {
      adminPasswordFile = "/var/lib/samba-test/admin-password";
      domain = {
        netbiosName = "EXAMPLE";
        realm = "AD.EXAMPLE.COM";
      };
      enable = true;
      hostIp = "198.51.100.10";
      reconcile.enable = false;
      resetRight = {
        bindPasswordFile = "/var/lib/samba-test/bind-password";
        scopeDn = "OU=Staff,DC=ad,DC=example,DC=com";
      };
    };
    systemd.services.samba-test-prep = {
      before = [
        "samba-nix-provision.service"
        "samba-dc.service"
      ];
      description = "Test stand-ins for the deployment: the DC address, certificates and passwords";
      serviceConfig = {
        ExecStart = "${prep}/bin/samba-test-prep";
        RemainAfterExit = true;
        Type = "oneshot";
      };
      wantedBy = [ "multi-user.target" ];
    };
    virtualisation = {
      cores = 4;
      diskSize = 4096;
      memorySize = 3072;
    };
  };
  testScript = ''
    dc.start()
    dc.wait_for_unit("multi-user.target")
    dc.wait_for_unit("samba-dc.service")
    dc.wait_for_unit("samba-nix-configure.service")
    status, out = dc.execute(
        "PYTHONPATH=${pythonPath} SMB_CONF_PATH=/etc/samba/smb.conf "
        "${pythonEnv}/bin/python3 /etc/samba-test/checks.py 2>&1"
    )
    print("TEST OUTPUT (status %d):\n%s" % (status, out))
    if status != 0:
        raise Exception("server-vm checks failed: see the RESULT lines above")
  '';
}
