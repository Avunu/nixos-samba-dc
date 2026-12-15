# flake-parts module for consumers (flakeModules.default). It exposes the NixOS modules
# at the same paths flake.nix's nixosModules outputs use.
_: {
  flake.nixosModules = {
    client = ./client.nix;
    default = ./default.nix;
    server = ./server.nix;
  };
}
