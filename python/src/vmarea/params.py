"""Request shapes written by hand, where the generated types are too narrow for a value read from the API."""
from __future__ import annotations

from typing import TypedDict


class StartNow(TypedDict):
    """Consent to start a paid service at once: the person ordering agrees that the service starts now and that they pay for the days used
    if they cancel within 14 days. `wordingVersion` names the text the person agreed to."""

    wordingVersion: str
