"""Config flow: add Yardstick by hand, accept it when it is auto-discovered, or
connect Yardstick Anywhere with the key made in its Settings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_KEY,
    CONF_MODE,
    CONF_URL,
    DEFAULT_ANYWHERE_URL,
    DEFAULT_PORT,
    DOMAIN,
    MODE_ANYWHERE,
    anywhere_url,
    is_anywhere,
)


class _LicenceRequired(Exception):
    """Yardstick answered the paywall — the licence has lapsed."""


class _KeyRefused(Exception):
    """Yardstick Anywhere did not accept the key."""


async def _validate(hass, host: str, port: int) -> dict:
    session = async_get_clientsession(hass)
    async with session.get(
        f"http://{host}:{port}/api/ha", timeout=aiohttp.ClientTimeout(total=10)
    ) as response:
        if response.status == 402:
            raise _LicenceRequired
        response.raise_for_status()
        return await response.json()


async def _validate_anywhere(hass, url: str, key: str) -> dict:
    """Yardstick Anywhere's /api/ha with the key: 401 is a key it does not
    know, 402 an account that is not on Premium. Only to an https address
    (anywhere_url), and never followed through a redirect: the key goes to
    the address the owner entered or nowhere."""
    if anywhere_url(url) is None:
        raise ValueError("not an https address")
    session = async_get_clientsession(hass)
    async with session.get(
        f"{url}/api/ha", headers={"Authorization": f"Bearer {key}"},
        timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False
    ) as response:
        if 300 <= response.status < 400:
            raise ValueError("redirected")
        if response.status == 401:
            raise _KeyRefused
        if response.status == 402:
            raise _LicenceRequired
        response.raise_for_status()
        return await response.json()


def _anywhere_schema(url: str = DEFAULT_ANYWHERE_URL) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_URL, default=url): str,
        vol.Required(CONF_KEY): str,
    })


class YardstickConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Yardstick install, or Yardstick Anywhere."""

    VERSION = 1

    def __init__(self) -> None:
        self._host: str | None = None
        self._port: int = DEFAULT_PORT

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="user", menu_options=["installed", "anywhere"])

    async def async_step_installed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            port = user_input[CONF_PORT]
            try:
                await _validate(self.hass, host, port)
            except _LicenceRequired:
                errors["base"] = "licence"
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Yardstick",
                    data={CONF_HOST: host, CONF_PORT: port})
        return self.async_show_form(
            step_id="installed",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
            }),
            errors=errors,
        )

    async def _check_anywhere(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[str, str, str] | None:
        """The address, key and account Yardstick Anywhere answered for, or
        None with the reason in ``errors``."""
        url = anywhere_url(user_input[CONF_URL])
        key = user_input[CONF_KEY].strip()
        if url is None:
            # Refused before anything is sent: the key never travels in clear.
            errors["base"] = "https_required"
            return None
        try:
            data = await _validate_anywhere(self.hass, url, key)
        except _KeyRefused:
            errors["base"] = "invalid_key"
        except _LicenceRequired:
            errors["base"] = "premium"
        except (aiohttp.ClientError, TimeoutError, ValueError):
            errors["base"] = "cannot_connect_anywhere"
        else:
            account = (data.get("yardstick") or {}).get("account") if isinstance(data, dict) else None
            if account:
                return url, key, str(account)
            errors["base"] = "cannot_connect_anywhere"
        return None

    async def async_step_anywhere(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            found = await self._check_anywhere(user_input, errors)
            if found:
                url, key, account = found
                # One entry per Yardstick Anywhere account, whatever key it
                # holds: the account id is the server's, and stays with the
                # account when the key is replaced.
                await self.async_set_unique_id(f"anywhere:{account}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Yardstick Anywhere",
                    data={CONF_MODE: MODE_ANYWHERE, CONF_URL: url, CONF_KEY: key})
        return self.async_show_form(
            step_id="anywhere",
            data_schema=_anywhere_schema(
                (user_input or {}).get(CONF_URL, DEFAULT_ANYWHERE_URL)),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Yardstick Anywhere refused the key (replaced or turned off) or the
        account left Premium. An installed Yardstick asks for a license, not a
        key, so there is nothing to enter here."""
        if not is_anywhere(entry_data):
            return self.async_abort(reason="license")
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            found = await self._check_anywhere(
                {CONF_URL: entry.data[CONF_URL], **user_input}, errors)
            if found:
                url, key, account = found
                await self.async_set_unique_id(f"anywhere:{account}")
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_KEY: key})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_KEY): str}),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        host = discovery_info.host
        port = discovery_info.port or DEFAULT_PORT
        await self.async_set_unique_id(f"{host}:{port}")
        self._abort_if_unique_id_configured(
            updates={CONF_HOST: host, CONF_PORT: port})
        self._host = host
        self._port = port
        self.context["title_placeholders"] = {"host": host}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await _validate(self.hass, self._host, self._port)
            except _LicenceRequired:
                errors["base"] = "licence"
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title="Yardstick",
                    data={CONF_HOST: self._host, CONF_PORT: self._port})
        return self.async_show_form(
            step_id="zeroconf_confirm",
            errors=errors,
            description_placeholders={"host": self._host or ""},
        )
