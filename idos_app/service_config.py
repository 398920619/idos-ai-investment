"""Shared settings for the local launchers and browser origin checks."""
import argparse
import os
from pathlib import Path
import socket

ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = 8011


def parse_port(value):
    try:
        port = int(value)
        if not 1 <= port <= 65535:
            raise ValueError
        return port
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError('Port must be an integer from 1 to 65535') from None


def service_url(port):
    return f'http://127.0.0.1:{port}'


def port_available(port):
    # On macOS, SO_REUSEADDR can bind 127.0.0.1 even when another app listens
    # on 0.0.0.0. Check active listeners before allowing TIME_WAIT reuse.
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.5):
            return False
    except OSError:
        pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if os.name != 'nt':
            # Match uvicorn: a previous connection in TIME_WAIT must not block a restart.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False


def local_origins():
    ports = {8000, DEFAULT_PORT}
    if os.environ.get('IDOS_PORT'):
        ports.add(parse_port(os.environ['IDOS_PORT']))
    return [f'http://{host}:{port}' for port in sorted(ports)
            for host in ('127.0.0.1', 'localhost')]
