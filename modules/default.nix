# The nixos-samba-dc NixOS modules: the domain controller (server.nix) and the client stub
# (client.nix, not built yet).
{
  imports = [
    ./server.nix
    ./client.nix
  ];
}
