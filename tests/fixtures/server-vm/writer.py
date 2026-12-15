"""Writes users until the DC is killed. Used for the SIGKILL mid-write dbcheck.

Runs under the same interpreter and PYTHONPATH as checks.py.
"""

import os
import urllib.parse

from samba.auth import system_session
from samba.credentials import Credentials
from samba.param import LoadParm
from samba.samdb import SamDB

# The privileged socket only: private/ldapi is non-privileged (ldap_server.c:1493).
SOCK = "/var/lib/samba/private/ldap_priv/ldapi"

lp = LoadParm()
lp.load("/etc/samba/smb.conf")
creds = Credentials()
creds.guess(lp)
db = SamDB(
    url="ldapi://" + urllib.parse.quote(SOCK, safe=""),
    session_info=system_session(),
    credentials=creds,
    lp=lp,
)

i = 0
while True:
    db.newuser(
        f"load{i:06d}", "Load-" + os.urandom(8).hex() + "-Aa1!", setpassword=True
    )
    i += 1
