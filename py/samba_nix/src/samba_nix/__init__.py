"""samba-nix-reconcile: makes a running Samba AD DC match the declared directory.

The declared directory is the JSON that modules/server.nix renders. The reconciler
reads the live directory over the DC's privileged ldapi socket, plans the changes that
are missing, and writes only the attributes that differ. It never deletes anything.
"""

__version__ = "0.0.0"
