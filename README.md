# OpenWrt Network Monitor

A terminal-based live monitor for OpenWrt devices. It connects over SSH and shows **updating system stats** every few seconds: uptime, CPU, memory, TCP connections, and network interface traffic (RX/TX).

## What it shows (live updates)

The dashboard refreshes every 2 seconds so you can see **changes over time**:

| Metric | Description |
|--------|-------------|
| **Uptime** | How long the device has been running |
| **CPU** | Current CPU usage % (bar turns green → yellow → red as load increases) |
| **Memory** | Used vs total RAM and usage % (updates as usage changes) |
| **TCP Conns** | Number of established TCP connections (goes up/down with activity) |
| **Interfaces** | Per-interface RX and TX in MB (counters increase as traffic flows) |

So you can watch TCP connection count, memory usage, CPU load, and interface traffic change in real time.

## Screenshot

The monitor runs in the terminal with a simple layout: system stats on the left, interfaces on the right. Values refresh every 2 seconds so TCP conns, memory, CPU, and RX/TX all update live.

![OpenWrt Monitor — live system stats and interfaces](assets/monitor-screenshot.png)

*Example: CPU at 100%, memory at 4%, 1 TCP connection, and interface traffic (eth0, br-lan) updating as data is sent and received.*

## Requirements

- Python 3.x
- OpenWrt device reachable via SSH (password or SSH key)

## Setup

```bash
# Clone or enter the project directory
cd openwrt

# Use a virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Usage

```bash
# Default: connect to 192.168.128.2 as root (uses SSH agent or default keys)
python openwrt_monitor.py

# With password
python openwrt_monitor.py --password YOUR_PASSWORD

# Prompt for password (no password on command line)
python openwrt_monitor.py --ask-pass

# Custom host, user, or SSH key
python openwrt_monitor.py --host 192.168.1.1 --user root --key ~/.ssh/id_ed25519
```

Press **Ctrl+C** to quit.

## Options

| Option | Description |
|--------|-------------|
| `--host` | OpenWrt IP (default: 192.168.128.2) |
| `--port` | SSH port (default: 22) |
| `--user` | SSH user (default: root) |
| `--password` | Password (omit to use key/agent or `--ask-pass`) |
| `--ask-pass` | Prompt for password |
| `--key PATH` | Path to SSH private key |

## How it works

The script opens a single SSH session and runs a small batch of commands on the device (`uptime`, `free`, `/proc/stat`, `/proc/net/dev`, TCP connection count). It parses the output and redraws the terminal dashboard every 2 seconds, so you see **TCP conns, memory, CPU, and interface RX/TX** change as the device runs.
