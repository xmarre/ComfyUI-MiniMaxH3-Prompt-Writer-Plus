import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from backend import briefs


class BriefTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        def filepath(request, filename):
            path = Path(directory.name) / request.headers.get("comfy-user", "default") / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            return path

        manager = SimpleNamespace(get_request_user_filepath=filepath)
        server = SimpleNamespace(PromptServer=SimpleNamespace(instance=SimpleNamespace(user_manager=manager)))
        modules = patch.dict(sys.modules, server=server)
        modules.start()
        self.addCleanup(modules.stop)
        routes = web.RouteTableDef()
        briefs.register(routes, "/h3studio")
        app = web.Application()
        app.add_routes(routes)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.path = "/h3studio/briefs"
        self.data = {"name": "Straße", "creative_brief": "  [[ACTION]]\n<Picture 1>  "}

    async def create(self):
        response = await self.client.post(self.path, json=self.data)
        self.assertEqual(response.status, 200)
        return await response.json()

    async def test_selection_isolation_and_conflicts(self):
        item = await self.create()
        url = self.path + "/" + item["id"]
        self.assertEqual((await self.client.get(url, headers={"comfy-user": "other"})).status, 404)
        request = SimpleNamespace(headers={})
        selection = {"brief_id": item["id"], "brief_revision": 1}
        body = selection.copy()
        await briefs.resolve(request, body)
        self.assertEqual(body["creative_brief"], self.data["creative_brief"])
        for invalid in [body, dict(selection, mode="Music3"), {"brief_revision": 1}]:
            with self.assertRaises(briefs.BriefError):
                await briefs.resolve(request, invalid)
        responses = await asyncio.gather(*[
            self.client.post(url, json=dict(self.data, revision=1, name=name)) for name in ("One", "Two")
        ])
        self.assertEqual(sorted(r.status for r in responses), [200, 409])
        with self.assertRaises(briefs.BriefError) as caught:
            await briefs.resolve(request, selection)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual((await self.client.delete(url, json={"revision": 1})).status, 409)
        self.assertEqual((await self.client.delete(url, json={"revision": 2})).status, 200)
        self.assertEqual((await self.client.get(url)).status, 404)

    async def test_literal_search_paging_and_limits(self):
        await self.create()
        self.assertEqual((await self.client.post(self.path, json=dict(self.data, name="STRASSE"))).status, 409)
        for i in range(28):
            self.data = {"name": f"B{i:02}", "creative_brief": "🐈" * 3999 + "%_"}
            await self.create()
        self.data["creative_brief"] += "a"
        self.assertEqual((await self.client.post(self.path, json=self.data)).status, 400)
        for query in ["?limit=101", "?offset=-1", "?sort=x"]:
            self.assertEqual((await self.client.get(self.path + query)).status, 400)
        page = await (await self.client.get(self.path, params={"q": "%_ b", "offset": 25, "sort": "name"})).json()
        self.assertEqual(page["total"], 28)
        self.assertEqual([r["name"] for r in page["items"]], ["B25", "B26", "B27"])
        self.assertNotIn("creative_brief", page["items"][0])
        self.assertEqual(len(page["items"][0]["preview"]), 120)
