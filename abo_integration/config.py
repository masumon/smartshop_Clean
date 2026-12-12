"""ABO connection configuration (Step 9, TEST mode by default).

Safety rules enforced here:

* Default mode is ``test`` and the layer is disabled until configured.
  Without a base URL + token every push honestly reports
  ``connection_pending`` — never a fake success.
* ``live`` mode needs THREE explicit owner-set values, so no single
  stray env var can point the POS at the real ABO site:
  ``ABO_SYNC_MODE=live``, ``ABO_SYNC_BASE_URL`` (https) and
  ``ABO_SYNC_LIVE_APPROVED=1`` (owner approval after test proof),
  plus ``ABO_SYNC_TOKEN``.
* The token is never logged and never appears in ``repr``/status dicts.
* Volume guards (batch size, batch bytes, minimum push interval,
  daily byte cap) have conservative defaults so ABO can never be
  flooded; the engine auto-stops when a cap is hit.
"""

import os
from urllib.parse import urlparse

MODE_TEST = "test"
MODE_LIVE = "live"

ENV_PREFIX = "ABO_SYNC_"

DEFAULT_MAX_BATCH_ITEMS = 20
DEFAULT_MAX_BATCH_BYTES = 64 * 1024          # summaries are tiny
DEFAULT_MIN_PUSH_INTERVAL_SECONDS = 300      # at most one push / 5 min
DEFAULT_DAILY_BYTE_CAP = 1024 * 1024         # 1 MiB/day hard ceiling
DEFAULT_TIMEOUT_SECONDS = 10

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _int_env(env, name, default):
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


class AboConfig:
    """Configuration for the ABO summary-push layer.

    Construct directly (tests) or via :meth:`from_env`. ``token`` is a
    secret: it is only ever sent as an Authorization header to the
    configured endpoint and is masked everywhere else.
    """

    def __init__(self, mode=MODE_TEST, base_url="", token="",
                 live_approved=False,
                 max_batch_items=DEFAULT_MAX_BATCH_ITEMS,
                 max_batch_bytes=DEFAULT_MAX_BATCH_BYTES,
                 min_push_interval_seconds=DEFAULT_MIN_PUSH_INTERVAL_SECONDS,
                 daily_byte_cap=DEFAULT_DAILY_BYTE_CAP,
                 timeout=DEFAULT_TIMEOUT_SECONDS):
        self.mode = mode if mode in (MODE_TEST, MODE_LIVE) else MODE_TEST
        self.base_url = (base_url or "").strip().rstrip("/")
        self.token = token or ""
        self.live_approved = bool(live_approved)
        self.max_batch_items = max(1, int(max_batch_items))
        self.max_batch_bytes = max(1024, int(max_batch_bytes))
        self.min_push_interval_seconds = max(0, int(min_push_interval_seconds))
        self.daily_byte_cap = max(1024, int(daily_byte_cap))
        self.timeout = timeout

    def __repr__(self):  # token deliberately masked
        return ("AboConfig(mode=%r, base_url=%r, token=%s, "
                "live_approved=%r)" % (
                    self.mode, self.base_url,
                    "'***'" if self.token else "''", self.live_approved))

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(
            mode=(env.get(ENV_PREFIX + "MODE") or MODE_TEST).strip().lower(),
            base_url=env.get(ENV_PREFIX + "BASE_URL") or "",
            token=env.get(ENV_PREFIX + "TOKEN") or "",
            live_approved=(env.get(ENV_PREFIX + "LIVE_APPROVED") or ""
                           ).strip() == "1",
            max_batch_items=_int_env(env, ENV_PREFIX + "MAX_BATCH_ITEMS",
                                     DEFAULT_MAX_BATCH_ITEMS),
            max_batch_bytes=_int_env(env, ENV_PREFIX + "MAX_BATCH_BYTES",
                                     DEFAULT_MAX_BATCH_BYTES),
            min_push_interval_seconds=_int_env(
                env, ENV_PREFIX + "MIN_PUSH_INTERVAL_SECONDS",
                DEFAULT_MIN_PUSH_INTERVAL_SECONDS),
            daily_byte_cap=_int_env(env, ENV_PREFIX + "DAILY_BYTE_CAP",
                                    DEFAULT_DAILY_BYTE_CAP),
        )

    # -- readiness ---------------------------------------------------------
    def url_problem(self):
        """None when base_url is usable, else a human-readable problem."""
        if not self.base_url:
            return "ABO_SYNC_BASE_URL is not configured"
        parsed = urlparse(self.base_url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            return "ABO_SYNC_BASE_URL is not a valid URL"
        if parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
            return "ABO_SYNC_BASE_URL must use https (http only for localhost test)"
        if parsed.username or parsed.password:
            return "ABO_SYNC_BASE_URL must not embed credentials"
        return None

    def missing_for_live(self):
        """What still blocks live activation (empty list == ready)."""
        missing = []
        if self.mode != MODE_LIVE:
            missing.append("ABO_SYNC_MODE is not 'live' (currently test mode)")
        problem = self.url_problem()
        if problem:
            missing.append(problem)
        if not self.token:
            missing.append("ABO_SYNC_TOKEN is not configured")
        if not self.live_approved:
            missing.append("owner live approval missing "
                           "(ABO_SYNC_LIVE_APPROVED=1 after test proof)")
        return missing

    @property
    def is_live_ready(self):
        return not self.missing_for_live()

    @property
    def is_configured(self):
        """Enough config to attempt a push in the current mode.

        Test mode only needs a (local/https) URL + token to exercise a
        fake/test endpoint; live mode needs the full approval gate.
        """
        if self.mode == MODE_LIVE:
            return self.is_live_ready
        return self.url_problem() is None and bool(self.token)

    def status_dict(self):
        """Safe-to-show status: never contains the token value."""
        return {
            "mode": self.mode,
            "base_url_configured": bool(self.base_url),
            "token_configured": bool(self.token),
            "live_approved": self.live_approved,
            "live_ready": self.is_live_ready,
            "missing_for_live": self.missing_for_live(),
            "limits": {
                "max_batch_items": self.max_batch_items,
                "max_batch_bytes": self.max_batch_bytes,
                "min_push_interval_seconds": self.min_push_interval_seconds,
                "daily_byte_cap": self.daily_byte_cap,
            },
        }
