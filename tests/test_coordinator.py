"""Unit tests for the EM24 Modbus coordinator.

Runs without Home Assistant or pymodbus installed by injecting minimal stubs.
"""

from __future__ import annotations

from dataclasses import dataclass
import asyncio
from datetime import timedelta
from pathlib import Path
import sys
import threading
import types
import unittest
from typing import cast
from unittest.mock import AsyncMock, patch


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

    class ConfigEntryNotReady(Exception):
        pass

    class DataUpdateCoordinator:
        __class_getitem__ = classmethod(lambda cls, item: cls)

        def __init__(self, hass, logger, *, name, update_interval):
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval

        async def async_config_entry_first_refresh(self) -> None:
            """Fetch initial data."""

        async def async_shutdown(self) -> None:
            """Stop scheduled refreshes on shutdown."""

    class _BaseFlow:
        def __init__(self, *, config_entry=None, hass=None):
            self.config_entry = config_entry
            self.hass = hass

        def async_create_entry(self, *, data, title=None):
            result = {"type": "create_entry", "data": data}
            if title is not None:
                result["title"] = title
            return result

        def async_show_form(self, *, step_id, data_schema=None, errors=None):
            return {"type": "form", "step_id": step_id, "errors": errors or {}}

    class ConfigFlow(_BaseFlow):
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    class OptionsFlow(_BaseFlow):
        pass

    class ModbusException(Exception):
        pass

    module("homeassistant")
    module("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn)
    module("homeassistant.exceptions", ConfigEntryNotReady=ConfigEntryNotReady)
    module(
        "homeassistant.config_entries",
        ConfigEntry=object,
        ConfigFlow=ConfigFlow,
        ConfigFlowResult=dict,
        OptionsFlow=OptionsFlow,
    )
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
    mod_cv = module("homeassistant.helpers.config_validation")
    mod_cv.string = str
    mod_cv.port = int

    def _vol_required(key, default=None):
        return key

    def _vol_passthrough(*args, **kwargs):
        return lambda value: value

    module(
        "voluptuous",
        Schema=lambda schema: schema,
        Required=_vol_required,
        All=_vol_passthrough,
        Coerce=_vol_passthrough,
        Range=_vol_passthrough,
    )
    mod_exc = module("pymodbus.exceptions", ModbusException=ModbusException)
    mod_exc.ModbusIOException = type("ModbusIOException", (ModbusException,), {})
    module("pymodbus")
    module("pymodbus.client", ModbusTcpClient=FakeModbusTcpClient)


_install_stubs()

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.em24_ethernet import async_setup_entry  # noqa: E402
from custom_components.em24_ethernet.config_flow import Em24OptionsFlow  # noqa: E402
from custom_components.em24_ethernet.const import (  # noqa: E402
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    MEASUREMENT_COUNT,
    Em24Register,
)
from custom_components.em24_ethernet.coordinator import (  # noqa: E402
    Em24DataUpdateCoordinator,
    Em24DeviceInfo,
    _read_input_registers,
    decode_value,
)

from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import ConfigEntryNotReady  # noqa: E402
from pymodbus.client import ModbusTcpClient  # noqa: E402
from pymodbus.exceptions import ModbusException, ModbusIOException  # noqa: E402


class _HassStub:
    async def async_add_executor_job(self, func, *args):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, func, *args)


_DEVICE_INFO = Em24DeviceInfo(
    model_code=1648, model="EM24DINAV23XE1X", serial="12345", sw_version="1.0.0"
)


def _fake_client(coord: Em24DataUpdateCoordinator) -> FakeModbusTcpClient:
    return cast(FakeModbusTcpClient, coord._client)


def _make_coordinator() -> Em24DataUpdateCoordinator:
    return Em24DataUpdateCoordinator(
        hass=cast(HomeAssistant, cast(object, _HassStub())),
        host="192.168.1.100",
        port=502,
        unit_id=1,
        scan_interval=1,
        unique_id="test",
        name="EM24 Test",
        meter_info=_DEVICE_INFO,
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
        FakeModbusTcpClient.instances.clear()
        FakeModbusTcpClient.script.clear()
        FakeModbusTcpClient.kwarg_name = "device_id"

    def test_read_input_registers_kwarg_fallback(self):
        FakeModbusTcpClient.kwarg_name = "slave"
        client = FakeModbusTcpClient("192.168.1.100")
        FakeModbusTcpClient.script.append([11, 22])
        self.assertEqual(_read_input_registers(cast(ModbusTcpClient, cast(object, client)), 0, 2, 1), [11, 22])
        self.assertEqual(client.read_count, 2)

    def test_stale_socket_is_closed_and_retried(self):
        words = [0] * MEASUREMENT_COUNT
        words[0], words[1] = 2300, 0  # voltage_l1 = 230.0 V
        FakeModbusTcpClient.script.extend([ModbusIOException("half-open"), words])

        coord = _make_coordinator()
        old_client = _fake_client(coord)
        old_client.connect()  # simulate previously established socket

        data = coord._read_measurements()
        self.assertEqual(data["voltage_l1"], 230.0)
        self.assertEqual(old_client.close_count, 1)
        self.assertIsNot(coord._client, old_client)
        self.assertEqual(_fake_client(coord).connect_count, 1)
        self.assertEqual(_fake_client(coord).retries, 0)

    def test_two_failures_surface_error_after_two_resets(self):
        FakeModbusTcpClient.script.extend(
            [ModbusIOException("timeout"), ModbusIOException("timeout")]
        )
        coord = _make_coordinator()
        first = _fake_client(coord)
        with self.assertRaises(ModbusIOException):
            coord._read_measurements()
        self.assertEqual(first.close_count, 1)
        self.assertEqual(FakeModbusTcpClient.instances[1].close_count, 1)
        self.assertEqual(_fake_client(coord).close_count, 0)
        self.assertEqual(len(FakeModbusTcpClient.instances), 3)

    def test_async_update_data_counts_failures_and_recovery(self):
        words = [0] * MEASUREMENT_COUNT
        FakeModbusTcpClient.script.extend([ModbusIOException("off")] * 2 + [words])
        coord = _make_coordinator()
        
        from homeassistant.helpers.update_coordinator import UpdateFailed

        with self.assertRaises(UpdateFailed):
            asyncio.run(coord._async_update_data())
        self.assertEqual(coord._consecutive_failures, 1)

        data = asyncio.run(coord._async_update_data())
        self.assertIsInstance(data, dict)
        self.assertEqual(coord._consecutive_failures, 0)


class _EntryStub:
    def __init__(self, data, options=None, unique_id="serial-1"):
        self.data = data
        self.options = options or {}
        self.unique_id = unique_id
        self.entry_id = "entry-1"
        self.title = data.get(CONF_NAME, "EM24 Grid Meter")
        self.update_listeners = []
        self.on_unload = []

    def add_update_listener(self, listener):
        self.update_listeners.append(listener)
        return lambda: None

    def async_on_unload(self, callback):
        self.on_unload.append(callback)


class _ConfigEntriesStub:
    def __init__(self):
        self.update_calls = []
        self.forward_calls = []

    def async_update_entry(self, entry, **kwargs):
        self.update_calls.append(kwargs)
        if "title" in kwargs:
            entry.title = kwargs["title"]
        if "data" in kwargs:
            entry.data = dict(kwargs["data"])
        if "options" in kwargs:
            entry.options = dict(kwargs["options"])

    async def async_forward_entry_setups(self, entry, platforms):
        self.forward_calls.append((entry, platforms))


class _SetupHassStub(_HassStub):
    def __init__(self):
        self.data = {}
        self.config_entries = _ConfigEntriesStub()


def _setup_entry(hass: _SetupHassStub, entry: _EntryStub) -> bool:
    return asyncio.run(
        async_setup_entry(cast(HomeAssistant, cast(object, hass)), cast(ConfigEntry, cast(object, entry)))
    )


class TestAsyncShutdown(unittest.TestCase):
    def test_awaits_super_and_closes_client(self):
        coord = _make_coordinator()
        with patch(
            "custom_components.em24_ethernet.coordinator.DataUpdateCoordinator.async_shutdown",
            new_callable=AsyncMock,
        ) as super_shutdown:
            asyncio.run(coord.async_shutdown())
        super_shutdown.assert_awaited_once()
        self.assertEqual(_fake_client(coord).close_count, 1)

    def test_lock_contention_does_not_block_event_loop(self):
        coord = _make_coordinator()
        lock_held = threading.Event()
        release_lock = threading.Event()

        def hold_lock():
            with coord._client_lock:
                lock_held.set()
                release_lock.wait(timeout=5)

        holder = threading.Thread(target=hold_lock)
        holder.start()
        try:
            self.assertTrue(lock_held.wait(timeout=2))

            async def run():
                shutdown_task = asyncio.create_task(coord.async_shutdown())
                ticks = 0
                for _ in range(10):
                    await asyncio.sleep(0.01)
                    ticks += 1
                    if shutdown_task.done():
                        break
                self.assertGreater(ticks, 1)
                self.assertFalse(shutdown_task.done())
                release_lock.set()
                await shutdown_task

            asyncio.run(run())
        finally:
            release_lock.set()
            holder.join(timeout=2)
        self.assertEqual(_fake_client(coord).close_count, 1)


class TestAsyncSetupEntry(unittest.TestCase):
    def _entry(self, *, data=None, options=None):
        return _EntryStub(
            data=data
            or {
                CONF_HOST: "192.168.1.100",
                CONF_PORT: 502,
                CONF_UNIT_ID: 1,
                CONF_NAME: "EM24 Grid Meter",
                CONF_SCAN_INTERVAL: 1,
            },
            options=options,
        )

    def test_offline_meter_raises_config_entry_not_ready(self):
        for err in (ModbusException("timeout"), ConnectionError("refused")):
            with self.subTest(err=type(err).__name__):
                hass, entry = _SetupHassStub(), self._entry()
                with patch(
                    "custom_components.em24_ethernet.read_device_info",
                    side_effect=err,
                ):
                    with self.assertRaises(ConfigEntryNotReady):
                        _setup_entry(hass, entry)

    def test_scan_interval_from_options_wins(self):
        hass, entry = _SetupHassStub(), self._entry(options={CONF_SCAN_INTERVAL: 30})
        with patch(
            "custom_components.em24_ethernet.read_device_info",
            return_value=_DEVICE_INFO,
        ):
            self.assertTrue(_setup_entry(hass, entry))
        coord = hass.data["em24_ethernet"][entry.entry_id]
        self.assertEqual(coord.update_interval, timedelta(seconds=30))
        self.assertIn(coord.async_shutdown, entry.on_unload)

    def test_scan_interval_falls_back_to_data_and_default(self):
        with patch(
            "custom_components.em24_ethernet.read_device_info",
            return_value=_DEVICE_INFO,
        ):
            hass, entry = _SetupHassStub(), self._entry()
            _setup_entry(hass, entry)
            self.assertEqual(
                hass.data["em24_ethernet"][entry.entry_id].update_interval,
                timedelta(seconds=1),
            )

            data = self._entry().data
            data.pop(CONF_SCAN_INTERVAL)
            hass, entry = _SetupHassStub(), _EntryStub(data=data)
            _setup_entry(hass, entry)
            self.assertEqual(
                hass.data["em24_ethernet"][entry.entry_id].update_interval,
                timedelta(seconds=DEFAULT_SCAN_INTERVAL),
            )


class TestOptionsFlow(unittest.TestCase):
    def test_polling_interval_sticks_in_options(self):
        hass, entry = _SetupHassStub(), _EntryStub(
            {
                CONF_HOST: "192.168.1.100",
                CONF_PORT: 502,
                CONF_UNIT_ID: 1,
                CONF_NAME: "EM24 Grid Meter",
                CONF_SCAN_INTERVAL: 1,
            }
        )
        flow = Em24OptionsFlow()
        flow.hass = cast(HomeAssistant, cast(object, hass))
        setattr(flow, "config_entry", entry)
        user_input = {
            CONF_HOST: "192.168.1.200",
            CONF_PORT: 502,
            CONF_UNIT_ID: 2,
            CONF_NAME: "New Name",
            CONF_SCAN_INTERVAL: 45,
        }
        with patch(
            "custom_components.em24_ethernet.config_flow._validate_connection",
            new_callable=AsyncMock,
            return_value="12345",
        ):
            result = asyncio.run(flow.async_step_init(user_input))

        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"], {CONF_SCAN_INTERVAL: 45})
        self.assertEqual(len(hass.config_entries.update_calls), 1)
        update_call = hass.config_entries.update_calls[0]
        self.assertNotIn("options", update_call)
        self.assertEqual(update_call["title"], "New Name")
        self.assertEqual(update_call["data"][CONF_HOST], "192.168.1.200")
        self.assertNotIn(CONF_SCAN_INTERVAL, update_call["data"])

        # Emulate HA's OptionsFlowManager storing the flow's returned data as options.
        hass.config_entries.async_update_entry(entry, options=result["data"])
        with patch(
            "custom_components.em24_ethernet.read_device_info",
            return_value=_DEVICE_INFO,
        ):
            _setup_entry(hass, entry)
        coord = hass.data["em24_ethernet"][entry.entry_id]
        self.assertEqual(coord.update_interval, timedelta(seconds=45))


if __name__ == "__main__":
    unittest.main()
