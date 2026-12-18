"""The brain: asks the quickest AI first and switches when one fails or stalls.

NVIDIA, Gemini and Ollama all speak the OpenAI chat format, so one loop serves
them all. To add a provider, add a line in _providers().
"""
import inspect
import json
import os
import queue
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI

import hooks
from brain.prompts import SYSTEM_PROMPT
from tools import ALL_TOOLS
from tools import history
from tools.general import hide_secrets, load_memory

load_dotenv()

TOOLS = {f.__name__: f for f in ALL_TOOLS}
HEAD_START = float(os.getenv("HEAD_START", "2"))  # seconds before a second AI is asked too
COOLDOWN = 60      # seconds to skip a provider after it fails
MAX_STEPS = 10     # tool rounds per request
MAX_HISTORY = 40   # messages kept


@dataclass
class Provider:
    name: str
    model: str
    client: OpenAI
    extra: dict = field(default_factory=dict)
    down_until: float = 0
    speed: float = 3.0  # typical seconds to answer, updated with every reply


def _providers() -> list[Provider]:
    found = []

    def add(name, model, url, key, timeout, **extra):
        found.append(Provider(name, model, OpenAI(base_url=url, api_key=key, timeout=timeout, max_retries=0), extra))

    if key := os.getenv("GEMINI_API_KEY"):
        models = [os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
                  os.getenv("GEMINI_BACKUP_MODEL", "gemini-3.5-flash-lite")]
        for model in dict.fromkeys(models):
            add("Gemini", model, "https://generativelanguage.googleapis.com/v1beta/openai/", key, 12,
                reasoning_effort="minimal")
    if key := os.getenv("NVIDIA_API_KEY"):
        add("NVIDIA", os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
            "https://integrate.api.nvidia.com/v1", key, 12)
    add("Ollama", os.getenv("OLLAMA_MODEL", "qwen3.5:4b"), "http://127.0.0.1:11434/v1", "ollama", 60,
        reasoning_effort="none")  # no silent thinking: it makes spoken replies slow
    found[0].speed = 1.0  # a first guess, until real timings come in
    return found


def _schema(func) -> dict:
    """Describe a Python function to the model, from its docstring and type hints."""
    params = inspect.signature(func).parameters
    types = {str: "string", float: "number", int: "integer", bool: "boolean"}
    return {"type": "function", "function": {
        "name": func.__name__, "description": func.__doc__,
        "parameters": {"type": "object",
                       "properties": {n: {"type": types[p.annotation]} for n, p in params.items()},
                       "required": [n for n, p in params.items() if p.default is p.empty]}}}


def _run_tool(call: dict) -> str:
    hooks.activity(call["function"]["name"].replace("_", " "))
    try:
        return hide_secrets(str(TOOLS[call["function"]["name"]](**json.loads(call["function"]["arguments"] or "{}"))))
    except Exception as e:
        return f"Tool failed: {type(e).__name__}: {e}"


def _fit(message: dict, gemini: bool) -> dict:
    """Tool calls carry a private Gemini field. Others may reject it, and Gemini wants it even on
    calls another AI made, for which Google documents this placeholder."""
    if not message.get("tool_calls"):
        return message
    calls = []
    for call in message["tool_calls"]:
        call = {k: v for k, v in call.items() if k != "extra_content" or gemini}
        if gemini:
            call.setdefault("extra_content", {"google": {"thought_signature": "skip_thought_signature_validator"}})
        calls.append(call)
    return {**message, "tool_calls": calls}


class Brain:
    def __init__(self):
        self.providers = _providers()
        self.schemas = [_schema(f) for f in ALL_TOOLS]
        self.history = []
        self.earlier = history.recent()  # from before this start
        self.active = ""  # which AI answered last

    def complete(self, messages: list, gemini_only: bool = False, **kwargs) -> dict:
        """Get one reply. Whoever has been quickest lately is asked first. If it is slow this time,
        the next one is asked as well and the first answer wins. The offline model is the last resort."""
        choices = [p for p in self.providers if p.name == "Gemini" or not gemini_only]
        waiting = [p for p in choices if p.down_until < time.time()] or choices
        waiting = sorted(waiting, key=lambda p: (p.name == "Ollama", p.speed))
        answers, running = queue.Queue(), 0

        def ask(p: Provider):
            began = time.time()
            try:
                sent = [_fit(m, p.name == "Gemini") for m in messages]
                reply = p.client.chat.completions.create(model=p.model, messages=sent, **p.extra, **kwargs)
                p.speed += 0.3 * (time.time() - began - p.speed)
                answers.put((p, reply.choices[0].message.model_dump(exclude_none=True), None))
            except Exception as e:
                answers.put((p, None, e))

        while waiting or running:
            if waiting and (not running or waiting[0].name != "Ollama"):
                threading.Thread(target=ask, args=(waiting.pop(0),), daemon=True).start()
                running += 1
            try:
                more = waiting and waiting[0].name != "Ollama"
                p, message, error = answers.get(timeout=HEAD_START if more else None)
            except queue.Empty:
                continue  # slow: ask the next one too
            running -= 1
            if message is not None:
                self.active = f"{p.name} ({p.model.split('/')[-1]})"
                return message
            p.down_until = time.time() + COOLDOWN
            print(f"[brain] {p.name} ({p.model}) failed, trying the next one: {str(error)[:120]}")
        raise ConnectionError("no provider answered")

    def ask(self, text: str) -> str:
        system = {"role": "system", "content":
                  f"{SYSTEM_PROMPT}\n\nRight now it is {datetime.now():%A %d %B %Y, %H:%M:%S}."
                  f"\n\nSaved facts about the user:\n{load_memory() or '(none yet)'}"
                  f"\n\nEarlier conversations, already finished:\n{self.earlier or '(none yet)'}"}
        start = len(self.history)
        self.history.append({"role": "user", "content": text})
        answer = "That took too many steps, sir, so I stopped."
        try:
            for _ in range(MAX_STEPS):
                msg = self.complete([system] + self.history, tools=self.schemas)
                calls = msg.get("tool_calls") or []
                content = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.S).strip()
                if not calls:
                    answer = content or "Done."
                    break
                self.history.append({"role": "assistant", "content": content, "tool_calls": calls})
                for call in calls:
                    self.history.append({"role": "tool", "tool_call_id": call["id"], "content": _run_tool(call)})
        except ConnectionError:
            del self.history[start:]
            return "I can't reach any of my brains right now, sir."
        if answer.strip(" .").lower() in ("[silent]", "silent"):  # not meant for her
            del self.history[start:]
            return ""
        self.history.append({"role": "assistant", "content": answer})
        while len(self.history) > MAX_HISTORY or (self.history and self.history[0]["role"] != "user"):
            self.history.pop(0)
        return answer
