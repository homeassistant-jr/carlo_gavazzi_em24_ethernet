Home Assistant integration for the Carlo Gavazzi EM24 Ethernet three-phase energy meter (Modbus TCP).

## Features

- Setup from the Home Assistant UI, with connection settings and update interval you can change later
- Energy from and to the grid, ready for the Energy Dashboard
- Total and per-phase power, plus per-phase imported energy
- Voltage, current, power factor, frequency and other measurements
- Automatic reconnect after the meter loses power or goes offline
- Downloadable diagnostics for troubleshooting

## Requirements

- Home Assistant 2026.3.0 or newer
- EM24 Ethernet meter with Modbus TCP reachable from Home Assistant

## Installation

Install it from HACS: open **HACS → Integrations**, search for **Carlo Gavazzi EM24 Ethernet**, download it and restart Home Assistant. See the README for details.
