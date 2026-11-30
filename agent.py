"""Our own loop: the second host for server.py (plan.md, "Week 10: the agent"). No agent framework.

    set -a; . ./.env; set +a                       # OPENROUTER_API_KEY in this terminal
    python3 agent.py "Do we have listing images of a ceramic mug? If not, request 2 new ones: ..." --approve
    python3 agent.py "..." --model xiaomi/mimo-v2.6-flash
    python3 agent.py "..." --max-steps 1           # trip the step cap on purpose
    python3 agent.py "..." --max-cost 0.00001      # trip the cost cap on purpose

The tools come from the server (list_tools); nothing is imported from server.py. The model only
asks. Every decision below is an `if` in this file, and each way a run ends is marked:
    answer  - the model replied with no tool call (the only ending the model controls)
    steps   - the step cap
    cost    - the cost cap, checked before every billed call
    repeat  - the same failed or denied call twice
`run` returns {"answer", "stopped_by", "steps", "cost", "trace"}. The trace prints to stderr.
"""
import argparse
import asyncio
import json
import os
import pathlib
import sys

from mcp import Client, StdioServerParameters

HERE = pathlib.Path(__file__).parent
REASONING = {"xiaomi/mimo-v2.6-flash": {"enabled": False}}   # hidden reasoning empties its replies
SYSTEM = ("You help a seller get product listing images, using only the tools provided. Answer only "
          "from what the tools return. Use only the brief details the seller gave; never invent any. "
          "If a tool reports an error, change something or say plainly that it failed; never repeat "
          "the same call. If a call is denied, say it was not done. End with two or three plain sentences.")
READ_ONLY = {"find_images"}       # DECISION 1: every tool NOT named here needs a person's yes
MAX_CALLS, MAX_RESULT = 8, 4000   # tool calls run per reply; characters kept per result
UNKNOWN_COST = 0.01               # charged when a reply reports no cost, so the cost cap still ends the run


def ask(llm, model, messages, tools):
    """One billed call. Returns (message, cost in dollars)."""
    kwargs = {"model": model, "messages": messages, "tools": tools, "max_tokens": 1500}
    if model in REASONING:
        kwargs["reasoning"] = REASONING[model]
    c = llm.chat.send(**kwargs)
    cost = getattr(getattr(c, "usage", None), "cost", None)
    if cost is None:                   # no cost reported is not the same as free
        print(f"warning: the reply reported no cost; charging ${UNKNOWN_COST}", file=sys.stderr)
        cost = UNKNOWN_COST
    return c.choices[0].message, cost


async def run(task: str, model: str, server, llm=None, *, max_steps=6, max_cost=0.02, approve=None) -> dict:
    """`server` is anything mcp.Client accepts (stdio parameters, a URL, or a server object in tests).
    `approve` is a function (name, args) -> bool, or None when nobody is there to ask."""
    if llm is None:
        from openrouter import OpenRouter
        llm = OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])
    trace, cost, failed = [], 0.0, set()

    def note(**entry):
        trace.append(entry)
        parts = (f"{k}={str(v)[:160]!r}" if isinstance(v, str) else f"{k}={v}" for k, v in entry.items())
        print("  ".join(parts), file=sys.stderr)

    def done(answer, stopped_by, step):
        return {"answer": answer, "stopped_by": stopped_by, "steps": step, "cost": round(cost, 6),
                "trace": trace}

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
    async with Client(server) as mcp:
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in (await mcp.list_tools()).tools]           # discovered, never imported

        for step in range(1, max_steps + 1):
            if cost >= max_cost:                                    # ENDS: cost cap, before every billed call
                return done(f"I stopped: this task reached its ${max_cost} budget.", "cost", step - 1)
            msg, c = ask(llm, model, messages, tools)
            cost += c
            if not msg.tool_calls:                                  # ENDS: answer (the model's choice)
                note(step=step, answer=(msg.content or "").strip())
                return done((msg.content or "").strip(), "answer", step)
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": tc.id, "type": "function",
                                             "function": {"name": tc.function.name,
                                                          "arguments": tc.function.arguments}}
                                            for tc in msg.tool_calls]})
            for i, tc in enumerate(msg.tool_calls):
                name, raw = tc.function.name, tc.function.arguments or "{}"
                if (name, raw) in failed:                           # ENDS: repeat (DECISION 2)
                    note(step=step, tool=name, arguments=raw, result="REPEAT: stopped")
                    return done(f"I stopped: {name} failed or was denied and was asked for again unchanged.",
                                "repeat", step)
                try:
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        raise TypeError("the arguments must be a JSON object")
                    if i >= MAX_CALLS:
                        text = f"NOT RUN: more than {MAX_CALLS} tool calls in one reply. Ask again next step."
                    elif name not in READ_ONLY and not (approve and approve(name, args)):    # DECISION 1
                        text = "DENIED: a person did not approve this call. It was not done; do not retry."
                    else:
                        result = await mcp.call_tool(name, args)
                        text = result.content[0].text if result.content else ""
                        if len(text) > MAX_RESULT:
                            text = text[:MAX_RESULT] + " ...[truncated]"
                        if result.is_error:
                            text = "ERROR: " + text
                except (json.JSONDecodeError, TypeError) as e:
                    text = f"ERROR: bad arguments: {e}"
                if text.startswith(("ERROR", "DENIED")):                # DECISION 2: remember what failed
                    failed.add((name, raw))
                note(step=step, tool=name, arguments=raw, result=text)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})
        return done(f"I stopped: the step limit ({max_steps}) was reached before the task was finished.",
                    "steps", max_steps)                             # ENDS: step cap


def ask_person(name, args) -> bool:
    """The host's gate: a person reads the exact arguments and types y. Anything else is a no."""
    try:
        answer = input(f"\nThe agent wants to run {name}({json.dumps(args)}). Allow? [y/N] ")
    except EOFError:                   # nobody at the keyboard is a no
        return False
    return answer.strip().lower().startswith("y")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("task")
    p.add_argument("--model", default="minimax/minimax-m3")
    p.add_argument("--server", default=None, help="an HTTP MCP server's URL; default: server.py")
    p.add_argument("--approve", action="store_true", help="ask before any tool not in READ_ONLY")
    p.add_argument("--max-steps", type=int, default=6)
    p.add_argument("--max-cost", type=float, default=0.02, help="dollars")
    a = p.parse_args()
    target = a.server or StdioServerParameters(command=sys.executable, args=["server.py"], cwd=str(HERE))
    r = asyncio.run(run(a.task, a.model, target, max_steps=a.max_steps, max_cost=a.max_cost,
                        approve=ask_person if a.approve else None))
    print(f"\n{r['answer']}\n\nstopped_by={r['stopped_by']}  steps={r['steps']}  "
          f"cost=${r['cost']:.6f}  [{a.model}]")
