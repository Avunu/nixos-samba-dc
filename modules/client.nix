# The client module: Kerberos with a smart card, for a host whose users sign in to the DC's realm
# with a PIV card (a YubiKey, for example) and to web services over SPNEGO.
#
#   card (PIV) -> pcscd (PC/SC) -> PKCS#11 module (OpenSC) -> MIT kinit (PKINIT) -> the DC's KDC
#   Kerberos ticket -> browser (Negotiate) -> authentik (services.samba-dc.server.authentik)
#
# It writes /etc/krb5.conf (security.krb5) with the realm, its KDCs, the PKINIT trust anchor and
# the card as the default PKINIT identity, so `kinit <login>` asks for the card's PIN. It runs
# pcscd, and it tells Firefox and Chromium which hosts may receive a ticket.
#
# Not built: the domain join, SSSD, and PAM sign-in with the card. A user here is not looked up
# in the directory, and the desktop sign-in does not use the card.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.services.samba-dc.client;
  realm = lib.toUpper cfg.realm;
  hosts = cfg.browser.negotiateHosts;
in
{
  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = !cfg.smartCard.enable || cfg.smartCard.caFile != null;
        message = "services.samba-dc.client.smartCard.enable needs smartCard.caFile, the CA that signs the DC's KDC certificate";
      }
    ];

    environment.systemPackages = lib.optional cfg.smartCard.enable pkgs.opensc;

    programs = lib.mkIf (hosts != [ ]) {
      # The policies take effect where the browser is enabled; this module enables neither.
      chromium.extraOpts.AuthServerAllowlist = lib.concatStringsSep "," hosts;
      firefox.policies.Authentication.SPNEGO = hosts;
    };

    security.krb5 = {
      enable = true;
      settings = {
        # Each host that gets a ticket belongs to the realm, so no DNS guess decides it.
        domain_realm = lib.genAttrs hosts (_: realm);
        libdefaults = {
          default_realm = realm;
          dns_canonicalize_hostname = false;
          dns_lookup_kdc = cfg.kdcs == [ ];
          dns_lookup_realm = false;
          rdns = false;
        }
        // lib.optionalAttrs cfg.smartCard.enable {
          # The card is the identity `kinit` tries, and PKINIT (16) is tried before a password.
          pkinit_identities = "PKCS11:module_name=${cfg.smartCard.pkcs11Module}";
          preferred_preauth_types = "16";
        };
        realms.${realm} =
          lib.optionalAttrs (cfg.kdcs != [ ]) { kdc = cfg.kdcs; }
          // lib.optionalAttrs cfg.smartCard.enable {
            pkinit_anchors = "FILE:${cfg.smartCard.caFile}";
          };
      };
    };

    services.pcscd.enable = lib.mkIf cfg.smartCard.enable true;
  };

  options.services.samba-dc.client = {
    browser.negotiateHosts = lib.mkOption {
      default = [ ];
      description = "Hosts a browser may send a Kerberos ticket to (SPNEGO), such as authentik's services.samba-dc.server.authentik.hostName. Each is also mapped to the realm in krb5.conf. Written to Firefox's and Chromium's policies, which apply where programs.firefox or programs.chromium is enabled.";
      example = [ "auth.example.com" ];
      type = lib.types.listOf (lib.types.strMatching "[a-z0-9.-]+");
    };
    enable = lib.mkOption {
      default = false;
      description = "Configure Kerberos for the DC's realm on this host, with a smart card when smartCard.enable is on.";
      type = lib.types.bool;
    };
    kdcs = lib.mkOption {
      default = [ ];
      description = "The KDCs of the realm, as host names or addresses. Empty: they are found in DNS (the DC's SRV records), which the host must then resolve against.";
      example = [ "198.51.100.10" ];
      type = lib.types.listOf lib.types.str;
    };
    realm = lib.mkOption {
      description = "The Kerberos realm: the server's domain.realm, such as AD.EXAMPLE.COM.";
      example = "AD.EXAMPLE.COM";
      type = lib.types.strMatching "[A-Za-z0-9-]+(\\.[A-Za-z0-9-]+)+";
    };
    smartCard = {
      caFile = lib.mkOption {
        default = null;
        description = "The PEM CA certificate that signs the DC's KDC certificate (the server's pkinit.kdcCertificate). It holds no secret, so it may be a store path.";
        type = lib.types.nullOr (lib.types.either lib.types.path lib.types.str);
      };
      enable = lib.mkOption {
        default = false;
        description = "Sign in to the realm with a smart card: pcscd runs, and kinit uses the card's certificate over PKINIT and asks for its PIN.";
        type = lib.types.bool;
      };
      pkcs11Module = lib.mkOption {
        default = "${pkgs.opensc}/lib/opensc-pkcs11.so";
        defaultText = lib.literalExpression ''"''${pkgs.opensc}/lib/opensc-pkcs11.so"'';
        description = "The PKCS#11 module that reads the card. OpenSC's reads a YubiKey's PIV application; Yubico's libykcs11 is the alternative.";
        type = lib.types.str;
      };
    };
  };
}
