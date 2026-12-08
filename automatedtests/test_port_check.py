"""Tests for finding ports that are already in use."""

import socket

import pytest

from scene_toolkit.editor.port_check import find_busy_ports, require_free_ports


def test_taken_port_is_reported_and_stops_the_program() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as taken:
        taken.bind(("localhost", 0))
        taken.listen()
        port = taken.getsockname()[1]

        assert find_busy_ports([port]) == [port]
        with pytest.raises(SystemExit, match=f"Port {port} is already in use"):
            require_free_ports([port])


def test_free_port_is_not_reported() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("localhost", 0))
        port = probe.getsockname()[1]

    assert find_busy_ports([port]) == []


def test_port_with_recently_closed_connections_is_free() -> None:
    # A server that closes a connection leaves it lingering on its port for a while.
    # The server allows reusing its port, like Python's HTTP server does.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("localhost", 0))
        server.listen()
        port = server.getsockname()[1]
        with socket.create_connection(("localhost", port)) as client:
            connection, _ = server.accept()
            connection.close()
            client.recv(1)

    assert find_busy_ports([port]) == []
