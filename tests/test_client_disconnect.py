import asyncio
import socket
import sys
import threading
import types
import unittest
from unittest.mock import AsyncMock, patch

import aiohttp
from aiohttp import web


class _FakeRoutes:
    def get(self, _path):
        return lambda function: function

    post = get
    delete = get


sys.modules["server"] = types.SimpleNamespace(
    PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(routes=_FakeRoutes()))
)

from backend import routes  # noqa: E402
from backend.models import api_provider_backend  # noqa: E402


class ClientDisconnectTests(unittest.IsolatedAsyncioTestCase):
    session_id = "11111111-2222-4333-8444-555555555555"

    def generation_body(self, brief):
        return {
            "session_id": self.session_id,
            "mode": "Reference",
            "creative_brief": brief,
            "duration_seconds": 10,
            "aspect_ratio": "16:9",
            "model_id": "ollama::test-model",
        }

    async def test_a_client_timeout_closes_the_connection_to_a_silent_model_server(self):
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        received, closed = threading.Event(), threading.Event()

        def silent_server():
            connection, _address = listener.accept()
            with connection:
                connection.settimeout(5)
                request = b""
                while not request.endswith(b"}"):
                    request += connection.recv(65536)
                received.set()
                try:
                    if connection.recv(1) == b"":
                        closed.set()
                except OSError:
                    pass

        threading.Thread(target=silent_server, daemon=True).start()
        backend = routes.API_PROVIDER_BACKEND
        connection = api_provider_backend.ApiConnection(
            id="test", preset="custom", base_url=f"http://127.0.0.1:{listener.getsockname()[1]}/v1", api_key="",
            custom_images=False, custom_context_tokens=None,
        )

        def generate(*_args, **_kwargs):
            backend.prepare_request()
            return backend._request_chat_completion_stream(connection, {"model": "m"})

        model = {"id": "m", "name": "m", "family": "api", "format": "API"}
        assembled = {"input": {"duration_seconds": 10, "aspect_ratio": "16:9", "creative_brief": "x"}}
        app = web.Application()
        app.router.add_post("/generate", routes.generate)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/generate"
        plan = {"context_profile": "provider", "kv_cache": "provider", "max_output_tokens": 2048}
        with (
            patch.object(routes, "DISCONNECT_POLL_SECONDS", 0.05),
            patch.object(routes.PeakVRAMMonitor, "start"),
            patch.object(routes.PeakVRAMMonitor, "stop", return_value=0),
            patch.object(routes, "assemble_request", return_value=assembled),
            patch.object(routes, "_resolve_model", new_callable=AsyncMock, return_value=model),
            patch.object(backend, "preflight", return_value=plan),
            patch.object(backend, "generate", side_effect=generate),
        ):
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=0.5)) as client:
                with self.assertRaises(asyncio.TimeoutError):
                    await client.post(url, json=self.generation_body("x"))
            self.assertTrue(received.is_set())
            self.assertTrue(await asyncio.to_thread(closed.wait, 3))
            for _ in range(60):
                if routes.STATE["active_request_id"] is None:
                    break
                await asyncio.sleep(0.05)
        self.assertIsNone(routes.STATE["active_request_id"])

    def test_a_disconnect_does_not_cancel_the_request_of_another_client(self):
        with patch.dict(routes.STATE, {"active_request_id": "other", "cancel_requested": False}):
            self.assertFalse(routes._cancel_active_request([])["cancelled"])
            self.assertFalse(routes.STATE["cancel_requested"])


if __name__ == "__main__":
    unittest.main()
