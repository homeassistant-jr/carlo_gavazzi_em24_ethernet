"""Config flow and options flow for the Carlo Gavazzi EM24 Ethernet."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
import voluptuous as vol
from pymodbus.exceptions import ModbusException

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DEFAULT_HOST,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
)
from .coordinator import read_device_info

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default=DEFAULT_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=247)
        ),
        vol.Required(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=3600)
        ),
    }
)


class CannotConnect(Exception):
    """Error to indicate we cannot connect to the EM24."""


async def _validate_connection(
    hass: HomeAssistant, host: str, port: int, unit_id: int
) -> str:
    """Verify the Modbus TCP connection and return a unique ID for the meter."""
    try:
        meter_info = await hass.async_add_executor_job(
            read_device_info, host, port, unit_id
        )
    except (ModbusException, OSError, ValueError) as err:
        _LOGGER.debug("Could not connect to EM24 at %s:%s: %s", host, port, err)
        raise CannotConnect from err

    return meter_info.serial or f"{host}:{port}:{unit_id}"


class Em24ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Carlo Gavazzi EM24 Ethernet."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                unique_id = await _validate_connection(
                    self.hass,
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    user_input[CONF_UNIT_ID],
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(
                    updates={
                        CONF_HOST: user_input[CONF_HOST],
                        CONF_PORT: user_input[CONF_PORT],
                        CONF_UNIT_ID: user_input[CONF_UNIT_ID],
                    }
                )
                return self.async_create_entry(
                    title=user_input[CONF_NAME], data=user_input
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    @staticmethod
    def async_get_options_flow(config_entry: Any) -> Em24OptionsFlow:
        """Return the options flow."""
        return Em24OptionsFlow()


class Em24OptionsFlow(OptionsFlow):
    """Handle EM24 connection and polling options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=current[CONF_HOST]): cv.string,
                vol.Required(CONF_PORT, default=current[CONF_PORT]): cv.port,
                vol.Required(CONF_UNIT_ID, default=current[CONF_UNIT_ID]): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=247)
                ),
                vol.Required(CONF_NAME, default=current[CONF_NAME]): cv.string,
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=3600)),
            }
        )

        if user_input is not None:
            try:
                await _validate_connection(
                    self.hass,
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    user_input[CONF_UNIT_ID],
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    title=user_input[CONF_NAME],
                    data={
                        CONF_HOST: user_input[CONF_HOST],
                        CONF_PORT: user_input[CONF_PORT],
                        CONF_UNIT_ID: user_input[CONF_UNIT_ID],
                        CONF_NAME: user_input[CONF_NAME],
                    },
                )
                return self.async_create_entry(
                    data={CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL]}
                )

        return self.async_show_form(
            step_id="init", data_schema=schema, errors=errors
        )
