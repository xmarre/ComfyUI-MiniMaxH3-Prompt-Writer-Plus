"""Reserve a ComfyUI queue turn for one live Writer request.

The turn is held while the prompt worker takes the job from the queue. It does
not reach PromptExecutor: executing any prompt makes Core drop cached outputs
of the previous workflow, including its loaded models.
"""

import asyncio
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

NODE_TYPE = "H3PromptWriterRequest"
EXPIRED = "Expired Writer request. Submit a new request in Prompt Writer."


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
    interrupted: bool = False


_lock = threading.Lock()
_turns = {}


async def acquire(server, request_id, cancelled, cancel, release_models=False):
    queue = server.prompt_queue
    install(queue)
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


def _run_turn(ticket, turn):
    """Block the prompt worker until the Writer request and its cleanup end."""
    from comfy import model_management as mm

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

    while not turn.finished.wait(0.1):
        if turn.interrupted or mm.processing_interrupted():
            turn.interrupted = True
            turn.cancel()
    if not turn.success:
        raise RuntimeError("Writer request stopped. See Prompt Writer for details.")


class _TurnGate:
    """Queue.get that runs Writer turns itself and returns every other job."""

    def __init__(self, queue):
        self.queue = queue
        self.original = queue.get

    def __call__(self, *args, **kwargs):
        entry = self.original(*args, **kwargs)
        if entry is None:
            return None
        item, item_id = entry
        if not _is_writer_prompt(item[2]):
            return entry
        # Expired and replayed jobs also stay away from the executor.
        with _lock:
            turn = _turns.get(item[1])
        self._hold(item_id, item[1], turn)
        # Let the worker process its flags and garbage collection between turns.
        return None

    def _hold(self, item_id, ticket, turn):
        from comfy import model_management as mm

        queue = self.queue
        messages = [_message("execution_start", ticket)]
        # Newer Core routes interrupts to executor runs. A held turn has none.
        original = getattr(queue, "interrupt_prompt", None)

        def interrupt(prompt_id=None):
            if turn is not None and prompt_id in (None, ticket):
                turn.interrupted = True
            if prompt_id != ticket:
                original(prompt_id)

        mm.interrupt_current_processing(False)
        if original is not None:
            queue.interrupt_prompt = interrupt
        success = False
        try:
            if turn is None:
                raise RuntimeError(EXPIRED)
            _run_turn(ticket, turn)
            success = True
            messages.append(_message("execution_success", ticket))
        except Exception as exc:
            if turn is not None and turn.interrupted:
                messages.append(_message("execution_interrupted", ticket))
            else:
                messages.append(_message("execution_error", ticket, node_id="1", node_type=NODE_TYPE,
                                         exception_type=type(exc).__name__, exception_message=str(exc),
                                         traceback=[]))
        finally:
            if original is not None:
                queue.interrupt_prompt = original
            mm.interrupt_current_processing(False)
            queue.task_done(
                item_id, {"outputs": {}, "meta": {}},
                status=type(queue).ExecutionStatus("success" if success else "error", success, messages),
                process_item=lambda item: item[:5] + item[6:],
            )


def _message(event, ticket, **data):
    return event, {"prompt_id": ticket, **data, "timestamp": int(time.time() * 1000)}


def _is_writer_prompt(prompt):
    return len(prompt) == 1 and all(node.get("class_type") == NODE_TYPE for node in prompt.values())


def install(queue):
    """Hold Writer turns at this queue. Call before Core starts its prompt worker."""
    if queue is not None and not isinstance(queue.get, _TurnGate):
        queue.get = _TurnGate(queue)


class WriterRequest:
    """Node type of Writer jobs. The queue hand-off normally runs them first."""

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
            raise RuntimeError(EXPIRED)
        # Only reached if another extension replaced the queue hand-off.
        logging.warning("[Prompt Writer] Writer job ran as a workflow. ComfyUI can drop cached models.")
        try:
            _run_turn(ticket, turn)
        finally:
            mm.throw_exception_if_processing_interrupted()
        return ()
