# Client module: a stub. The client (Kerberos, SSSD, sudo, SSH keys and the domain join)
# is not built yet. Until it is built, enabling it fails evaluation.
{ config, lib, ... }:
{
  config.assertions = [
    {
      assertion = !config.services.samba-nix.client.enable;
      message = "not implemented yet";
    }
  ];

  options.services.samba-nix.client.enable = lib.mkOption {
    default = false;
    description = "Join this host to the directory. Not implemented yet.";
    type = lib.types.bool;
  };
}
