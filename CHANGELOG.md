# Changelog

## [1.1.0](https://github.com/Avunu/nixos-samba-dc/compare/v1.0.0...v1.1.0) (2026-12-18)


### Features

* add opt-in nftables firewall rule and journal audit logging ([#9](https://github.com/Avunu/nixos-samba-dc/issues/9)) ([fc1a1d2](https://github.com/Avunu/nixos-samba-dc/commit/fc1a1d2d1893bc1e706ae97e2d696347053d925b))
* **client:** join clients to the domain with SSSD and smart-card sign-in ([#13](https://github.com/Avunu/nixos-samba-dc/issues/13)) ([7a7a8d2](https://github.com/Avunu/nixos-samba-dc/commit/7a7a8d24efac662f654a7d057d4f1a2a150a89f4))
* declare OpenID Connect applications in nixosModules.authentik ([#14](https://github.com/Avunu/nixos-samba-dc/issues/14)) ([50f80de](https://github.com/Avunu/nixos-samba-dc/commit/50f80dea584263124fcc505a7ed47c03b34fb0a9))
* smart-card sign-in with PKINIT, authentik and a Kerberos client ([#11](https://github.com/Avunu/nixos-samba-dc/issues/11)) ([c8c6c0e](https://github.com/Avunu/nixos-samba-dc/commit/c8c6c0e26e712762e0e4e295393924227381a506))

## 1.0.0 (2026-12-16)


### Features

* request ECDSA P-384 leaf keys for the DC certificate ([#3](https://github.com/Avunu/nixos-samba-dc/issues/3)) ([cac12f7](https://github.com/Avunu/nixos-samba-dc/commit/cac12f75c585f6b2d4f5babbf126b123065a778f))


### Bug Fixes

* take fork pull requests out of the workflow dispatch lookups ([#1](https://github.com/Avunu/nixos-samba-dc/issues/1)) ([910ad43](https://github.com/Avunu/nixos-samba-dc/commit/910ad433801658c3e4f52379c63e7b1cc303682e))
