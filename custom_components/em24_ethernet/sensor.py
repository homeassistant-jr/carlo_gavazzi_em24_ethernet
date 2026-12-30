"""Sensor platform for the Carlo Gavazzi EM24 Ethernet."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SENSOR_DESCRIPTIONS, Em24SensorEntityDescription
from .coordinator import Em24DataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EM24 sensors based on a config entry."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        Em24Sensor(coordinator, description) for description in SENSOR_DESCRIPTIONS
    )


class Em24Sensor(CoordinatorEntity[Em24DataUpdateCoordinator], SensorEntity):
    """Representation of a single EM24 measurement."""

    entity_description: Em24SensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: Em24DataUpdateCoordinator,
        description: Em24SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.unique_id)},
            name=coordinator.device_name,
            manufacturer="Carlo Gavazzi",
            model=coordinator.meter_info.model,
            serial_number=coordinator.meter_info.serial,
            sw_version=coordinator.meter_info.sw_version,
            configuration_url=f"http://{coordinator.host}",
        )

    @property
    def native_value(self) -> float | None:
        """Return the current value of the sensor."""
        data = self.coordinator.data or {}
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(data)
        return data.get(self.entity_description.key)
