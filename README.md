# samba-nix

A Samba Active Directory domain controller, declared as NixOS modules. It is built on the
devops-nix framework. The directory holds one copy of the realm, and nothing in it names a
node: the host that runs it supplies the address, the state and the certificate.

The examples use `example.com`: the realm `AD.EXAMPLE.COM`, the NetBIOS name `EXAMPLE`, and the
hostnames under `ad.example.com`. Replace them with your own.

## Status

- `nixosModules.server` (the domain controller, the TLS sync, the password policy, the reset
  right and the reconciler service): implemented.
- `nixosModules.client`: a stub. Enabling it fails evaluation.
- Authelia (`services.samba-nix.server.authelia`): a stub. Enabling it fails evaluation.
- The reconciler (`samba-nix-reconcile`): core implemented.

## Layout

- `lib/`: Nix building blocks, including the Samba 4.25.3 build (`lib/samba.nix`).
- `modules/`: `server.nix`, `client.nix` and `devenv.nix` (the development shell).
- `py/samba_nix/`: the reconciler, a Python package with a plain src layout.
- `tests/`: one flat directory. Each file is one flake check, wired as
  `import ./tests/<x>.nix { inherit pkgs checks; }`. `tests/fixtures/` holds test data.
- `.github/`: CI, dependency updates, releases, and the repository settings as data
  (`.github/repo-policy/`).

## Checks

`nix flake check` runs the Nix lint (nixfmt-rs, statix, deadnix), the workflow lint (actionlint
and zizmor), the `ty` type check, the Python tests, and the NixOS VM tests on Linux.
`prek run --all-files` runs the pre-commit hooks, which need no nix.

## Licence

MIT. See `LICENSE`.
