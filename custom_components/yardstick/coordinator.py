"""Fetches robot state from Yardstick: installed on the local network, or
Yardstick Anywhere."""

from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import anywhere_url

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=15)

# Yardstick Anywhere's two refusals of the account itself. Both stop the poll
# and ask in Home Assistant for a new key; a command says them as written.
KEY_REFUSED = ("Yardstick Anywhere did not accept this key. Make a new one in "
               "Yardstick Anywhere, under Settings, Home Assistant.")
NOT_PREMIUM = ("Home Assistant is part of Yardstick Anywhere Premium, and this "
               "account is not on Premium now.")
MOVING_IN = ("Your history is still moving in to Yardstick Anywhere. The robot "
             "comes back here by itself when it is done.")
NOT_HTTPS = ("This Yardstick Anywhere address is not an https address, so the "
             "key is not sent to it. Remove the integration and add it again "
             "with https://portal.yardstickhome.com.")


class YardstickCoordinator(DataUpdateCoordinator[dict]):
    """Polls Yardstick's /api/ha endpoint.

    Yardstick reads the robot and exposes a small, stable JSON: this
    integration never touches the robot or the cloud directly, only Yardstick.
    Given a ``url`` and ``key`` it is Yardstick Anywhere, which is sent the key
    as a bearer token on every request; otherwise the installed Yardstick at
    ``host`` and ``port``, which takes no key.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry,
                 host: str | None = None, port: int | None = None, *,
                 url: str | None = None, key: str | None = None) -> None:
        super().__init__(
            hass, _LOGGER, name="Yardstick",
            update_interval=SCAN_INTERVAL, config_entry=entry)
        self.anywhere = bool(url)
        if self.anywhere:
            # Checked again here, not only when the entry was made: the key is
            # never sent to an address that is not https (26 Oct 2026).
            checked = anywhere_url(url)
            if checked is None:
                raise ConfigEntryError(NOT_HTTPS)
            url = checked
        # Requests carrying the key never follow a redirect.
        self._requests = {"allow_redirects": False} if self.anywhere else {}
        self.base_url = url.rstrip("/") + "/" if url else f"http://{host}:{port}/"
        self._url = f"{self.base_url}api/ha"
        self._headers = {"Authorization": f"Bearer {key}"} if self.anywhere else {}
        self._session = async_get_clientsession(hass)
        # Which saved plan "start mowing" runs, chosen with the Plan select.
        # Per robot serial; defaults to the first plan when unset.
        self.selected_plan: dict[str, str] = {}

    async def _async_update_data(self) -> dict:
        try:
            async with self._session.get(
                self._url, headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=15), **self._requests
            ) as response:
                if self.anywhere and response.status == 401:
                    raise ConfigEntryAuthFailed(KEY_REFUSED)
                if self.anywhere and response.status == 423:
                    # The account's history is moving in: for a while, and it
                    # ends by itself. Unavailable until then, never a new key.
                    raise UpdateFailed(MOVING_IN)
                if response.status == 402:
                    if self.anywhere:
                        raise ConfigEntryAuthFailed(NOT_PREMIUM)
                    # Yardstick answers the paywall when the licence has lapsed.
                    raise ConfigEntryAuthFailed(
                        "This Yardstick needs an active licence to feed Home "
                        "Assistant.")
                response.raise_for_status()
                return await response.json()
        except (ConfigEntryAuthFailed, UpdateFailed):
            raise
        except Exception as err:  # noqa: BLE001 - surface any reach problem as one
            raise UpdateFailed(f"Could not reach Yardstick: {err}") from err

    def robots(self) -> list[dict]:
        return (self.data or {}).get("robots", [])

    def robot(self, serial: str) -> dict | None:
        return next((r for r in self.robots() if r.get("serial") == serial), None)

    async def command(self, action: str, serial: str, **params) -> dict:
        """Send a control action to Yardstick, which relays it to the robot.

        Yardstick answers 402 when the licence has lapsed and 404 when the
        owner has manual control switched off; both are surfaced as a plain
        message rather than a stack trace. Yardstick Anywhere says why it
        refused in the answer itself (the key, Premium, a control it does not
        send, too many at once), and that is what is shown.
        """
        body = {"serial": serial, **params}
        try:
            async with self._session.post(
                f"{self.base_url}api/ha/control/{action}", json=body,
                headers=self._headers, timeout=aiohttp.ClientTimeout(total=20),
                **self._requests
            ) as response:
                if self.anywhere and response.status != 200:
                    raise HomeAssistantError(await _refusal(response))
                if response.status == 402:
                    raise HomeAssistantError(
                        "This Yardstick needs an active licence.")
                if response.status == 404:
                    raise HomeAssistantError(
                        "Manual control is switched off in Yardstick's settings.")
                response.raise_for_status()
                data = await response.json()
        except HomeAssistantError:
            raise
        except Exception as err:  # noqa: BLE001 - one message for any reach problem
            raise HomeAssistantError(f"Could not reach Yardstick: {err}") from err
        if not data.get("ok"):
            raise HomeAssistantError(
                data.get("error") or "Yardstick refused the command.")
        # Reflect the new state promptly rather than waiting for the next poll.
        await self.async_request_refresh()
        return data

    async def fetch_plans(self, serial: str) -> list[dict]:
        """The robot's saved plans, for the Plan select. A live read, so it is
        fetched on demand rather than on the poll; an empty list when the robot
        is asleep is normal, not an error. Yardstick Anywhere answers from the
        plans it last read, without waking the robot."""
        try:
            async with self._session.get(
                f"{self.base_url}api/ha/plans", params={"serial": serial},
                headers=self._headers, timeout=aiohttp.ClientTimeout(total=25),
                **self._requests
            ) as response:
                response.raise_for_status()
                data = await response.json()
        except Exception:  # noqa: BLE001 - a sleeping robot is not an error here
            return []
        return [p for p in data.get("plans", []) if p.get("id") is not None]


async def _refusal(response) -> str:
    """What Yardstick Anywhere said when it refused a command."""
    if response.status == 401:
        return KEY_REFUSED
    try:
        said = (await response.json()).get("error")
    except Exception:  # noqa: BLE001 - no readable answer; say the status
        said = None
    if said:
        return said
    if response.status == 423:
        return MOVING_IN
    if response.status == 402:
        return NOT_PREMIUM
    return f"Yardstick Anywhere refused the command (HTTP {response.status})."
