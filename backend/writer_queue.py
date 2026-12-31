"""Reserve a synchronous ComfyUI execution turn for one live Writer request."""

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

NODE_TYPE = "H3PromptWriterRequest"


class QueueCancelled(Exception):
    pass


@dataclass
class _Turn:
    queue: object
    cancel: Callable[[], object]
    release_models: bool
    started: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    error: str = ""
    success: bool = False


_lock = threading.Lock()
_turns = {}


async def acquire(server, request_id, cancelled, cancel, release_models=False):
    queue = server.prompt_queue
    turn = _Turn(queue, cancel, release_models)
    with _lock:
        _turns[request_id] = turn

    # Allocate the normal tail priority on the server loop, just like /prompt.
    number = server.number
    server.number += 1
    prompt = {"1": {"class_type": NODE_TYPE, "inputs": {"ticket": request_id},
                    "_meta": {"title": "H3 Prompt Writer"}}}
    queue.put((number, request_id, prompt, {"create_time": int(time.time() * 1000)}, ["1"], {}))
    while not turn.started.is_set():
        if cancelled():
            raise QueueCancelled
        # A clear/delete or an executor failure before the node runs has no
        # completion callback. Inspect both lists in a single queue snapshot.
        running, pending = queue.get_current_queue_volatile()
        if not any(item[1] == request_id for items in (running, pending) for item in items):
            raise QueueCancelled
        await asyncio.sleep(0.1)
    if turn.error:
        raise RuntimeError(turn.error)
    if cancelled():
        raise QueueCancelled


def finish(request_id, success):
    with _lock:
        turn = _turns.pop(request_id, None)
    if turn is not None:
        turn.success = success
        turn.finished.set()
        if not turn.started.is_set():
            turn.queue.delete_queue_item(lambda item: item[1] == request_id)


class WriterRequest:
    """Only the live HTTP handler owns the payload and receives the result."""

    CATEGORY = "H3 Prompt Writer"
    DEPRECATED = True  # Internal job, hidden from normal node search.
    OUTPUT_NODE = True
    RETURN_TYPES = ()
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"ticket": ("STRING", {})}}

    def run(self, ticket):
        from comfy_execution.utils import get_executing_context
        from comfy import model_management as mm

        with _lock:
            turn = _turns.get(ticket)
        if turn is None or getattr(get_executing_context(), "prompt_id", None) != ticket:
            raise RuntimeError("Expired Writer request. Submit a new request in Prompt Writer.")

        try:
            if turn.release_models and mm.loaded_models():
                running, _ = turn.queue.get_current_queue_volatile()
                if any(item[1] != ticket for item in running):
                    raise RuntimeError("Cannot release models while another workflow is active.")
                mm.unload_all_models()
        except Exception as exc:
            turn.error = str(exc) or "ComfyUI model release failed."
            raise
        finally:
            turn.started.set()

        # Keep the executor turn through cancellation and native worker cleanup.
        # An async node would allow the next render to start during inference.
        while not turn.finished.wait(0.1):
            if mm.processing_interrupted():
                turn.cancel()
        mm.throw_exception_if_processing_interrupted()
        if not turn.success:
            raise RuntimeError("Writer request stopped. See Prompt Writer for details.")
        return ()
