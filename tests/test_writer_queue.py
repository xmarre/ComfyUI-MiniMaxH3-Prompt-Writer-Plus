import asyncio
import sys
import time
import types
import unittest
from typing import NamedTuple
from unittest.mock import MagicMock, patch

from backend import writer_queue


class _Queue:
    class ExecutionStatus(NamedTuple):
        status_str: str
        completed: bool
        messages: list

    def __init__(self):
        self.pending, self.running, self.history = [], {}, {}
        self.forwarded = []
        self.interrupt_prompt = self.forwarded.append

    def put(self, item):
        self.pending.append(item)

    def get(self, timeout=None):
        if not self.pending:
            return None
        item = self.pending.pop(0)
        self.running[item[0]] = item
        return item, item[0]

    def get_current_queue_volatile(self):
        return list(self.running.values()), list(self.pending)

    def delete_queue_item(self, match):
        self.pending = [item for item in self.pending if not match(item)]

    def task_done(self, item_id, result, status, process_item=None):
        item = process_item(self.running.pop(item_id))
        self.history[item[1]] = {"prompt": item, "status": status, **result}


class WriterQueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.queue = _Queue()
        self.server = types.SimpleNamespace(prompt_queue=self.queue, number=0)
        self.mm = MagicMock()
        self.mm.processing_interrupted.return_value = False
        self.mm.loaded_models.return_value = ["h3"]
        patcher = patch.dict(sys.modules, {"comfy": types.SimpleNamespace(model_management=self.mm)})
        patcher.start()
        self.addCleanup(patcher.stop)
        writer_queue.install(self.queue)

    async def start(self, ticket, **options):
        """Queue a request, then take it the way Core's prompt worker does."""
        self.cancel = MagicMock()
        request = asyncio.create_task(
            writer_queue.acquire(self.server, ticket, lambda: False, self.cancel, **options))
        await asyncio.sleep(0)
        worker = asyncio.create_task(asyncio.to_thread(self.queue.get, timeout=0))
        await asyncio.wait_for(request, 2)
        return worker

    async def test_turn_never_reaches_the_executor_or_releases_models(self):
        worker = await self.start("w1")
        self.assertFalse(worker.done())
        writer_queue.finish("w1", True)
        self.assertIsNone(await asyncio.wait_for(worker, 2))
        self.mm.unload_all_models.assert_not_called()
        entry = self.queue.history["w1"]
        self.assertEqual(entry["status"].status_str, "success")
        self.assertEqual(len(entry["prompt"]), 5)
        self.assertFalse(self.queue.running)

    async def test_release_happens_in_the_turn_only_when_requested(self):
        self.mm.unload_all_models.assert_not_called()
        worker = await self.start("w1", release_models=True)
        self.mm.unload_all_models.assert_called_once_with()
        writer_queue.finish("w1", True)
        await asyncio.wait_for(worker, 2)

    async def test_interrupt_reaches_the_turn_and_restores_the_core_handler(self):
        core_handler = self.queue.interrupt_prompt
        worker = await self.start("w1")
        self.queue.interrupt_prompt("other")
        self.assertEqual(self.queue.forwarded, ["other"])
        await asyncio.sleep(0.25)
        self.cancel.assert_not_called()
        self.queue.interrupt_prompt("w1")
        deadline = time.monotonic() + 2
        while not self.cancel.called and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        self.cancel.assert_called()
        writer_queue.finish("w1", False)
        await asyncio.wait_for(worker, 2)
        status = self.queue.history["w1"]["status"]
        self.assertEqual((status.status_str, status.messages[-1][0]), ("error", "execution_interrupted"))
        self.assertIs(self.queue.interrupt_prompt, core_handler)
        self.assertEqual(self.mm.interrupt_current_processing.call_args.args, (False,))

    def test_replayed_job_is_rejected_without_execution(self):
        prompt = {"1": {"class_type": writer_queue.NODE_TYPE, "inputs": {"ticket": "gone"}}}
        self.queue.put((1, "replay", prompt, {}, ["1"], {}))
        self.assertIsNone(self.queue.get())
        event, data = self.queue.history["replay"]["status"].messages[-1]
        self.assertEqual(event, "execution_error")
        self.assertIn("Expired", data["exception_message"])

    def test_workflows_pass_through_and_install_is_idempotent(self):
        gate = self.queue.get
        writer_queue.install(self.queue)
        self.assertIs(self.queue.get, gate)
        self.assertIsNone(self.queue.get(timeout=0))
        item = (1, "render", {"1": {"class_type": "KSampler", "inputs": {}}}, {}, ["1"], {})
        self.queue.put(item)
        self.assertEqual(self.queue.get(), (item, 1))
        self.assertIn(1, self.queue.running)


if __name__ == "__main__":
    unittest.main()
