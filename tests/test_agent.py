"""No-key tests for agent.py: a scripted model on one side, our real server in memory on the other.

Each test scripts what the model "does" and checks what the program did about it (plan.md,
"Week 10: the agent", Proof). The runs go through run_async (tests/conftest.py) because the
browser tests leave an event loop running in the main thread.
"""
import ast
import copy
import inspect
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

import agent
import server
from agent import run
from app import store
from tests.conftest import GOOD_BRIEF, PNG_1PX, run_async

M = "test-model"
REQUEST = {**GOOD_BRIEF, "variations": 2}


@pytest.fixture(autouse=True)
def pending(env, tmp_path, monkeypatch):
    """The server's side effect goes to a temp file; STORAGE_DIR (set by env) holds one saved basket."""
    path = tmp_path / "pending.jsonl"
    monkeypatch.setattr(server, "PENDING", path)
    store.save(tmp_path / "generated", PNG_1PX, "image/png",
               {"brief": GOOD_BRIEF, "variation": 1, "model": "fake/image",
                "created": "2026-11-01T10:00:00+00:00"})
    return path


# ---- a scripted model ------------------------------------------------------------------------------
def call(name, args, id="call_1"):
    """One tool request. `args` is a dict, or a string to send exactly as written."""
    return NS(id=id, function=NS(name=name, arguments=args if isinstance(args, str) else json.dumps(args)))


def tool_call(name, args, cost=0.0001):
    return NS(choices=[NS(message=NS(content=None, tool_calls=[call(name, args)]))], usage=NS(cost=cost))


def says(text, cost=0.0001):
    return NS(choices=[NS(message=NS(content=text, tool_calls=None))], usage=NS(cost=cost))


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []     # sent: the kwargs of every call the agent made

    @property
    def chat(self):
        return self

    def send(self, **kwargs):
        self.sent.append(copy.deepcopy(kwargs))
        assert self.replies, "the agent asked the model again after the script ran out"
        return self.replies.pop(0)


def go(llm, task="task", **kw):
    return run_async(run(task, M, server.mcp, llm, **kw))


def tool_results(llm):
    """Every tool result the model was shown, in order."""
    return [m["content"] for m in llm.sent[-1]["messages"] if m["role"] == "tool"]


# ---- the baseline ----------------------------------------------------------------------------------
def test_one_tool_call_then_an_answer():
    llm = FakeLLM(tool_call("find_images", {"product": "basket"}), says("One basket image exists."))
    r = go(llm)
    assert (r["stopped_by"], r["steps"]) == ("answer", 2)
    assert {t["function"]["name"] for t in llm.sent[0]["tools"]} == {"find_images", "request_generation"}
    assert '"found": true' in tool_results(llm)[0].replace('"found":true', '"found": true')
    assert r["cost"] == pytest.approx(0.0002)


def test_the_agent_discovers_the_tools_and_does_not_import_the_server():
    tree = ast.parse(Path(agent.__file__).read_text())
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not imported & {"server", "app"}          # the tools come only through the protocol
    assert agent.READ_ONLY == {"find_images"}


def test_hidden_reasoning_is_off_for_mimo_only():
    from openrouter import OpenRouter
    llm = FakeLLM(says("Hi."), says("Hi."))
    go(llm, "hello")
    run_async(run("hello", "xiaomi/mimo-v2.6-flash", server.mcp, llm))
    assert "reasoning" not in llm.sent[0]
    assert llm.sent[1]["reasoning"] == {"enabled": False}
    assert set(llm.sent[1]) <= set(inspect.signature(OpenRouter(api_key="not-a-key").chat.send).parameters)


# ---- the caps --------------------------------------------------------------------------------------
def test_the_step_cap_ends_a_model_that_never_stops_asking():
    calls = [tool_call("find_images", {"product": f"basket {i}"}) for i in range(3)]
    r = go(FakeLLM(*calls), max_steps=3)
    assert (r["stopped_by"], r["steps"]) == ("steps", 3)


def test_a_step_cap_of_zero_makes_no_call():
    llm = FakeLLM()
    r = go(llm, max_steps=0)
    assert (r["stopped_by"], r["steps"]) == ("steps", 0)
    assert llm.sent == []


def test_the_cost_cap_is_checked_before_each_billed_call():
    llm = FakeLLM(*[tool_call("find_images", {"product": f"basket {i}"}, cost=0.015) for i in range(5)])
    r = go(llm, max_cost=0.02)
    assert r["stopped_by"] == "cost"
    assert len(llm.sent) == 2              # the second call was allowed (0.015 < 0.02), the third was not
    assert r["cost"] == pytest.approx(0.03)  # over the cap by one call at most


def test_a_reply_that_reports_no_cost_is_not_free():
    r = go(FakeLLM(NS(choices=[NS(message=NS(content="Hi.", tool_calls=None))], usage=None)), "hello")
    assert r["cost"] == agent.UNKNOWN_COST


# ---- decision 1: the approval gate -----------------------------------------------------------------
def test_request_generation_is_denied_when_nobody_approves(pending):
    llm = FakeLLM(tool_call("request_generation", REQUEST), says("No request was recorded."))
    r = go(llm)
    assert r["stopped_by"] == "answer"
    assert tool_results(llm)[0].startswith("DENIED")
    assert not pending.exists()            # the server never heard of it


def test_a_person_who_says_no_is_the_same_as_nobody(pending):
    asked = []
    llm = FakeLLM(tool_call("request_generation", REQUEST), says("No request was recorded."))
    go(llm, approve=lambda name, args: asked.append((name, args)) or False)
    assert asked == [("request_generation", REQUEST)]     # the person saw the exact arguments
    assert tool_results(llm)[0].startswith("DENIED")
    assert not pending.exists()


def test_an_approved_call_reaches_the_server_whose_own_gate_still_holds(pending):
    llm = FakeLLM(tool_call("request_generation", REQUEST), says("Your request is pending."))
    go(llm, approve=lambda name, args: True)
    request = json.loads(pending.read_text())
    assert request["status"] == "pending" and request["variations"] == 2
    assert '"generated": false' in tool_results(llm)[0].replace('"generated":false', '"generated": false')


def test_find_images_is_never_sent_for_approval():
    llm = FakeLLM(tool_call("find_images", {"product": "basket"}), says("ok"))
    go(llm, approve=lambda name, args: pytest.fail("asked a person about a read"))


def test_a_tool_nobody_listed_as_read_only_is_gated(monkeypatch):
    monkeypatch.setattr(agent, "READ_ONLY", set())      # as if find_images were new and nobody listed it
    llm = FakeLLM(tool_call("find_images", {"product": "basket"}), says("It was not done."))
    go(llm)
    assert tool_results(llm)[0].startswith("DENIED")


def test_nobody_at_the_keyboard_is_a_no(monkeypatch):
    def no_stdin(prompt):
        raise EOFError
    monkeypatch.setattr("builtins.input", no_stdin)
    assert agent.ask_person("request_generation", REQUEST) is False


# ---- decision 2: the repeat rule -------------------------------------------------------------------
def test_an_error_goes_back_and_the_model_can_change_the_call():
    llm = FakeLLM(tool_call("find_images", {"product": "   "}),       # blank: the server's ToolError
                  tool_call("find_images", {"product": "basket"}),
                  says("One basket image exists."))
    r = go(llm)
    assert r["stopped_by"] == "answer"
    first, second = tool_results(llm)
    assert first.startswith("ERROR") and "blank" in first
    assert not second.startswith("ERROR")


def test_the_same_failing_call_twice_ends_the_run():
    bad = tool_call("find_images", {"product": "   "})
    llm = FakeLLM(bad, bad, says("never asked for"))
    r = go(llm)
    assert (r["stopped_by"], r["steps"]) == ("repeat", 2)
    assert "find_images" in r["answer"]
    assert len(llm.sent) == 2


def test_the_same_denied_call_twice_ends_the_run(pending):
    denied = tool_call("request_generation", REQUEST)
    r = go(FakeLLM(denied, denied, says("never asked for")))
    assert r["stopped_by"] == "repeat"
    assert not pending.exists()


def test_the_same_successful_call_twice_does_not_end_the_run():
    ok = tool_call("find_images", {"product": "basket"})
    r = go(FakeLLM(ok, ok, says("Same answer.")))
    assert (r["stopped_by"], r["steps"]) == ("answer", 3)


@pytest.mark.parametrize("raw", ["{not json", "[1, 2]", '"basket"'])
def test_bad_arguments_come_back_as_an_error_and_the_run_goes_on(raw):
    llm = FakeLLM(tool_call("find_images", raw), says("I could not search."))
    r = go(llm)
    assert r["stopped_by"] == "answer"
    assert tool_results(llm)[0].startswith("ERROR: bad arguments")


def test_calls_past_the_per_reply_limit_are_not_run_but_each_still_gets_an_answer(monkeypatch):
    monkeypatch.setattr(agent, "MAX_CALLS", 2)
    many = [call("find_images", {"product": f"basket {i}"}, id=f"c{i}") for i in range(3)]
    reply = NS(choices=[NS(message=NS(content=None, tool_calls=many))], usage=NS(cost=0.0001))
    llm = FakeLLM(reply, says("ok"))
    go(llm)
    answered = [m["tool_call_id"] for m in llm.sent[-1]["messages"] if m["role"] == "tool"]
    assert answered == ["c0", "c1", "c2"]          # every request has a result
    assert tool_results(llm)[2].startswith("NOT RUN") and not tool_results(llm)[1].startswith("NOT RUN")
