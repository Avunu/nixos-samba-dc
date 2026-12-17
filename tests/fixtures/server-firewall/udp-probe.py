"""Sends one Kerberos AS-REQ over UDP to a KDC, and reports any reply.

Usage: udp-probe.py ADDRESS PORT

The exit status is 0 when the KDC answers, 1 when no datagram arrives within
three seconds, and 2 when the port refuses (an ICMP port unreachable). The
request is well formed on purpose: the Samba KDC sends no reply to a datagram
it cannot decode, so a junk probe could not tell an open port from a dropped
one. The request names administrator, which exists, and carries no
pre-authentication, so the KDC answers with KRB_ERROR PREAUTH_REQUIRED
(RFC 4120, 5.9.1).
"""

import random
import socket
import sys


def length(count):
    if count < 0x80:
        return bytes([count])
    body = count.to_bytes((count.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def tlv(tag, body):
    return bytes([tag]) + length(len(body)) + body


def seq(*items):
    return tlv(0x30, b"".join(items))


def ctx(number, body):
    return tlv(0xA0 | number, body)


def integer(value):
    return tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big", signed=True))


def general_string(text):
    return tlv(0x1B, text.encode("ascii"))


def principal(name_type, parts):
    names = seq(*(general_string(part) for part in parts))
    return seq(ctx(0, integer(name_type)), ctx(1, names))


def as_req(realm, nonce):
    body = seq(
        ctx(0, tlv(0x03, b"\x00\x40\x00\x00\x00")),  # kdc-options: forwardable
        ctx(1, principal(1, ["administrator"])),  # cname, KRB_NT_PRINCIPAL
        ctx(2, general_string(realm)),
        ctx(3, principal(2, ["krbtgt", realm])),  # sname, KRB_NT_SRV_INST
        ctx(5, tlv(0x18, b"20371231235959Z")),  # till
        ctx(7, integer(nonce)),
        ctx(8, seq(integer(18), integer(17))),  # etype: aes256, aes128
    )
    # AS-REQ is [APPLICATION 10]: pvno 5, msg-type 10, req-body.
    return tlv(0x6A, seq(ctx(1, integer(5)), ctx(2, integer(10)), ctx(4, body)))


def main():
    host, port = sys.argv[1], int(sys.argv[2])
    request = as_req("AD.EXAMPLE.COM", random.getrandbits(31))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect((host, port))
        try:
            sock.send(request)
            reply = sock.recv(65535)
        except ConnectionRefusedError:
            print(f"UDP {host}:{port}: refused (ICMP port unreachable)")
            return 2
        except TimeoutError:
            print(f"UDP {host}:{port}: no answer within 3 s")
            return 1
    print(
        f"UDP {host}:{port}: answered, {len(reply)} bytes, first byte 0x{reply[0]:02x}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
