"""Checks that network ports are free before a program starts using them.

Without this check, a port that's already taken (for example by a viewer
that is still running) makes the program stop with an unclear error.
"""

import socket


def find_busy_ports(ports: list[int]) -> list[int]:
    """Return the ports on this computer that another program is already using."""

    busy = []
    for port in ports:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            # Connections closed in the last minute linger on the port for a while.
            # They don't stop a new server from starting, so the check ignores them too.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("localhost", port))
            except OSError:
                busy.append(port)

    return busy


def require_free_ports(ports: list[int]) -> None:
    """Stop the program with a clear message when any of the ports is already in use."""

    busy = find_busy_ports(ports)
    if busy:
        names = ", ".join(str(port) for port in busy)
        raise SystemExit(
            f"Port {names} is already in use. Is another editor or viewer still running? "
            "Stop it with Ctrl+C in its terminal, or choose other ports."
        )
