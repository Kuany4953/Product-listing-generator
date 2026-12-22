"""compare_critics.py with a fake SDK client: metering and the right/wrong brief. No key, no call."""
import json
from types import SimpleNamespace

import compare_critics
from compare_critics import MeteredCritic, run_one


class ScriptedChat:
    """Answers each requirement in the prompt; anything 'is red' is false. Each reply costs $0.001."""

    def __init__(self, bad_first=0):
        self.sent, self.bad_first = [], bad_first

    def send(self, **kwargs):
        self.sent.append(kwargs)
        prompt = kwargs["messages"][0]["content"][0]["text"]
        items = [line[2:] for line in prompt.splitlines() if line.startswith("- ")]
        reply = json.dumps({"checks": [{"requirement": r, "met": not r.endswith("is red"), "evidence": "seen"}
                                       for r in items], "problems": []})
        if len(self.sent) <= self.bad_first:
            reply = "not json"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))],
                               usage=SimpleNamespace(cost=0.001))


def metered(bad_first=0):
    chat = ScriptedChat(bad_first)
    return MeteredCritic("unused", client=SimpleNamespace(chat=chat)), chat


def test_the_metered_critic_uses_the_apps_own_request_and_counts_cost():
    critic, chat = metered()
    out = run_one(critic, "xiaomi/mimo-v2.6-flash", b"img", "image/jpeg", ["The basket is navy blue"])
    assert out["result"]["unmet"] == [] and out["json_fail"] == 0
    assert critic.calls == 1 and round(out["cost"], 6) == 0.001
    assert chat.sent[0]["reasoning"] == {"effort": "none"}           # the app's per-model setting, not a copy


def test_an_unusable_reply_is_counted_as_a_json_failure():
    critic, _ = metered(bad_first=1)
    out = run_one(critic, "minimax/minimax-m3", b"img", "image/jpeg", ["The basket is navy blue"])
    assert out["json_fail"] == 1 and critic.calls == 2 and out["result"] is not None


def test_the_wrong_brief_swaps_only_the_color_and_is_caught(tmp_path, monkeypatch, capsys):
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "b.jpg").write_bytes(b"img")
    manifest = [{"name": "b", "file": "b.jpg", "media_type": "image/jpeg",
                 "requirements": ["The weave is navy blue", "A leather handle is visible"]}]
    (tmp_path / "images" / "manifest.json").write_text(json.dumps(manifest))
    critic, chat = metered()
    monkeypatch.setattr(compare_critics, "ROOT", tmp_path)
    monkeypatch.setattr(compare_critics, "MODELS", ["minimax/minimax-m3"])
    compare_critics.main(critic)
    rows = json.loads(capsys.readouterr().out)
    assert len(chat.sent) == 2                                          # one right, one wrong brief: bounded
    assert "The weave is red" in chat.sent[1]["messages"][0]["content"][0]["text"]
    assert rows[0]["ok"] is True and rows[0]["wrong_caught"] is True


def test_a_manifest_entry_without_a_color_item_stops_before_any_call(tmp_path, monkeypatch):
    (tmp_path / "images").mkdir()
    manifest = [{"name": "b", "file": "b.jpg", "media_type": "image/jpeg",
                 "requirements": ["A leather handle is visible"]}]
    (tmp_path / "images" / "manifest.json").write_text(json.dumps(manifest))
    critic, chat = metered()
    monkeypatch.setattr(compare_critics, "ROOT", tmp_path)
    try:
        compare_critics.main(critic)
    except SystemExit as exc:
        assert "b" in str(exc)
    else:
        raise AssertionError("expected SystemExit")
    assert chat.sent == []                                              # nothing billed
