"""What the application trusts about its update channel, and nothing else.

Kept apart from the code that uses it so that a key change is a one-file diff
anyone can review.

Both values are filled in by Phase 1 step 1a of ``aidocs/UPDATER_PLAN.md``:
``CHANNEL_URL`` once decision D1 (where the channel is hosted) is made, and
``PUBLIC_KEYS`` with the line ``publish_update.py --generate-key`` prints. Until
then no signature can verify, so every channel response is refused (fail
closed), and there is nowhere to ask.
"""

from __future__ import annotations

#: The one URL the application reads. It must always resolve to the newest
#: published release's ``update.json``.
CHANNEL_URL = ""

#: Ed25519 public keys, each the base64 of the 32 raw key bytes. A manifest is
#: believed if any one of them verifies it, which is what makes rotation a
#: two-release affair (SRS-044, *Key custody and rotation*).
PUBLIC_KEYS: tuple[str, ...] = ()

#: The product a manifest must name: the bundle identifier ``setup.py`` declares.
PRODUCT_ID = "com.dicomviewer.app"
