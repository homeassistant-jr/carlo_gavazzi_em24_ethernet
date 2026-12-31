"""Modbus TCP communication and data coordinator for the Carlo Gavazzi EM24."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging
import threading

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from .const import (
    FIRMWARE_REGISTER,
    MEASUREMENT_COUNT,
    MEASUREMENT_START,
    MODEL_NAMES,
    MODEL_REGISTER,
    REGISTERS,
    SERIAL_COUNT,
    SERIAL_REGISTER,
    Em24Register,
)

_LOGGER = logging.getLogger(__name__)

MODBUS_TIMEOUT = 3


@dataclass(frozen=True)
class Em24DeviceInfo:
    """Static identification data read from the EM24."""

    model_code: int | None
    model: str
    serial: str | None
    sw_version: str | None


def _read_input_registers(
    client: ModbusTcpClient, address: int, count: int, unit_id: int
) -> list[int]:
    """Read a block of input registers (FC04) with cross-version pymodbus compatibility."""
    response = None
    last_err: Exception | None = None
    for param in ("device_id", "slave", "unit", "dev_id"):
        try:
            response = client.read_input_registers(
                address=address, count=count, **{param: unit_id}
            )
            break
        except TypeError as err:
            last_err = err
            continue
    if response is None:
        raise last_err or TypeError(
            "read_input_registers could not be called with device_id, slave, or unit"
        )
    if response.isError() or len(response.registers) != count:
        raise ModbusException(
            f"Failed to read {count} input registers at address {address}: {response}"
        )
    return list(response.registers)


def _decode_firmware(word: int) -> str:
    """Decode the EM24 version word (major.minor.revision)."""
    version = word >> 8
    major = (version >> 4) & 0x0F
    minor = version & 0x0F
    revision = word & 0xFF
    return f"{major}.{minor}.{revision}"


def _decode_serial(words: list[int]) -> str | None:
    """Decode 7 words containing 13 ASCII serial number characters."""
    chars = []
    for word in words:
        for byte in (word >> 8, word & 0xFF):
            if 32 <= byte < 127:
                chars.append(chr(byte))
    serial = "".join(chars).strip()
    return serial or None


def read_device_info(host: str, port: int, unit_id: int) -> Em24DeviceInfo:
    """Connect once to read model, firmware version and serial number."""
    client = ModbusTcpClient(host, port=port, timeout=MODBUS_TIMEOUT)
    try:
        if not client.connect():
            raise ConnectionError(f"Could not connect to {host}:{port}")

        model_code = _read_input_registers(client, MODEL_REGISTER, 1, unit_id)[0]

        sw_version: str | None = None
        try:
            fw_words = _read_input_registers(client, FIRMWARE_REGISTER, 1, unit_id)
            sw_version = _decode_firmware(fw_words[0])
        except ModbusException:
            _LOGGER.debug("Firmware version not available on %s", host)

        serial: str | None = None
        try:
            serial_words = _read_input_registers(client, SERIAL_REGISTER, SERIAL_COUNT, unit_id)
            serial = _decode_serial(serial_words)
        except ModbusException:
            _LOGGER.debug("Serial number not available on %s", host)

        return Em24DeviceInfo(
            model_code=model_code,
            model=MODEL_NAMES.get(model_code, f"EM24 Ethernet ({model_code})"),
            serial=serial,
            sw_version=sw_version,
        )
    finally:
        client.close()


def decode_value(words: list[int], definition: Em24Register) -> float | None:
    """Decode one register value using CDAB word order and the defined scale."""
    index = definition.address
    if definition.data_type == "int32":
        if index + 1 >= len(words):
            return None
        low_word, high_word = words[index], words[index + 1]
        if high_word == 0x7FFF:  # "EEEE" overflow indication
            return None
        raw = (high_word << 16) | low_word
        if raw & 0x80000000:
            raw -= 0x100000000
        return round(raw * definition.scale, 6)

    if index >= len(words):
        return None
    raw = words[index]
    if raw == 0x7FFF:  # "EEEE" overflow indication
        return None
    if definition.data_type == "int16" and raw & 0x8000:
        raw -= 0x10000
    return round(raw * definition.scale, 6)


class Em24DataUpdateCoordinator(DataUpdateCoordinator[dict[str, float | None]]):
    """Poll all EM24 measurement registers in a single Modbus request."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        unit_id: int,
        scan_interval: int,
        unique_id: str,
        name: str,
        meter_info: Em24DeviceInfo,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"EM24 ({host})",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.host = host
        self.port = port
        self.unit_id = unit_id
        self.unique_id = unique_id
        self.device_name = name
        self.meter_info = meter_info
        self._client = ModbusTcpClient(host, port=port, timeout=MODBUS_TIMEOUT, retries=0)
        self._client_lock = threading.Lock()
        self._consecutive_failures = 0

    def _reset_client(self) -> None:
        """Drop a stale/half-open socket and prepare a fresh Modbus TCP client."""
        self._client.close()
        self._client = ModbusTcpClient(
            self.host, port=self.port, timeout=MODBUS_TIMEOUT, retries=0
        )

    async def _async_update_data(self) -> dict[str, float | None]:
        """Fetch the latest values from the EM24, logging outages and recovery."""
        try:
            data = await self.hass.async_add_executor_job(self._read_measurements)
        except Exception as err:  # noqa: BLE001 - any transport/decoder error is transient
            self._consecutive_failures += 1
            if self._consecutive_failures in (1, 10, 60, 300):
                _LOGGER.warning(
                    "EM24 at %s unavailable (failure #%d): %s",
                    self.host,
                    self._consecutive_failures,
                    err,
                )
            raise UpdateFailed(f"Error communicating with EM24 at {self.host}: {err}") from err

        if self._consecutive_failures:
            _LOGGER.info(
                "EM24 at %s recovered after %d consecutive failure(s)",
                self.host,
                self._consecutive_failures,
            )
            self._consecutive_failures = 0
        return data

    def _read_measurements(self) -> dict[str, float | None]:
        """Read and decode the measurement register block, reconnecting on failure.

        pymodbus treats any non-None socket as connected, so a power cycle of the
        meter can leave a half-open TCP socket that never reconnects on its own.
        Any read failure therefore closes the socket and retries once with a new
        client before surfacing the error to the coordinator.
        """
        with self._client_lock:
            last_err: Exception | None = None
            for attempt in range(2):
                client = self._client
                try:
                    if not client.connected and not client.connect():
                        raise ConnectionError(
                            f"Could not connect to {self.host}:{self.port}"
                        )

                    words = _read_input_registers(
                        client, MEASUREMENT_START, MEASUREMENT_COUNT, self.unit_id
                    )
                    return {
                        key: decode_value(words, definition)
                        for key, definition in REGISTERS.items()
                    }
                except Exception as err:  # noqa: BLE001 - force reconnect on any read failure
                    last_err = err
                    _LOGGER.debug(
                        "EM24 read attempt %d/2 from %s failed: %s",
                        attempt + 1,
                        self.host,
                        err,
                    )
                    self._reset_client()

            raise last_err or ConnectionError(f"Could not read EM24 at {self.host}")

    async def async_shutdown(self) -> None:
        """Close the Modbus TCP connection when Home Assistant stops."""
        await super().async_shutdown()
        await self.hass.async_add_executor_job(self._close_client)

    def _close_client(self) -> None:
        """Close the client under the lock, off the event loop."""
        with self._client_lock:
            self._client.close()
