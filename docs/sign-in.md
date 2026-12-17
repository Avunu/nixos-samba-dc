---
title: Smart cards and web sign-in
description: Sign users in with a YubiKey or other PIV card, on their machines over Kerberos and on the web through authentik, with no password.
order: 3
tags: [pkinit, smart-card, yubikey, authentik, kerberos, spnego, passkeys]
updated: 2026-12-16
---

With smart cards, a user's credential is a certificate on a PIV card such as a YubiKey, unlocked by its PIN. The account has no password. Three pieces carry that credential to everything the user signs in to:

| Piece | Module | What it does |
| --- | --- | --- |
| PKINIT on the DC | `nixosModules.server`, `pkinit` | The KDC issues a Kerberos ticket to whoever proves they hold a declared certificate. |
| The client | `nixosModules.client` | `kinit <login>` reads the card over PC/SC and PKCS#11 and asks for its PIN. Browsers may send the ticket to authentik. |
| authentik | `nixosModules.authentik` with authentik-nix | Web sign-in: the browser's Kerberos ticket (SPNEGO), or a passkey on the same YubiKey for devices that have no ticket. |

```text
card PIN → pcscd (PC/SC) → OpenSC (PKCS#11) → kinit (PKINIT) → Kerberos ticket
                                                        ↓
                                    browser (Negotiate) → authentik → your web apps
phone or other device → passkey (the card's FIDO2 application) → authentik
```

PIV, used for the certificate, and FIDO2, used for the passkey, are separate applications on a YubiKey, with separate credentials. Enrol both.

## 1. PKINIT on the DC

Turn on `pkinit` and give every declared user a `certificateFile`. [Getting started](getting-started.md#7-sign-in-with-smart-cards-optional) covers the CA, the KDC certificate and the checks the DC runs before it starts.

## 2. authentik on the DC's host

authentik runs on the same host as the DC, from [authentik-nix](https://github.com/nix-community/authentik-nix). nixos-samba-dc does not run authentik. It prepares the DC and writes a blueprint that authentik applies:

```nix
# flake inputs
authentik-nix.url = "github:nix-community/authentik-nix";

imports = [
  inputs.nixos-samba-dc.nixosModules.server
  inputs.nixos-samba-dc.nixosModules.authentik
  inputs.authentik-nix.nixosModules.default
];

services.samba-dc.server.authentik = {
  enable = true;
  hostName = "auth.example.com"; # the name in the browser's address bar
  bindPasswordFile = config.age.secrets.authentik-ldap-bind.path;
};

services.authentik = {
  enable = true;
  environmentFile = config.age.secrets.authentik-env.path; # AUTHENTIK_SECRET_KEY=...
  nginx = {
    enable = true;
    enableACME = true;
    host = "auth.example.com";
  };
};
```

On every start, `samba-dc-configure`:

- creates `svc-authentik`, a bind account for authentik's LDAP source. It is created with the password in `bindPasswordFile` and can read the directory and nothing more;
- creates `svc-authentik-http`, which holds the service principal `HTTP/auth.example.com`. It has AES keys only, and a random password that nobody keeps;
- exports that principal's keys to a keytab under `<stateDir>/private/authentik/`, mode 0600, owned by root.

systemd hands the keytab and the bind password to authentik's units through `LoadCredential`. Neither goes into the Nix store.

The blueprint, `nixos-samba-dc - Samba AD sign-in`, sets up:

- **An LDAP source** (`samba-dc-ldap`) that syncs the declared users (in `usersOu`, with a `uidNumber`) and groups (with a `gidNumber`) every two hours, and when the source is saved. A disabled account becomes an inactive user. No password is synced, and the Administrator is not synced.
- **A Kerberos source** (`samba-dc-kerberos`) for SPNEGO only. A principal such as `alice@AD.EXAMPLE.COM` signs in as the synced user `alice`. A principal with no such user is refused, because the source has no enrollment flow.
- **A sign-in flow** (`samba-dc-authentication`), made the default brand's flow. It offers the Kerberos button, a passkey (offered by the browser), and a password for local authentik accounts such as `akadmin`. A passkey with user verification is a complete sign-in.
- **A passkey setup flow** (`samba-dc-passkey-setup`): it requires a discoverable credential with user verification. Users find it under MFA devices in their settings.

A user's first sign-in is over Kerberos from a domain machine. They then add a passkey, and use it on devices that have no ticket.

Changes made to these objects in authentik's admin interface are overwritten when the blueprint is next applied. Set `services.samba-dc.authentik.setDefaultFlow = false` to keep your own brand flow.

### The LDAPS connection

authentik's LDAP source connects to `ldaps://<hostIp>`. By default it does not check the DC's certificate. The connection never leaves this host's own address, but it is unauthenticated. To check the certificate, set `services.samba-dc.authentik.ldap.caFile` to the CA that signs it, and `ldap.uri` to a DNS name the certificate carries. The check does not match IP addresses, and the module refuses an address with `caFile` set:

```nix
services.samba-dc.authentik.ldap = {
  uri = "ldaps://dc1.ad.example.com"; # must resolve to hostIp on this host
  caFile = "/etc/ssl/dc-ca.pem";
};
```

### Rotating the keytab

The keytab is rewritten on every start of `samba-dc-configure`. Its keys change only if `svc-authentik-http`'s password changes, for example after `samba-tool user setpassword svc-authentik-http --random-password`. After that, restart `samba-dc-configure` and then `authentik`.

## 3. The client

On each machine whose users sign in with a card:

```nix
imports = [ inputs.nixos-samba-dc.nixosModules.client ];

services.samba-dc.client = {
  enable = true;
  realm = "AD.EXAMPLE.COM";
  kdcs = [ "dc1.ad.example.com" ]; # or [ ] to find them in DNS
  smartCard = {
    enable = true;
    caFile = ./pki/root.pem; # the CA that signs the KDC's certificate; public
  };
  browser.negotiateHosts = [ "auth.example.com" ];
};
programs.firefox.enable = true; # the policy applies where the browser is enabled
```

This writes `/etc/krb5.conf` with the card as the default PKINIT identity. It also runs `pcscd` and installs OpenSC, whose PKCS#11 module reads a YubiKey's PIV application. To use Yubico's own module, set `smartCard.pkcs11Module` to the `libykcs11.so` path from `yubico-piv-tool`. Then:

```sh
kinit alice        # asks for the card's PIN
klist              # krbtgt/AD.EXAMPLE.COM@AD.EXAMPLE.COM
```

Firefox and Chromium then send the ticket to `auth.example.com`, and the Kerberos button signs the user in with no prompt.

## Tested

- `server-authentik` (VM): the DC exports the keytab with AES keys only, and authentik applies the blueprint. The LDAP source syncs a user, a disabled user (inactive) and a group, and not the Administrator. A user with a ticket from its certificate signs in over SPNEGO. With no ticket the answer is 401, and a principal with no authentik user gets no session.
- `client-smartcard` (VM): with SoftHSM standing in for the card, `kinit testuser` with the PIN alone gives a ticket, and a wrong PIN gives none. `/etc/krb5.conf` and Chromium's policy say what they should.
- `authentik-assertions` (evaluation): the module's rules and its unit wiring.

## Not tested, and not built

- Not tested: a passkey sign-in, which needs a browser and an authenticator; a physical card and `pcscd`; a real browser's Negotiate.
- Not built: joining the client to the domain, SSSD, and signing in to the desktop with the card. The client module covers Kerberos and the browser only, and a user must already exist on the machine.
- authentik's Kerberos source is marked preview upstream. The blueprint is written for the authentik version authentik-nix pins (2026.8 when this was written).
