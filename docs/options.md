---
title: Options
description: Every services.samba-nix.server option, with its default.
order: 4
tags: [reference, options]
updated: 2026-12-15
---

All options are under `services.samba-nix.server`. Options marked "fixed at provision" are read only when the domain is first created.

## Domain and host

| Option | Default | Description |
| --- | --- | --- |
| `enable` | `false` | Run the domain controller on this host. |
| `domain.realm` | required | The Kerberos realm, such as `AD.EXAMPLE.COM`. The base DN is derived from it. Fixed at provision. |
| `domain.netbiosName` | required | The NetBIOS domain name, such as `EXAMPLE`. Fixed at provision. |
| `domain.functionLevel` | `"2016"` | The domain functional level. Fixed at provision. |
| `domain.baseSchema` | `"2019"` | The AD base schema. Fixed at provision. |
| `domain.usersOu` | `"OU=Staff,<base DN>"` | Where users are created. Must lie under the base DN. |
| `hostIp` | required | The DC's address. Samba binds to it alone; the host must already have it. |
| `hostName` | `"dc1"` | The DC's host name, so its DNS name is `dc1.<realm in lower case>`. |
| `adminPasswordFile` | required | A file, outside the Nix store, holding the `Administrator` password. Read at provision. |
| `stateDir` | `"/var/lib/samba"` | Where the DC keeps its database, sysvol and TLS files. |
| `dns.backend` | `"SAMBA_INTERNAL"` | Samba's internal DNS server, the only backend offered. |
| `package` | Samba 4.25.3 | The Samba build, with the DC and LDAP features. |

## TLS

| Option | Default | Description |
| --- | --- | --- |
| `tls.acme.enable` | `false` | Issue and renew the certificate with Let's Encrypt. When off, the files in `<stateDir>/private/tls/` are yours to provide. |
| `tls.acme.acceptTerms` | `false` | Accept the Let's Encrypt subscriber agreement. Required with `enable`. |
| `tls.acme.domain` | `null` | The name on the certificate, such as `dc1.ad.example.com`. Required with `enable`. |
| `tls.acme.credentialFiles` | `{ }` | The Cloudflare token files: `CF_DNS_API_TOKEN_FILE` and `CF_ZONE_API_TOKEN_FILE`. |
| `tls.acme.dnsResolver` | `"1.1.1.1:53"` | The resolver used for the DNS-01 checks. |
| `tls.acme.profile` | `"tlsserver"` | The Let's Encrypt profile; `tlsserver` issues 45-day certificates. |
| `tls.acme.server` | `null` | The ACME directory URL. `null` is production Let's Encrypt. |

## Password policy

| Option | Default | Description |
| --- | --- | --- |
| `passwordPolicy.minLength` | `12` | The minimum password length. |
| `passwordPolicy.complexity` | `false` | AD's complexity rules. Off allows passphrases. |
| `passwordPolicy.lockoutThreshold` | `10` | Failed attempts before an account locks. |
| `passwordPolicy.lockoutDuration` | `15` | Minutes an account stays locked. |
| `passwordPolicy.maxAgeDays` | `0` | Days before a password expires; `0` is never. |

## Reset right

| Option | Default | Description |
| --- | --- | --- |
| `resetRight.scopeDn` | `null` | The OU whose users the bind account may reset. Must lie strictly under the base DN. `null` grants nothing. |
| `resetRight.bindAccount` | `"svc-authelia"` | The bind account that holds the right. |
| `resetRight.bindPasswordFile` | `null` | A file holding the bind account's password. Required when `scopeDn` is set. |

## Reconciler

| Option | Default | Description |
| --- | --- | --- |
| `reconcile.enable` | `true` | Run `samba-nix-reconcile` after the DC starts. |
| `reconcile.dryRun` | `false` | Log the pending changes and write nothing. |
| `reconcile.package` | built from `package` | The reconciler. |

## Users

`users.<login>`, one per account:

| Option | Default | Description |
| --- | --- | --- |
| `mail` | required | The address for the first sign-in and for resets. |
| `uidNumber` | required | The POSIX user id, 10000 or more, unique. |
| `gidNumber` | required | The POSIX primary group id, 10000 or more. |
| `groups` | `[ ]` | Declared groups the user belongs to. |
| `displayName` | the login | The display name, also written to `gecos`. |
| `loginShell` | `"/bin/bash"` | The POSIX login shell. |
| `unixHome` | `"/home/<login>"` | The POSIX home directory. |
| `disabled` | `false` | Disable the account. |

## Groups

`groups.<name>`, one per group:

| Option | Default | Description |
| --- | --- | --- |
| `gidNumber` | required | The POSIX group id, 10000 or more, unique among groups. |
| `members` | `[ ]` | Declared users in the group. |
| `description` | the name | The group's description. |

## Not built yet

| Option | Status |
| --- | --- |
| `authelia.enable` | A stub. Enabling it fails evaluation. |
| `services.samba-nix.client.enable` (`nixosModules.client`) | A stub. Enabling it fails evaluation. |
