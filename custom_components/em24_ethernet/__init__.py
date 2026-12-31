"""The Carlo Gavazzi EM24 Ethernet integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from pymodbus.exceptions import ModbusException

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import Em24DataUpdateCoordinator, read_device_info

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = ["sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up EM24 Ethernet from a config entry."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    unit_id = entry.data[CONF_UNIT_ID]
    name = entry.data[CONF_NAME]
    scan_interval = entry.options.get(
        CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )

    try:
        meter_info = await hass.async_add_executor_job(read_device_info, host, port, unit_id)
    except (ModbusException, OSError) as err:
        raise ConfigEntryNotReady(
            f"Could not connect to EM24 at {host}:{port}: {err}"
        ) from err
    _LOGGER.debug(
        "Connected to %s model=%s serial=%s firmware=%s",
        host,
        meter_info.model,
        meter_info.serial,
        meter_info.sw_version,
    )

    unique_id = entry.unique_id or meter_info.serial or f"{host}:{port}:{unit_id}"
    coordinator = Em24DataUpdateCoordinator(
        hass=hass,
        host=host,
        port=port,
        unit_id=unit_id,
        scan_interval=scan_interval,
        unique_id=unique_id,
        name=name,
        meter_info=meter_info,
    )
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    entry.async_on_unload(coordinator.async_shutdown)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
