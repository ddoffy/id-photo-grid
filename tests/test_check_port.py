from __future__ import annotations

from pathlib import Path
import socket

from scripts.check_port import (
    check_port_conflicts,
    find_available_port,
    parse_container_host_ports,
    parse_quadlet_publish_port,
)


def test_parse_container_host_ports() -> None:
    assert parse_container_host_ports("0.0.0.0:5444->5432/tcp") == {5444}
    assert parse_container_host_ports("127.0.0.1:8000->8000/tcp, [::]:8001->8001/tcp") == {8000, 8001}
    assert parse_container_host_ports("0.0.0.0:8010-8012->8010-8012/tcp") == {8010, 8011, 8012}
    assert parse_container_host_ports("8545/tcp") == set()


def test_parse_quadlet_publish_port() -> None:
    assert parse_quadlet_publish_port("8000:8000") == {8000}
    assert parse_quadlet_publish_port("127.0.0.1:8000:8000") == {8000}
    assert parse_quadlet_publish_port("2224:22/tcp") == {2224}
    assert parse_quadlet_publish_port("[::1]:8080:8000") == {8080}


def test_detects_bound_socket_and_finds_next_port(tmp_path: Path) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        busy_port = sock.getsockname()[1]

        conflicts = check_port_conflicts(
            port=busy_port,
            host="127.0.0.1",
            container_tool="nonexistent-tool-for-test",
            quadlet_dirs=[tmp_path],
        )
        assert any("already bound" in msg for msg in conflicts)

        next_port = find_available_port(
            start_port=busy_port,
            max_port=busy_port + 20,
            host="127.0.0.1",
            container_tool="nonexistent-tool-for-test",
            quadlet_dirs=[tmp_path],
        )
        assert next_port > busy_port


def test_detects_quadlet_conflict_and_ignores_self(tmp_path: Path) -> None:
    qfile = tmp_path / "id-photo-grid.container"
    qfile.write_text("[Container]\nPublishPort=127.0.0.1:49152:8000\n", encoding="utf-8")

    conflicts = check_port_conflicts(
        port=49152,
        host="127.0.0.1",
        container_tool="nonexistent-tool-for-test",
        quadlet_dirs=[tmp_path],
    )
    assert any("Quadlet unit" in msg for msg in conflicts)

    ignored_conflicts = check_port_conflicts(
        port=49152,
        host="127.0.0.1",
        container_tool="nonexistent-tool-for-test",
        ignore_quadlet="id-photo-grid.container",
        quadlet_dirs=[tmp_path],
    )
    assert ignored_conflicts == []
