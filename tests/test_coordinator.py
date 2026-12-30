"""Unit tests for the EM24 Modbus coordinator.

Runs without Home Assistant or pymodbus installed by injecting minimal stubs.
"""

from __future__ import annotations

from dataclasses import dataclass
import asyncio
from enum import Enum
import sys
import types
import unittest


def _install_stubs() -> None:
    """Install lightweight stubs for HA and pymodbus imports."""
    if "homeassistant.core" in sys.modules:
        return

    def module(name: str, **attrs: object) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__path__ = []  # allow nested imports
        for key, value in attrs.items():
            setattr(mod, key, value)
        sys.modules[name] = mod
        return mod

    class _AttrStub:
        def __getattr__(self, name: str) -> str:
            return name

    _unit = _AttrStub()
    SensorDeviceClass = _unit
    SensorStateClass = _unit

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str = ""
        name: str | None = None
        native_unit_of_measurement: object = None
        device_class: object = None
        state_class: object = None

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        __class_getitem__ = classmethod(lambda cls, item: cls)

        def __init__(self, hass, logger, *, name, update_interval):
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval

    class ModbusException(Exception):
        pass

    class FakeModbusTcpClient:
        """Scriptable Modbus TCP client recording connections and reads."""

        instances: list[FakeModbusTcpClient] = []
        script: list[object] = []
        kwarg_name: str = "device_id"

        def __init__(self, host, port=502, timeout=3, retries=0):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.retries = retries
            self.socket = None
            self.connect_count = 0
            self.close_count = 0
            self.read_count = 0
            FakeModbusTcpClient.instances.append(self)

        @property
        def connected(self) -> bool:
            return self.socket is not None

        def connect(self) -> bool:
            self.connect_count += 1
            self.socket = object()
            return True

        def close(self) -> None:
            self.close_count += 1
            self.socket = None

        def read_input_registers(self, address, count, **kwargs):
            self.read_count += 1
            if self.kwarg_name not in kwargs:
                raise TypeError(f"unexpected keyword: {list(kwargs)}")
            outcome = FakeModbusTcpClient.script.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            response = types.SimpleNamespace(
                isError=lambda: False, registers=outcome
            )
            return response

    module("homeassistant")
    module("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn)
    module("homeassistant.config_entries", ConfigEntry=object)
    module(
        "homeassistant.const",
        CONF_SCAN_INTERVAL="scan_interval",
        CONF_HOST="host",
        CONF_NAME="name",
        CONF_PORT="port",
        UnitOfApparentPower=_unit,
        UnitOfElectricCurrent=_unit,
        UnitOfElectricPotential=_unit,
        UnitOfEnergy=_unit,
        UnitOfFrequency=_unit,
        UnitOfPower=_unit,
        UnitOfReactiveEnergy=_unit,
        UnitOfReactivePower=_unit,
        UnitOfTime=_unit,
    )
    mod_sensor = module("homeassistant.components.sensor")
    mod_sensor.SensorDeviceClass = SensorDeviceClass
    mod_sensor.SensorStateClass = SensorStateClass
    mod_sensor.SensorEntityDescription = SensorEntityDescription
    module("homeassistant.components")
    mod_upd = module("homeassistant.helpers.update_coordinator")
    mod_upd.DataUpdateCoordinator = DataUpdateCoordinator
    mod_upd.UpdateFailed = UpdateFailed
    module("homeassistant.helpers")
    mod_exc = module("pymodbus.exceptions", ModbusException=ModbusException)
    mod_exc.ModbusIOException = type("ModbusIOException", (ModbusException,), {})
    module("pymodbus")
    module("pymodbus.client", ModbusTcpClient=FakeModbusTcpClient)


_install_stubs()

sys.path.insert(0, "/home/janroelof/GIT/Repos/em24-device")

from custom_components.em24_ethernet.const import (  # noqa: E402
    MEASUREMENT_COUNT,
    Em24Register,
)
from custom_components.em24_ethernet.coordinator import (  # noqa: E402
    Em24DataUpdateCoordinator,
    _read_input_registers,
    decode_value,
)

from pymodbus.client import ModbusTcpClient  # noqa: E402
from pymodbus.exceptions import ModbusIOException  # noqa: E402


class _HassStub:
    async def async_add_executor_job(self, func, *args):
        return func(*args)


def _make_coordinator() -> Em24DataUpdateCoordinator:
    return Em24DataUpdateCoordinator(
        hass=None,
        host="192.168.1.100",
        port=502,
        unit_id=1,
        scan_interval=1,
        unique_id="test",
        name="EM24 Test",
        meter_info=None,
    )


class TestDecodeValue(unittest.TestCase):
    def test_int32_cdab_signed(self):
        reg = Em24Register(address=0, data_type="int32", scale=0.1)
        self.assertEqual(decode_value([0xF704, 0xFFFF], reg), -230.0)

    def test_int16_signed_and_overflow(self):
        reg = Em24Register(address=2, data_type="int16", scale=0.001)
        self.assertEqual(decode_value([0, 0, 0xFF9C], reg), -0.1)
        self.assertIsNone(decode_value([0, 0, 0x7FFF], reg))


class TestReconnectRecovery(unittest.TestCase):
    def setUp(self):
        ModbusTcpClient.instances.clear()
        ModbusTcpClient.script.clear()
        ModbusTcpClient.kwarg_name = "device_id"

    def test_read_input_registers_kwarg_fallback(self):
        ModbusTcpClient.kwarg_name = "slave"
        client = ModbusTcpClient("192.168.1.100")
        ModbusTcpClient.script.append([11, 22])
        self.assertEqual(_read_input_registers(client, 0, 2, 1), [11, 22])
        self.assertEqual(client.read_count, 2)

    def test_stale_socket_is_closed_and_retried(self):
        words = [0] * MEASUREMENT_COUNT
        words[0], words[1] = 2300, 0  # voltage_l1 = 230.0 V
        ModbusTcpClient.script.extend([ModbusIOException("half-open"), words])

        coord = _make_coordinator()
        old_client = coord._client
        old_client.connect()  # simulate previously established socket

        data = coord._read_measurements()
        self.assertEqual(data["voltage_l1"], 230.0)
        self.assertEqual(old_client.close_count, 1)
        self.assertIsNot(coord._client, old_client)
        self.assertEqual(coord._client.connect_count, 1)
        self.assertEqual(coord._client.retries, 0)

    def test_two_failures_surface_error_after_two_resets(self):
        ModbusTcpClient.script.extend(
            [ModbusIOException("timeout"), ModbusIOException("timeout")]
        )
        coord = _make_coordinator()
        first = coord._client
        with self.assertRaises(ModbusIOException):
            coord._read_measurements()
        self.assertEqual(first.close_count, 1)
        self.assertEqual(ModbusTcpClient.instances[1].close_count, 1)
        self.assertEqual(coord._client.close_count, 0)
        self.assertEqual(len(ModbusTcpClient.instances), 3)

    def test_async_update_data_counts_failures_and_recovery(self):
        words = [0] * MEASUREMENT_COUNT
        ModbusTcpClient.script.extend([ModbusIOException("off")] * 2 + [words])
        coord = _make_coordinator()
        coord.hass = _HassStub()

        from homeassistant.helpers.update_coordinator import UpdateFailed

        with self.assertRaises(UpdateFailed):
            asyncio.run(coord._async_update_data())
        self.assertEqual(coord._consecutive_failures, 1)

        data = asyncio.run(coord._async_update_data())
        self.assertIsInstance(data, dict)
        self.assertEqual(coord._consecutive_failures, 0)


if __name__ == "__main__":
    unittest.main()
