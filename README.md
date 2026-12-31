# Carlo Gavazzi EM24 Ethernet — Home Assistant integration

A custom Home Assistant integration for the **Carlo Gavazzi EM24 Ethernet** three-phase
energy meter (Modbus TCP). It creates a single HA Device with entities for consumption
from and delivery to the grid, total and per-phase power/energy, and supporting
measurements.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=em24_ethernet)
[![Validate](https://github.com/homeassistant-jr/carlo_gavazzi_em24_ethernet/actions/workflows/validate.yml/badge.svg)](https://github.com/homeassistant-jr/carlo_gavazzi_em24_ethernet/actions/workflows/validate.yml)

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=homeassistant-jr&repository=carlo_gavazzi_em24_ethernet&category=integration)

### HACS / Marketplace (recommended)

1. In Home Assistant, open **HACS → Integrations** (or the **Marketplace**).
2. Open the three-dot menu (**⋮**) and choose **Custom repositories**.
3. Add `https://github.com/homeassistant-jr/carlo_gavazzi_em24_ethernet` with category **Integration**.
4. Search for **Carlo Gavazzi EM24 Ethernet** and click **Download**.
5. Restart Home Assistant.
6. Go to **Settings → Devices & Services → Add Integration** and search for
   **Carlo Gavazzi EM24 Ethernet**.

### Manual installation

1. Copy `custom_components/em24_ethernet/` into your Home Assistant config directory:

   ```text
   <config>/custom_components/em24_ethernet/
   ```

   The folder name matches `"domain": "em24_ethernet"` in `manifest.json`, as required
   by HACS. This repository uses the standard HACS layout with `hacs.json` at the root.

2. Restart Home Assistant.
3. Add the integration via **Settings → Devices & Services → Add Integration**.

<!-- ha-marketplace:exclude-end -->

### Configuration

Enter the connection details:

| Field | Default | Description |
| --- | --- | --- |
| IP address or hostname | `<EM24_IP>` | IP address or hostname of your EM24 |
| Modbus TCP port | `502` | Modbus TCP port |
| Modbus unit ID | `1` | Unit ID configured in the EM24 |
| Device name | `EM24 Grid Meter` | Name of the HA Device |
| Update interval (seconds) | `1` | Polling interval (1–3600 s) |

The config flow pre-fills an example host; replace it with your meter's address.
The integration reads the serial number as unique ID, so re-adding the same meter
won't create duplicates. Click **Configure** on the integration entry to change
connection settings or the polling interval.

## Recovery after a meter power cycle / grid failure

`pymodbus` treats any non-`None` socket as connected, so power-cycling the EM24 can leave
a half-open TCP socket that never reconnects on its own — Home Assistant would keep reading
the dead socket and not notice the meter came back.

The coordinator handles this automatically:

- Every poll is serialized with a lock; on **any** read failure it closes the client,
  creates a fresh `ModbusTcpClient` (`retries=0`, 3 s timeout), and retries once immediately.
- Entities go `unavailable` while the meter is offline and resume updating on the first
  successful poll after power returns (no Home Assistant restart or manual reload needed).
- The first failure, every 10th/60th/300th consecutive failure, and recovery are logged
  at `WARNING` / `INFO` level.

Verified with a simulated half-open socket: outage detected in 6 s, stale socket cleared,
recovery on the next poll with 30 decoded registers.

## Entities

All entities are attached to one device (manufacturer/model/serial/firmware come from
the meter itself).

### Grid totals (the main entities)

| Entity | Description |
| --- | --- |
| `sensor.em24_grid_meter_energy_from_grid` | Total consumed energy, `kWh (+)` TOT, `total_increasing` |
| `sensor.em24_grid_meter_energy_to_grid` | Total delivered/exported energy, `kWh (-)` TOT, `total_increasing` |
| `sensor.em24_grid_meter_power_from_grid` | Instantaneous import power (`max(0, W total)`), W |
| `sensor.em24_grid_meter_power_to_grid` | Instantaneous export power (`max(0, -W total)`), W |
| `sensor.em24_grid_meter_net_grid_power` | Signed net power: positive = import, negative = export, W |

### Per phase (L1, L2, L3)

| Entity pattern | Description |
| --- | --- |
| `sensor.em24_grid_meter_l{1,2,3}_power_from_grid` | Imported power on phase, W |
| `sensor.em24_grid_meter_l{1,2,3}_power_to_grid` | Exported power on phase, W |
| `sensor.em24_grid_meter_l{1,2,3}_net_power` | Signed net power on phase, W |
| `sensor.em24_grid_meter_l{1,2,3}_energy_from_grid` | Imported energy on phase, `kWh (+)` L1/L2/L3, `total_increasing` |
| `sensor.em24_grid_meter_l{1,2,3}_voltage` | Phase-to-neutral voltage, V |
| `sensor.em24_grid_meter_l{1,2,3}_current` | Phase current, A |
| `sensor.em24_grid_meter_l{1,2,3}_power_factor` | Power factor |

> The EM24 provides **total** exported energy (`kWh (-) TOT`) and imported energy per
> phase (`kWh (+) L1/L2/L3`), but no per-phase exported energy counters. Per-phase
> export is therefore available as instantaneous power only.

### Additional measurements

Average L-N / L-L voltage, frequency, apparent power, reactive power, total power
factor, reactive energy from/to grid, current/max power demand, partial imported
energy, and operating hours.

### Energy Dashboard

Use **Energy from grid** and **Energy to grid** in
**Settings → Dashboards → Energy → Grid consumption / Return to grid**. Both are
hardware counters with `state_class: total_increasing`, so no Riemann-sum helpers are
needed.

## Sign convention

The EM24 reports signed active power: **positive = energy imported from the grid**,
**negative = energy exported to the grid**. `kWh (+)` counts import, `kWh (-)` counts
export. If your CTs are installed with reversed polarity, swap the CT direction on the
meter rather than inverting entities (or vice versa).

## Modbus details

- Protocol: Modbus TCP, function code 04 (Read Input Registers), 0-based addresses
- Unit ID: 1 (configurable)
- 32-bit values (`INT32`) use **CDAB** word order (low word first), matching the
  manufacturer's `EM24_E1` communication protocol (rev 1.3)
- One request of 92 registers (addresses 0–91) per polling cycle
- Registers `0x7FFF` ("EEEE") are treated as unavailable/overflow
- Identification: model code at register 11 (read 1 word), firmware at 770, serial at 20480

## Troubleshooting

Run the standalone check script to verify connectivity and decoded values without
Home Assistant:

```bash
python3 tools/check_meter.py <EM24_IP>
```

If no entities update, check that the EM24 has Modbus TCP enabled, port 502 is
reachable, and the configured unit ID matches the meter. Download diagnostics from
the integration entry for the raw decoded register values.

## Development

Run the unit tests (no Home Assistant installation required):

```bash
python3 -m unittest discover -s tests -v
```

`.github/workflows/validate.yml` runs Hassfest and the HACS integration validation
action on pushes, pull requests, and daily.

## Manufacturer information

https://www.gavazziautomation.com/
