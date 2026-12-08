#!/usr/bin/env python3
"""Check host, container, and Podman Quadlet port availability before assignment."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import re
import socket
import subprocess
import sys

DEFAULT_QUADLET_DIRS = [
    Path.home() / ".config/containers/systemd",
    Path("/etc/containers/systemd"),
]


def _expand_port_token(token: str) -> set[int]:
    """Parse a single port or 'start-end' range token into integer ports."""
    token = token.split("/")[0].strip()
    if not token:
        return set()
    if "-" in token:
        start_s, end_s = token.split("-", 1)
        if start_s.isdigit() and end_s.isdigit():
            start_p, end_p = int(start_s), int(end_s)
            if 1 <= start_p <= end_p <= 65535 and (end_p - start_p) <= 1024:
                return set(range(start_p, end_p + 1))
        return set()
    if token.isdigit():
        port = int(token)
        if 1 <= port <= 65535:
            return {port}
    return set()


def parse_container_host_ports(ports_str: str) -> set[int]:
    """Extract published host ports from `podman/docker ps --format '{{.Ports}}'`."""
    ports: set[int] = set()
    for entry in ports_str.split(","):
        entry = entry.strip()
        if "->" not in entry:
            continue
        host_part = entry.split("->", 1)[0].strip()
        # Handle IPv6 '[::]:8000', IPv4 '0.0.0.0:8000', or bare '8000'
        if host_part.startswith("[") and "]:" in host_part:
            port_part = host_part.rsplit("]:", 1)[1]
        elif ":" in host_part:
            port_part = host_part.rsplit(":", 1)[1]
        else:
            port_part = host_part
        ports.update(_expand_port_token(port_part))
    return ports


def parse_quadlet_publish_port(value: str) -> set[int]:
    """Extract host port(s) from a Quadlet `PublishPort=` line value."""
    raw = value.strip()
    if not raw:
        return set()
    # Strip trailing '/tcp' or '/udp' before splitting host:container
    raw_no_proto = re.sub(r"/(tcp|udp|sctp)$", "", raw, flags=re.IGNORECASE)

    # Formats: [ip]:hostPort:containerPort | ip:hostPort:containerPort | hostPort:containerPort | hostPort
    if raw_no_proto.startswith("["):
        match = re.fullmatch(r"\[[^\]]+\]:([^:]+):.+", raw_no_proto)
        if match:
            return _expand_port_token(match.group(1))
        return set()

    parts = raw_no_proto.split(":")
    if len(parts) == 3:
        # ip:hostPort:containerPort
        return _expand_port_token(parts[1])
    if len(parts) == 2:
        # hostPort:containerPort (or ip::containerPort where parts[1] is empty -> ephemeral)
        return _expand_port_token(parts[0])
    if len(parts) == 1:
        return _expand_port_token(parts[0])
    return set()


def collect_container_ports(
    container_tool: str = "podman",
    only_running: bool = False,
) -> dict[int, list[str]]:
    """Return {host_port: [container_name, ...]} from Podman/Docker."""
    cmd = [container_tool, "ps"]
    if not only_running:
        cmd.append("-a")
    cmd.extend(["--format", "{{.Names}}\t{{.Ports}}"])

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (FileNotFoundError, subprocess.SubprocessError):
        return {}

    if proc.returncode != 0:
        return {}

    mapping: dict[int, list[str]] = defaultdict(list)
    for line in proc.stdout.splitlines():
        if "\t" not in line:
            continue
        name, ports_str = line.split("\t", 1)
        name = name.strip()
        for port in parse_container_host_ports(ports_str):
            if name not in mapping[port]:
                mapping[port].append(name)
    return dict(mapping)


def collect_quadlet_ports(quadlet_dirs: list[Path] | None = None) -> dict[int, list[Path]]:
    """Scan Quadlet `.container` files for `PublishPort=` reservations."""
    dirs = quadlet_dirs if quadlet_dirs is not None else DEFAULT_QUADLET_DIRS
    mapping: dict[int, list[Path]] = defaultdict(list)

    for directory in dirs:
        if not directory.is_dir():
            continue
        try:
            files = sorted(directory.glob("*.container"))
        except OSError:
            continue
        for file_path in files:
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line in content.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or stripped.startswith(";"):
                    continue
                if stripped.lower().startswith("publishport="):
                    val = stripped.split("=", 1)[1]
                    for port in parse_quadlet_publish_port(val):
                        if file_path not in mapping[port]:
                            mapping[port].append(file_path)
    return dict(mapping)


def is_socket_available(port: int, host: str = "127.0.0.1") -> bool:
    """Check whether TCP `port` can be bound without SO_REUSEADDR."""
    ipv4_targets = ["0.0.0.0"]
    if host not in {"0.0.0.0", "::", "", "*"}:
        ipv4_targets.append(host)

    for addr in ipv4_targets:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind((addr, port))
        except OSError:
            return False

    if socket.has_ipv6:
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock6:
                sock6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                sock6.bind(("::", port))
        except OSError as exc:
            # Ignore when host has IPv6 disabled; fail if address/port is actually in use
            import errno

            if exc.errno in {errno.EADDRINUSE, errno.EACCES}:
                return False

    return True


def check_port_conflicts(
    port: int,
    host: str = "127.0.0.1",
    container_tool: str = "podman",
    ignore_container: str | None = None,
    ignore_quadlet: str | None = None,
    quadlet_dirs: list[Path] | None = None,
) -> list[str]:
    """Return human-readable conflict reasons for `port` (empty list means available)."""
    if not (1 <= port <= 65535):
        return [f"Port {port} is outside valid TCP range 1-65535."]

    conflicts: list[str] = []

    quadlet_ports = collect_quadlet_ports(quadlet_dirs=quadlet_dirs)
    for qpath in quadlet_ports.get(port, []):
        if ignore_quadlet and qpath.name == ignore_quadlet:
            continue
        conflicts.append(f"Port {port} is configured in Quadlet unit {qpath}")

    all_containers = collect_container_ports(container_tool=container_tool, only_running=False)
    for cname in all_containers.get(port, []):
        if ignore_container and cname == ignore_container:
            continue
        conflicts.append(f"Port {port} is reserved by container '{cname}' ({container_tool})")

    running_owned = False
    if ignore_container:
        running_containers = collect_container_ports(container_tool=container_tool, only_running=True)
        running_owned = ignore_container in running_containers.get(port, [])

    if not running_owned and not is_socket_available(port, host=host):
        conflicts.append(f"Port {port} is already bound on {host} or wildcard interface")

    return conflicts


def find_available_port(
    start_port: int,
    max_port: int = 65535,
    host: str = "127.0.0.1",
    container_tool: str = "podman",
    ignore_container: str | None = None,
    ignore_quadlet: str | None = None,
    quadlet_dirs: list[Path] | None = None,
) -> int:
    """Scan upward from `start_port` and return the first conflict-free port."""
    for candidate in range(max(1, start_port), min(65535, max_port) + 1):
        if not check_port_conflicts(
            port=candidate,
            host=host,
            container_tool=container_tool,
            ignore_container=ignore_container,
            ignore_quadlet=ignore_quadlet,
            quadlet_dirs=quadlet_dirs,
        ):
            return candidate
    raise RuntimeError(f"No available TCP port found in range {start_port}-{max_port}.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check if a host TCP port is free across sockets, containers, and Quadlet units."
    )
    parser.add_argument("--port", type=int, default=8000, help="Target port to check or start searching from (default: 8000)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host bind address to check (default: 127.0.0.1)")
    parser.add_argument("--find", action="store_true", help="Print the first available port >= --port and exit 0")
    parser.add_argument("--container-tool", type=str, default="podman", help="Container CLI to inspect (default: podman)")
    parser.add_argument("--ignore-container", type=str, default=None, help="Container name allowed to hold this port")
    parser.add_argument("--ignore-quadlet", type=str, default=None, help="Quadlet filename allowed to reserve this port")

    args = parser.parse_args()

    if args.find:
        free_port = find_available_port(
            start_port=args.port,
            host=args.host,
            container_tool=args.container_tool,
            ignore_container=args.ignore_container,
            ignore_quadlet=args.ignore_quadlet,
        )
        print(free_port)
        return 0

    conflicts = check_port_conflicts(
        port=args.port,
        host=args.host,
        container_tool=args.container_tool,
        ignore_container=args.ignore_container,
        ignore_quadlet=args.ignore_quadlet,
    )
    if not conflicts:
        print(f"Port {args.port} is available.")
        return 0

    for reason in conflicts:
        print(f"ERROR: {reason}", file=sys.stderr)
    try:
        suggestion = find_available_port(
            start_port=args.port + 1,
            host=args.host,
            container_tool=args.container_tool,
            ignore_container=args.ignore_container,
            ignore_quadlet=args.ignore_quadlet,
        )
        print(f"Next available port: {suggestion}", file=sys.stderr)
    except RuntimeError:
        pass
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
