"""Constants for the Yardstick integration."""

DOMAIN = "yardstick"
DEFAULT_PORT = 8477
MANUFACTURER = "Yardstick"

# Two ways in: a Yardstick installed on the home network (host and port, no
# key), or Yardstick Anywhere (its address and the key made in its Settings).
# An entry made before Anywhere existed has only host and port, and is the
# installed kind.
CONF_MODE = "mode"
CONF_URL = "url"
CONF_KEY = "key"
MODE_INSTALLED = "installed"
MODE_ANYWHERE = "anywhere"
DEFAULT_ANYWHERE_URL = "https://portal.yardstickhome.com"


def is_anywhere(data) -> bool:
    """Whether a config entry's data is a Yardstick Anywhere one."""
    return (data or {}).get(CONF_MODE) == MODE_ANYWHERE


def anywhere_url(url) -> str | None:
    """The Yardstick Anywhere address to send the key to, or None when it is
    not safe to (26 Oct 2026): https only, a host and nothing else (no user
    or password in it, no query). The key controls the account's robots, so it
    is never sent over plain http, not even once to be redirected."""
    from urllib.parse import urlsplit

    text = str(url or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
        parts.port                                  # noqa: B018 - raises on a bad port
    except ValueError:
        return None
    if (parts.scheme.lower() != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment):
        return None
    return text
