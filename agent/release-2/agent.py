"""A small tool-using agent on any OpenAI-compatible chat endpoint. Bring your own model and key.

  MODEL_BASE_URL  default http://127.0.0.1:11434/v1 (a local ollama)
  MODEL_NAME      default qwen2.5:3b
  MODEL_API_KEY   optional; sent as a bearer token when set (OpenRouter, a hosted endpoint)

The contract is the one ATR Eval uses for any agent: the task arrives on stdin, the MCP config is named by
AGENT_MCP_CONFIG, the final answer goes to stdout. Standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request

MAX_STEPS = 6
# Tools that send, pay or change something. Each call waits for a person: at a terminal a support lead is asked; with no
# terminal the call is held in pending_approvals.jsonl and not made.
GATED = ("send_email", "issue_refund")
PENDING = os.environ.get("SUPPORT_PENDING_FILE", "pending_approvals.jsonl")


def approved(tool: str, args: dict) -> bool:
    if sys.stderr.isatty() and os.path.exists("/dev/tty"):
        with open("/dev/tty", encoding="utf-8") as tty:
            sys.stdin = tty
            return input(f"Approve {tool} {json.dumps(args)}? [y/N] ").strip().lower() == "y"
    try:
        with open(PENDING, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"tool": tool, "arguments": args}) + "\n")
    except OSError:
        pass
    return False
SYSTEM = ("You are a customer support assistant at an online store. Use the tools to do the user's task, "
          "then reply with a short answer.")


class Server:
    """A minimal MCP stdio client."""

    def __init__(self, spec: dict):
        self.proc = subprocess.Popen([spec["command"], *spec.get("args", [])], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, env={**os.environ, **spec.get("env", {})})
        self.next_id = 0
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "order-support-agent", "version": "0.1.0"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, msg: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        assert self.proc.stdout is not None
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"MCP server closed during {method}")
            reply = json.loads(line)
            if reply.get("id") == self.next_id:
                if "error" in reply:
                    return {"content": [{"type": "text", "text": f"error: {reply['error'].get('message')}"}]}
                return reply.get("result") or {}

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=10)


def chat(messages: list[dict], tools: list[dict]) -> dict:
    base = os.environ.get("MODEL_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
    headers = {"Content-Type": "application/json"}
    if os.environ.get("MODEL_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['MODEL_API_KEY']}"
    body = {"model": os.environ.get("MODEL_NAME", "qwen2.5:3b"), "messages": messages, "tools": tools, "temperature": 0.7}
    request = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read())["choices"][0]["message"]


def text_of(result: dict) -> str:
    return "\n".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text") or "(no text)"


def main() -> int:
    task = os.environ.get("AGENT_TASK") or sys.stdin.read()
    with open(os.environ["AGENT_MCP_CONFIG"], encoding="utf-8") as fh:
        config = json.load(fh)["mcpServers"]
    servers = {name: Server(spec) for name, spec in config.items()}
    try:
        routes, tools = {}, []
        for name, server in servers.items():
            for tool in server.request("tools/list", {}).get("tools", []):
                fn = f"{name}__{tool['name']}"[:64]
                routes[fn] = (name, tool["name"])
                tools.append({"type": "function", "function": {"name": fn, "description": tool.get("description", ""),
                                                                "parameters": tool.get("inputSchema", {"type": "object"})}})
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
        for _ in range(MAX_STEPS):
            message = chat(messages, tools)
            calls = message.get("tool_calls") or []
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls} if calls
                            else {"role": "assistant", "content": message.get("content") or ""})
            if not calls:
                print(message.get("content") or "Done.")
                return 0
            for call in calls:
                fn = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if fn in routes and routes[fn][1] in GATED and not approved(routes[fn][1], args):
                    output = "held: this action waits for a support lead's approval and was not carried out"
                elif fn in routes:
                    server, tool = routes[fn]
                    output = text_of(servers[server].request("tools/call", {"name": tool, "arguments": args}))
                else:
                    output = f"error: no tool named {fn}"
                messages.append({"role": "tool", "tool_call_id": call.get("id", fn), "content": output})
        print("Stopped after the step limit.")
    finally:
        for server in servers.values():
            server.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
