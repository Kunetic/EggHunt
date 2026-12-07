"""Tests for finding ports that are already in use."""

import socket

import pytest

from egghunt.editor.port_check import find_busy_ports, require_free_ports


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
