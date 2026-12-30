"""Constants and register definitions for the Carlo Gavazzi EM24 Ethernet meter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from homeassistant.components.sensor import SensorDeviceClass, SensorEntityDescription, SensorStateClass
from homeassistant.const import (
    CONF_SCAN_INTERVAL,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactiveEnergy,
    UnitOfReactivePower,
    UnitOfTime,
)

DOMAIN = "em24_ethernet"

DEFAULT_HOST = "192.168.1.100"
DEFAULT_PORT = 502
DEFAULT_UNIT_ID = 1
DEFAULT_NAME = "EM24 Grid Meter"
DEFAULT_SCAN_INTERVAL = 1
CONF_UNIT_ID = "unit_id"

# Modbus input registers (0-based physical address, function code 04).
# 32-bit values use CDAB word order: low word first, high word second.
# Scaled engineering value = raw * scale.
MEASUREMENT_START = 0
MEASUREMENT_COUNT = 92  # 0x0000 - 0x005B covers all measurement registers

MODEL_REGISTER = 11  # 0x000B, read exactly 1 word
MODEL_NAMES: dict[int, str] = {
    1648: "EM24DINAV23XE1X",
    1649: "EM24DINAV23XE1PFA",
    1650: "EM24DINAV23XE1PFB",
    1651: "EM24DINAV53XE1X",
    1652: "EM24DINAV53XE1PFA",
    1653: "EM24DINAV53XE1PFB",
}

FIRMWARE_REGISTER = 770  # 0x0302 measurement module, 0x0304 communication module
SERIAL_REGISTER = 20480  # 0x5000 - 0x5006, 7 words of 2 ASCII chars each
SERIAL_COUNT = 7


@dataclass(frozen=True, kw_only=True)
class Em24Register:
    """Definition of a single EM24 input register value."""

    address: int
    data_type: Literal["int32", "int16", "uint16"]
    scale: float


# All registers read in one Modbus FC04 request.
# Sign convention: positive active power / kWh (+) = imported from the grid,
# negative active power / kWh (-) = exported to the grid.
REGISTERS: dict[str, Em24Register] = {
    # Instantaneous per-phase voltage (L-N), V
    "voltage_l1": Em24Register(address=0, data_type="int32", scale=0.1),
    "voltage_l2": Em24Register(address=2, data_type="int32", scale=0.1),
    "voltage_l3": Em24Register(address=4, data_type="int32", scale=0.1),
    # Instantaneous per-phase current, A
    "current_l1": Em24Register(address=12, data_type="int32", scale=0.001),
    "current_l2": Em24Register(address=14, data_type="int32", scale=0.001),
    "current_l3": Em24Register(address=16, data_type="int32", scale=0.001),
    # Instantaneous per-phase active power, W (signed)
    "power_l1": Em24Register(address=18, data_type="int32", scale=0.1),
    "power_l2": Em24Register(address=20, data_type="int32", scale=0.1),
    "power_l3": Em24Register(address=22, data_type="int32", scale=0.1),
    # System (total) values
    "voltage_ln_total": Em24Register(address=36, data_type="int32", scale=0.1),
    "voltage_ll_total": Em24Register(address=38, data_type="int32", scale=0.1),
    "power_total": Em24Register(address=40, data_type="int32", scale=0.1),
    "apparent_power_total": Em24Register(address=42, data_type="int32", scale=0.1),
    "reactive_power_total": Em24Register(address=44, data_type="int32", scale=0.1),
    "power_factor_l1": Em24Register(address=46, data_type="int16", scale=0.001),
    "power_factor_l2": Em24Register(address=47, data_type="int16", scale=0.001),
    "power_factor_l3": Em24Register(address=48, data_type="int16", scale=0.001),
    "power_factor_total": Em24Register(address=49, data_type="int16", scale=0.001),
    "frequency": Em24Register(address=51, data_type="uint16", scale=0.1),
    # Energy counters
    "energy_import_total": Em24Register(address=52, data_type="int32", scale=0.1),
    "reactive_energy_import_total": Em24Register(address=54, data_type="int32", scale=0.1),
    "demand_power": Em24Register(address=56, data_type="int32", scale=0.1),
    "demand_power_max": Em24Register(address=58, data_type="int32", scale=0.1),
    "energy_import_partial": Em24Register(address=60, data_type="int32", scale=0.1),
    "energy_import_l1": Em24Register(address=64, data_type="int32", scale=0.1),
    "energy_import_l2": Em24Register(address=66, data_type="int32", scale=0.1),
    "energy_import_l3": Em24Register(address=68, data_type="int32", scale=0.1),
    "energy_export_total": Em24Register(address=78, data_type="int32", scale=0.1),
    "reactive_energy_export_total": Em24Register(address=80, data_type="int32", scale=0.1),
    "operating_hours": Em24Register(address=90, data_type="int32", scale=0.01),
}


def _imported(data: dict[str, float | None], key: str) -> float | None:
    """Return only the positive (imported) part of a signed power value."""
    value = data.get(key)
    return None if value is None else max(value, 0.0)


def _exported(data: dict[str, float | None], key: str) -> float | None:
    """Return only the exported part of a signed power value as a positive number."""
    value = data.get(key)
    return None if value is None else max(-value, 0.0)


@dataclass(frozen=True, kw_only=True)
class Em24SensorEntityDescription(SensorEntityDescription):
    """Description of an EM24 sensor entity."""

    value_fn: Callable[[dict[str, float | None]], float | None] | None = None


# The `key` of register-backed sensors matches a key in REGISTERS.
# Derived sensors use `value_fn` to split signed phase/system power into
# import (from grid) and export (to grid) values.
SENSOR_DESCRIPTIONS: tuple[Em24SensorEntityDescription, ...] = (
    # --- Primary grid power and energy (total, all phases) ---
    Em24SensorEntityDescription(
        key="power_from_grid",
        name="Power from grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _imported(data, "power_total"),
    ),
    Em24SensorEntityDescription(
        key="power_to_grid",
        name="Power to grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _exported(data, "power_total"),
    ),
    Em24SensorEntityDescription(
        key="energy_import_total",
        name="Energy from grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="energy_export_total",
        name="Energy to grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="power_total",
        name="Net grid power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Per-phase power from/to grid ---
    Em24SensorEntityDescription(
        key="power_l1_from_grid",
        name="L1 Power from grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _imported(data, "power_l1"),
    ),
    Em24SensorEntityDescription(
        key="power_l1_to_grid",
        name="L1 Power to grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _exported(data, "power_l1"),
    ),
    Em24SensorEntityDescription(
        key="power_l2_from_grid",
        name="L2 Power from grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _imported(data, "power_l2"),
    ),
    Em24SensorEntityDescription(
        key="power_l2_to_grid",
        name="L2 Power to grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _exported(data, "power_l2"),
    ),
    Em24SensorEntityDescription(
        key="power_l3_from_grid",
        name="L3 Power from grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _imported(data, "power_l3"),
    ),
    Em24SensorEntityDescription(
        key="power_l3_to_grid",
        name="L3 Power to grid",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _exported(data, "power_l3"),
    ),
    # --- Per-phase signed power and imported energy ---
    Em24SensorEntityDescription(
        key="power_l1",
        name="L1 Net power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_l2",
        name="L2 Net power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_l3",
        name="L3 Net power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="energy_import_l1",
        name="L1 Energy from grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="energy_import_l2",
        name="L2 Energy from grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="energy_import_l3",
        name="L3 Energy from grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    # --- Per-phase voltage, current and power factor ---
    Em24SensorEntityDescription(
        key="voltage_l1",
        name="L1 Voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="voltage_l2",
        name="L2 Voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="voltage_l3",
        name="L3 Voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="current_l1",
        name="L1 Current",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="current_l2",
        name="L2 Current",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="current_l3",
        name="L3 Current",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_factor_l1",
        name="L1 Power factor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_factor_l2",
        name="L2 Power factor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_factor_l3",
        name="L3 Power factor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Additional system measurements ---
    Em24SensorEntityDescription(
        key="voltage_ln_total",
        name="Average L-N voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="voltage_ll_total",
        name="Average L-L voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="frequency",
        name="Frequency",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="apparent_power_total",
        name="Apparent power",
        native_unit_of_measurement=UnitOfApparentPower.VOLT_AMPERE,
        device_class=SensorDeviceClass.APPARENT_POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="reactive_power_total",
        name="Reactive power",
        native_unit_of_measurement=UnitOfReactivePower.VOLT_AMPERE_REACTIVE,
        device_class=SensorDeviceClass.REACTIVE_POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="power_factor_total",
        name="Power factor",
        device_class=SensorDeviceClass.POWER_FACTOR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="reactive_energy_import_total",
        name="Reactive energy from grid",
        native_unit_of_measurement=UnitOfReactiveEnergy.KILO_VOLT_AMPERE_REACTIVE_HOUR,
        device_class=SensorDeviceClass.REACTIVE_ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="reactive_energy_export_total",
        name="Reactive energy to grid",
        native_unit_of_measurement=UnitOfReactiveEnergy.KILO_VOLT_AMPERE_REACTIVE_HOUR,
        device_class=SensorDeviceClass.REACTIVE_ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="demand_power",
        name="Power demand",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="demand_power_max",
        name="Max power demand",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    Em24SensorEntityDescription(
        key="energy_import_partial",
        name="Partial energy from grid",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    Em24SensorEntityDescription(
        key="operating_hours",
        name="Operating hours",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
)
