"""Diagnostics support for the Carlo Gavazzi EM24 Ethernet."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import Em24DataUpdateCoordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for an EM24 config entry."""
    coordinator: Em24DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    return {
        "config": dict(entry.data),
        "options": dict(entry.options),
        "meter": {
            "model_code": coordinator.meter_info.model_code,
            "model": coordinator.meter_info.model,
            "serial": coordinator.meter_info.serial,
            "sw_version": coordinator.meter_info.sw_version,
        },
        "values": coordinator.data,
    }
