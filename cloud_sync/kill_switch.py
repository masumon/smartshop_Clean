"""Sync kill switch (Step 8).

One switch stops all sync traffic immediately, in two layers:

* Database flag in ``sync_control`` (key ``sync_kill_switch``) — the
  owner flips it from the POS; it survives restarts.
* Environment override ``SYNC_KILL_SWITCH=1`` — an operator can stop
  sync without touching the database.

When the switch is on, the sync engine returns ``sync_disabled`` without
touching the network, and enqueueing methods refuse new work. The local
POS keeps working offline either way.
"""

import os

from cloud_sync import outbox

CONTROL_KEY = "sync_kill_switch"
ENV_VAR = "SYNC_KILL_SWITCH"


def set_kill_switch(conn, on: bool):
    """Turn the sync kill switch on (True) or off (False)."""
    outbox.set_control(conn, CONTROL_KEY, "1" if on else "0")


def is_kill_switch_on(conn=None):
    """True when sync is disabled by env override or the database flag.

    ``conn`` may be None: the env override alone is enough to stop sync.
    """
    if os.environ.get(ENV_VAR, "").strip() == "1":
        return True
    if conn is None:
        return False
    return outbox.get_control(conn, CONTROL_KEY, "0") == "1"
