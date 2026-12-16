# Known-good input for tests/option_order.py. Every attribute set in this file is in
# order, so the checker must report nothing here.
{ lib }:
{
  alpha = 1;
  beta = {
    a = 1;
    b = 2;
  };
  empty = { };
  "gamma-quoted" = {
    x = 1;
    y = 2;
  };
  # inherit lines are not bindings, so they are skipped.
  inherit lib;
  listed = [
    {
      k = 1;
      m = 2;
    }
  ];
  recursive = rec {
    a = 1;
    b = a;
  };
  # Dotted names group by their first segment, and a segment may repeat.
  services.samba-dc.server.enable = true;
  services.samba-dc.server.hostIp = "198.51.100.10";
  services.samba-dc.server.domain.realm = "AD.EXAMPLE.COM";
  zeta = {
    inherit lib;
  };
}
