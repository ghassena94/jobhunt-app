"""Independent review 2 — DNS rebinding against the posting fetcher: the host name was checked with
one DNS answer and the connection was then made with another one, so a name that first answers with
a public address and then with 127.0.0.1 reached a service on this machine. S10, with a listener on
the loopback interface standing in for that service (nothing leaves the machine)."""
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from jobhunt.posting import PostingBlocked, fetch_posting
import jobhunt.posting.fetch as fetch_module

PUBLIC_IP = "93.184.216.34"
SECRET = "internal admin page " * 40


@pytest.fixture
def local_service():
    """Something that listens on this machine only and counts who asks."""
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            body = f"<html><body><p>{SECRET}</p></body></html>".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1], hits
    server.shutdown()
    server.server_close()


def test_a_name_that_answers_private_at_connect_time_is_not_connected_to(local_service, monkeypatch):
    port, hits = local_service
    answers = iter([[PUBLIC_IP], ["127.0.0.1"], ["127.0.0.1"]])           # the check sees a public address, the connect does not

    def rebinding(host):
        assert host == "rebind.example"
        return next(answers)

    # what the operating system would answer when the connection is made
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **kw: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))])
    with pytest.raises(PostingBlocked, match="local and private addresses are not fetched"):
        fetch_posting(f"http://rebind.example:{port}/admin", resolve=rebinding)
    assert hits == []


class Recorder:
    def __init__(self):
        self.connections = []

    def connect_tcp(self, host, port, **kw):
        self.connections.append((host, port))
        return "stream"


def test_the_connection_goes_to_the_address_that_was_checked():
    inner = Recorder()
    backend = fetch_module.VettedBackend(lambda host: [PUBLIC_IP], inner=inner)
    assert backend.connect_tcp("jobs.example", 443, timeout=5) == "stream"
    assert inner.connections == [(PUBLIC_IP, 443)]


@pytest.mark.parametrize("answer", [["10.0.0.5"], [PUBLIC_IP, "127.0.0.1"], ["::1"], ["169.254.169.254"], []])
def test_no_connection_when_any_answer_is_not_public(answer):
    inner = Recorder()
    with pytest.raises(PostingBlocked):
        fetch_module.VettedBackend(lambda host: answer, inner=inner).connect_tcp("jobs.example", 443)
    assert inner.connections == []


def test_an_address_written_in_the_link_is_checked_at_connect_time_too():
    inner = Recorder()
    backend = fetch_module.VettedBackend(lambda host: pytest.fail("an address is not looked up"), inner=inner)
    backend.connect_tcp(PUBLIC_IP, 80)
    with pytest.raises(PostingBlocked):
        backend.connect_tcp("127.0.0.1", 80)
    with pytest.raises(PostingBlocked):
        backend.connect_unix_socket("/var/run/docker.sock")
    assert inner.connections == [(PUBLIC_IP, 80)]
