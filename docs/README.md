---
title: samba-nix documentation
description: A Samba Active Directory domain controller declared as NixOS modules, with its accounts, groups, policy and certificate in your configuration.
nav_title: Overview
order: 0
tags: [samba, active-directory, nixos, overview]
updated: 2026-12-15
---

samba-nix runs a Samba Active Directory domain controller (DC) on NixOS. The domain, its TLS certificate, its password policy and its staff accounts and groups are declared in the NixOS configuration, and systemd units make the running DC match them. It is built on [devops-nix](https://github.com/Avunu/devops-nix), like [frappe-nix](https://docs.avunu.net/frappe-nix/) and [odoo-nix](https://docs.avunu.net/odoo-nix/).

> [!IMPORTANT]
> samba-nix has no release yet. The domain controller works and is tested in NixOS VMs. `nixosModules.client` and `services.samba-nix.server.authelia` are stubs: enabling either fails evaluation.

## What runs

| Unit | When | What it does |
| --- | --- | --- |
| `samba-nix-provision` | before the DC, every boot | Creates the domain the first time, then only checks that the realm and NetBIOS name have not changed. |
| `samba-dc` | always | Samba 4.25.3 with its internal DNS, bound to `hostIp` alone. Refuses to start if the certificate files are missing or do not match. |
| `samba-nix-configure` | after the DC starts | Applies the password policy, creates the staff OU, and grants the optional reset right. |
| `samba-nix-reconcile` | after configure, and when the declared accounts change | Creates and updates the declared users and groups. Never deletes. |

Nothing in the module names a node: the host supplies the address (`hostIp`), the state (`stateDir`) and the certificate, so the DC can move with its dataset.

## Pages

- [Getting started](getting-started.md): from an empty host to a running DC.
- [Users and groups](users-and-groups.md): declaring accounts, first passwords, and what the reconciler will and will not change.
- [Operations](operations.md): certificates, the password policy, the reset right, the state directory and troubleshooting.
- [Options](options.md): every `services.samba-nix.server` option.
- [Repository layout](layout.md): for work on samba-nix itself.
