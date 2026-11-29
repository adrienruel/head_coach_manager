"""
Test du démarrage du serveur : si le port est déjà pris (ancien serveur resté ouvert), un autre port libre est utilisé.
    python -m unittest Tests.test_server_port -v
"""
import os
import socket
import sys
import unittest
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import server  # noqa: E402


class Bind(unittest.TestCase):
    def free_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def test_free_port_is_used_as_is(self):
        port = self.free_port()
        srv, used = server.bind(port, BaseHTTPRequestHandler)
        srv.server_close()
        self.assertEqual(used, port)

    def test_busy_port_falls_back_to_the_next_one(self):
        port = self.free_port()
        first, _ = server.bind(port, BaseHTTPRequestHandler)
        try:
            second, used = server.bind(port, BaseHTTPRequestHandler)
            second.server_close()
            self.assertGreater(used, port)
        finally:
            first.server_close()

    def test_gives_up_with_a_clear_error_when_nothing_is_free(self):
        port = self.free_port()
        first, _ = server.bind(port, BaseHTTPRequestHandler)
        try:
            with self.assertRaises(OSError) as ctx:
                server.bind(port, BaseHTTPRequestHandler, tries=1)
            self.assertIn("Aucun port libre", str(ctx.exception))
        finally:
            first.server_close()


if __name__ == "__main__":
    unittest.main()
