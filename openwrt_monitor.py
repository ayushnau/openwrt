#!/usr/bin/env python3
"""
OpenWrt Network Monitor
Connects via SSH and displays live system stats in the terminal.
Usage: python3 openwrt_monitor.py --password <pass>
"""

import time
import sys
import argparse
import getpass

_missing = []
try:
    import paramiko
except ImportError:
    _missing.append("paramiko")

try:
    from rich.console import Console
    from rich.table import Table
    from rich.live import Live
    from rich.panel import Panel
    from rich.columns import Columns
    from rich.text import Text
    from rich import box
except ImportError:
    _missing.append("rich")

if _missing:
    print(f"Missing: {' '.join(_missing)}")
    print(f"Fix: {sys.executable} -m pip install paramiko rich")
    sys.exit(1)

# ── Config ────────────────────────────────────────────────────────────────────
DEFAULT_HOST     = "192.168.128.2"
DEFAULT_PORT     = 22
DEFAULT_USER     = "root"
REFRESH_INTERVAL = 2
DELIM            = "~~SPLIT~~"
# ─────────────────────────────────────────────────────────────────────────────

console = Console()


def fetch_all(transport: paramiko.Transport) -> dict:
    """
    Run all stat commands in ONE shell session to avoid Dropbear channel limits.
    Each section is separated by DELIM.
    """
    cmd = f"""cat /proc/uptime
echo '{DELIM}'
free
echo '{DELIM}'
head -1 /proc/stat; sleep 0.3; head -1 /proc/stat
echo '{DELIM}'
cat /proc/net/dev
echo '{DELIM}'
cat /proc/net/tcp /proc/net/tcp6 2>/dev/null | grep -c ' 01 '
echo '{DELIM}'
cat /proc/sys/kernel/hostname"""

    chan = transport.open_session()
    chan.exec_command(cmd)
    out = b""
    while True:
        chunk = chan.recv(65536)
        if not chunk:
            break
        out += chunk
    chan.close()

    sections = out.decode(errors="replace").split(DELIM)
    if len(sections) < 6:
        raise RuntimeError(f"Incomplete output ({len(sections)} sections)")

    uptime_raw, mem_raw, cpu_raw, net_raw, conn_raw, host_raw = sections[:6]
    return {
        "uptime":   parse_uptime(uptime_raw.strip()),
        "memory":   parse_memory(mem_raw.strip()),
        "cpu":      parse_cpu(cpu_raw.strip()),
        "ifaces":   parse_ifaces(net_raw.strip()),
        "conns":    parse_conns(conn_raw.strip()),
        "hostname": host_raw.strip(),
    }


# ── Parsers ───────────────────────────────────────────────────────────────────

def parse_uptime(raw: str) -> str:
    secs = float(raw.split()[0])
    h, rem = divmod(int(secs), 3600)
    m, s   = divmod(rem, 60)
    return f"{h}h {m}m {s}s"


def parse_memory(raw: str) -> dict:
    for line in raw.splitlines():
        if line.startswith("Mem:"):
            parts = line.split()
            total = int(parts[1])
            used  = int(parts[2])
            free  = int(parts[3])
            return {
                "total": total,
                "used":  used,
                "free":  free,
                "pct":   (used / total * 100) if total else 0,
            }
    return {}


def parse_cpu(raw: str) -> float:
    lines = [l for l in raw.splitlines() if l.startswith("cpu ")]
    if len(lines) < 2:
        return 0.0
    def stat(line):
        parts = list(map(int, line.split()[1:]))
        return parts[3], sum(parts)
    idle1, total1 = stat(lines[0])
    idle2, total2 = stat(lines[1])
    diff_total = total2 - total1
    if diff_total == 0:
        return 0.0
    return (1 - (idle2 - idle1) / diff_total) * 100


def parse_ifaces(raw: str) -> list:
    ifaces = []
    for line in raw.splitlines()[2:]:
        parts = line.split()
        if not parts:
            continue
        name = parts[0].rstrip(":")
        if name == "lo":
            continue
        rx = int(parts[1])
        tx = int(parts[9])
        ifaces.append({
            "name":  name,
            "rx_mb": rx / 1024 / 1024,
            "tx_mb": tx / 1024 / 1024,
        })
    return ifaces


def parse_conns(raw: str) -> int:
    try:
        return int(raw.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return 0


# ── UI ────────────────────────────────────────────────────────────────────────

def bar(pct: float, width: int = 20) -> Text:
    filled = int(pct / 100 * width)
    empty  = width - filled
    color  = "green" if pct < 60 else ("yellow" if pct < 85 else "red")
    t = Text()
    t.append("█" * filled, style=color)
    t.append("░" * empty,  style="grey30")
    t.append(f"  {pct:5.1f}%", style="bold " + color)
    return t


def fmt_size(kb: int) -> str:
    if kb >= 1024 * 1024:
        return f"{kb/1024/1024:.1f} GB"
    if kb >= 1024:
        return f"{kb/1024:.1f} MB"
    return f"{kb} KB"


def build_ui(host: str, stats: dict) -> Panel:
    hostname = stats["hostname"]
    mem      = stats["memory"]

    header = Text(justify="center")
    header.append("⬡  OpenWrt Monitor", style="bold cyan")
    header.append(f"   {hostname} @ {host}", style="dim")

    # System table
    st = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    st.add_column(style="bold dim", width=12)
    st.add_column()
    st.add_row("Uptime",    Text(stats["uptime"], style="cyan"))
    st.add_row("CPU",       bar(stats["cpu"]))
    if mem:
        mem_text = Text()
        mem_text.append_text(bar(mem["pct"]))
        mem_text.append(f"  {fmt_size(mem['used'])} / {fmt_size(mem['total'])}", style="dim")
        st.add_row("Memory", mem_text)
    st.add_row("TCP Conns", Text(str(stats["conns"]), style="yellow"))
    sys_panel = Panel(st, title="[bold]System", border_style="cyan", padding=(0, 1))

    # Interfaces table
    it = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
    it.add_column("Interface", style="bold cyan", width=12)
    it.add_column("RX",        style="green",     width=12)
    it.add_column("TX",        style="yellow",    width=12)
    for iface in stats["ifaces"]:
        it.add_row(iface["name"], f"{iface['rx_mb']:.2f} MB", f"{iface['tx_mb']:.2f} MB")
    if not stats["ifaces"]:
        it.add_row("—", "—", "—")
    iface_panel = Panel(it, title="[bold]Interfaces", border_style="blue", padding=(0, 1))

    return Panel(
        Columns([sys_panel, iface_panel], equal=True),
        title=header,
        border_style="bright_black",
        subtitle=Text(f"refreshing every {REFRESH_INTERVAL}s — Ctrl+C to quit", style="dim"),
    )


# ── Auth ──────────────────────────────────────────────────────────────────────

def make_transport(host: str, port: int, user: str, password: str) -> paramiko.Transport:
    t = paramiko.Transport((host, port))
    t.connect()
    t.auth_password(user, password)
    return t


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="OpenWrt live monitor over SSH")
    parser.add_argument("--host",     default=DEFAULT_HOST)
    parser.add_argument("--port",     default=DEFAULT_PORT, type=int)
    parser.add_argument("--user",     default=DEFAULT_USER)
    parser.add_argument("--password", default="")
    parser.add_argument("--ask-pass", action="store_true")
    args = parser.parse_args()

    password = args.password
    if args.ask_pass or not password:
        password = getpass.getpass(f"Password for {args.user}@{args.host}: ")

    console.print(f"\n[cyan]Connecting to[/cyan] {args.user}@{args.host}:{args.port} …")
    try:
        transport = make_transport(args.host, args.port, args.user, password)
    except Exception as e:
        console.print(f"[red]Connection failed:[/red] {e}")
        sys.exit(1)

    console.print("[green]Connected![/green] Starting monitor…\n")
    time.sleep(0.4)

    try:
        with Live(console=console, refresh_per_second=1, screen=True) as live:
            while True:
                try:
                    stats = fetch_all(transport)
                    live.update(build_ui(args.host, stats))
                    time.sleep(REFRESH_INTERVAL)
                except Exception as e:
                    live.update(Panel(f"[red]Error:[/red] {e}\n[dim]Reconnecting…[/dim]"))
                    time.sleep(2)
                    try:
                        transport = make_transport(args.host, args.port, args.user, password)
                    except Exception:
                        pass
    except KeyboardInterrupt:
        console.print("\n[dim]Monitor stopped.[/dim]")
    finally:
        transport.close()


if __name__ == "__main__":
    main()