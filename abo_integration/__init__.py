"""ABO connection layer (Step 9) — TEST mode, ready to activate.

What this is: a push-only layer that sends precomputed dashboard
SUMMARIES from the shop POS to a separate ABO-side summary endpoint.
What it never does: touch ABO's main database/site/settings, poll
ABO, send raw rows/personal data/images, or fake success when not
configured (it reports ``connection_pending`` and keeps work queued).

Safety summary: separate queue tables (``abo_outbox``/``abo_control``),
deterministic idempotency/dedup, supersede-on-correction, delta-only
batched pushes (one HTTP call per batch), rate limit + daily volume
cap with auto-stop, kill switch (own flag + env + Step 8 master sync
switch), rollback (cancel queued / retraction for sent), and a
three-part live gate (mode=live + https URL + token + owner approval)
so test mode can never reach the real ABO network.

Activation (owner, later, separate approval): see
``AboSyncEngine.activation_checklist()``.
"""

from abo_integration.builder import (build_summaries,
                                     enqueue_day_summaries,
                                     push_once_manual)
from abo_integration.client import AboClient
from abo_integration.config import AboConfig
from abo_integration.engine import AboSyncEngine
from abo_integration.summaries import SUMMARY_SCHEMAS, build_summary

__all__ = ["AboClient", "AboConfig", "AboSyncEngine",
           "SUMMARY_SCHEMAS", "build_summary", "build_summaries",
           "enqueue_day_summaries", "push_once_manual"]
