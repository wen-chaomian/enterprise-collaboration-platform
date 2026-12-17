"""Run the historical HTTP test fixtures against a real Uvicorn listener.

Only selected by PLATFORM_TEST_TRANSPORT=asgi. It never starts the old HTTP server.
"""
import socket
import threading
import uvicorn

class ASGITestServer:
    def __init__(self, address, handler):
        from asgi import create_app
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(address)
        self.socket.listen(128)
        self.server_address = self.socket.getsockname()
        self.server_port = self.server_address[1]
        self.server = uvicorn.Server(uvicorn.Config(create_app(handler.services, initialize=False, start_workers=False),
            log_level='error', timeout_graceful_shutdown=3))
        self.finished = threading.Event()

    def serve_forever(self):
        try: self.server.run(sockets=[self.socket])
        finally: self.finished.set()

    def shutdown(self):
        self.server.should_exit = True
        self.finished.wait(10)

    def server_close(self): self.socket.close()
