"""AI fix groundwork: config, token cap, clients, prompts and safe edits.

Nothing here calls a real model: the Anthropic client is checked against a stub
of the SDK, and everything else uses the fake client.
"""

import json
import shutil
import sys
import types
from pathlib import Path

import pytest

from mvpsync.ai.budget import BudgetExceeded, TokenBudget, estimate_tokens
from mvpsync.ai.client import AnthropicClient, FakeClient, ModelError, Request, make_client
from mvpsync.ai.config import AiConfig, ConfigError, load_config
from mvpsync.ai.edits import Edit, EditError, parse_reply, plan_edits, safe_path
from mvpsync.ai.prompt import SYSTEM, ai_owned, applies, build_prompt, gather_context
from mvpsync.checks import Recipe, RecipeError, load_recipes, run_checks
from mvpsync.cli import main
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects

DEMO = Path(__file__).resolve().parents[1] / "demo-apps" / "notes-xml"
FAKE_KEY = "test-key-not-real"


def demo_app(tmp_path):
    root = tmp_path / "notes-xml"
    shutil.copytree(DEMO, root)
    project = discover_projects(root)[0]
    return detect_app(project, "notes-xml")


# ---- config ------------------------------------------------------------------

def test_config_defaults_and_layers(tmp_path):
    c = load_config(env={})
    assert (c.provider, c.model, c.api_key_env, c.effort) == ("anthropic", "claude-opus-5-5",
                                                              "ANTHROPIC_API_KEY", "high")
    f = tmp_path / "mvpsync.toml"
    f.write_text('[ai]\nmodel = "claude-sonnet-5-5"\nmax_tokens = 5000\nfallbacks = false\n')
    c = load_config(f, env={"MVPSYNC_AI_MAX_TOKENS": "7000"})
    assert (c.model, c.max_tokens, c.fallbacks) == ("claude-sonnet-5-5", 7000, False)
    c = load_config(f, env={"MVPSYNC_AI_MAX_TOKENS": "7000"}, max_tokens=900)
    assert c.max_tokens == 900  # command line wins


def test_config_refuses_a_key_in_the_file(tmp_path):
    f = tmp_path / "mvpsync.toml"
    f.write_text('[ai]\napi_key = "sk-something"\n')
    with pytest.raises(ConfigError, match="don't put the API key in a file"):
        load_config(f, env={})


@pytest.mark.parametrize("overrides, message", [
    ({"provider": "openai"}, "provider must be"),
    ({"provider": "fake"}, "needs fake_replies"),
    ({"max_tokens": 0}, "above 0"),
    ({"effort": "huge"}, "effort must be"),
])
def test_config_validation(overrides, message):
    with pytest.raises(ConfigError, match=message):
        load_config(env={}, **overrides)


def test_config_unknown_setting(tmp_path):
    f = tmp_path / "mvpsync.toml"
    f.write_text('[ai]\ntemperature = 0.2\n')
    with pytest.raises(ConfigError, match="unknown"):
        load_config(f, env={})


# ---- token cap ---------------------------------------------------------------

def test_estimate_and_budget():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2
    b = TokenBudget(limit=100)
    b.check(60)
    b.record("app", 60, 30)
    assert (b.used, b.remaining, b.calls, b.per_app) == (90, 10, 1, {"app": 90})
    with pytest.raises(BudgetExceeded, match="token cap reached"):
        b.check(11)
    b.check(10)


# ---- clients -----------------------------------------------------------------

def test_fake_client_reads_canned_replies(tmp_path):
    (tmp_path / "E2E-010.json").write_text('{"summary": "first", "edits": []}')
    (tmp_path / "E2E-010.2.json").write_text('{"summary": "second", "edits": []}')
    c = make_client(AiConfig(provider="fake", fake_replies=str(tmp_path)))
    assert isinstance(c, FakeClient)
    r1 = c.complete(Request("a", "E2E-010", 1, "sys", "prompt"))
    r2 = c.complete(Request("a", "E2E-010", 2, "sys", "prompt"))
    assert json.loads(r1.text)["summary"] == "first"
    assert json.loads(r2.text)["summary"] == "second"
    assert r1.input_tokens > 0 and r1.output_tokens > 0
    with pytest.raises(ModelError, match="no canned reply"):
        c.complete(Request("a", "RN-010", 1, "sys", "prompt"))


def test_anthropic_client_needs_the_key_in_the_environment():
    with pytest.raises(ModelError, match="set the ANTHROPIC_API_KEY environment variable"):
        AnthropicClient(AiConfig(), env={})
    with pytest.raises(ModelError, match="MY_KEY"):
        AnthropicClient(AiConfig(api_key_env="MY_KEY"), env={"ANTHROPIC_API_KEY": FAKE_KEY})


class _StubMessages:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply


def _stub_sdk(monkeypatch, stop_reason="end_turn", text='{"summary": "ok", "edits": []}'):
    """A stand-in for the anthropic package, so no request leaves the machine."""
    reply = types.SimpleNamespace(
        stop_reason=stop_reason, model="claude-opus-5-5",
        content=[types.SimpleNamespace(type="thinking", text=""), types.SimpleNamespace(type="text", text=text)],
        usage=types.SimpleNamespace(input_tokens=1200, output_tokens=300))
    plain, beta = _StubMessages(reply), _StubMessages(reply)
    seen = {}

    class Anthropic:
        def __init__(self, api_key):
            seen["key"] = api_key
            self.messages = plain
            self.beta = types.SimpleNamespace(messages=beta)

    class APIStatusError(Exception):
        pass

    class APIConnectionError(Exception):
        pass

    mod = types.SimpleNamespace(Anthropic=Anthropic, APIStatusError=APIStatusError,
                                APIConnectionError=APIConnectionError)
    monkeypatch.setitem(sys.modules, "anthropic", mod)
    return plain, beta, seen


def test_anthropic_client_request_shape(monkeypatch):
    plain, beta, seen = _stub_sdk(monkeypatch)
    c = AnthropicClient(AiConfig(), env={"ANTHROPIC_API_KEY": FAKE_KEY})
    assert seen["key"] == FAKE_KEY
    r = c.complete(Request("a", "E2E-010", 1, "system text", "prompt text"))
    assert (r.text, r.input_tokens, r.output_tokens) == ('{"summary": "ok", "edits": []}', 1200, 300)
    assert not plain.calls
    call = beta.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["betas"] == ["server-side-fallback-2026-07-01"] and call["fallbacks"] == "default"
    assert call["output_config"]["effort"] == "high"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["system"] == "system text"
    assert call["messages"] == [{"role": "user", "content": "prompt text"}]
    assert "thinking" not in call and "temperature" not in call

    c = AnthropicClient(AiConfig(fallbacks=False), env={"ANTHROPIC_API_KEY": FAKE_KEY})
    c.complete(Request("a", "E2E-010", 1, "s", "p"))
    assert "betas" not in plain.calls[0] and "fallbacks" not in plain.calls[0]


@pytest.mark.parametrize("stop, message", [("refusal", "declined"), ("max_tokens", "cut off")])
def test_anthropic_client_stop_reasons(monkeypatch, stop, message):
    _stub_sdk(monkeypatch, stop_reason=stop)
    c = AnthropicClient(AiConfig(), env={"ANTHROPIC_API_KEY": FAKE_KEY})
    with pytest.raises(ModelError, match=message):
        c.complete(Request("a", "E2E-010", 1, "s", "p"))


# ---- edits -------------------------------------------------------------------

def test_parse_reply():
    r = parse_reply('```json\n{"summary": "Pad the list.", "edits": [{"file": "a.txt", "search": "x", "replace": "y"}]}\n```')
    assert r.summary == "Pad the list." and r.edits == [Edit("a.txt", "x", "y")]
    with pytest.raises(EditError, match="valid JSON"):
        parse_reply("Sure! Here is the fix")
    with pytest.raises(EditError, match='"edits" list'):
        parse_reply('{"summary": "no edits key"}')
    with pytest.raises(EditError, match="edit 1"):
        parse_reply('{"edits": [{"file": "a"}]}')


@pytest.mark.parametrize("rel, message", [
    ("/etc/passwd", "inside the app"),
    ("C:/x", "inside the app"),
    ("../other/file", "leaves the app"),
    ("app/../../x", "leaves the app"),
    (".github/workflows/ci.yml", "may not change"),
    (".git/config", "may not change"),
    ("gradle/wrapper/gradle-wrapper.properties", "may not change"),
    ("gradlew", "may not change"),
    ("app/release.jks", "may not change"),
    ("local.properties", "may not change"),
])
def test_safe_path_refuses(tmp_path, rel, message):
    with pytest.raises(EditError, match=message):
        safe_path(tmp_path, rel)


def test_plan_apply_and_revert(tmp_path):
    a = tmp_path / "src" / "A.java"
    a.parent.mkdir()
    a.write_text("one\ntwo\ntwo\n")
    with pytest.raises(EditError, match="matches 2 places"):
        plan_edits(tmp_path, [Edit("src/A.java", "two", "three")])
    with pytest.raises(EditError, match="isn't in"):
        plan_edits(tmp_path, [Edit("src/A.java", "four", "five")])
    with pytest.raises(EditError, match="doesn't exist"):
        plan_edits(tmp_path, [Edit("src/B.java", "", "new")])
    with pytest.raises(EditError, match="change nothing"):
        plan_edits(tmp_path, [Edit("src/A.java", "one", "one")])
    with pytest.raises(EditError, match="no edits"):
        plan_edits(tmp_path, [])
    # A failed edit later in the list means nothing is written.
    with pytest.raises(EditError):
        plan_edits(tmp_path, [Edit("src/A.java", "one", "ONE"), Edit("src/A.java", "nope", "x")])
    assert a.read_text() == "one\ntwo\ntwo\n"

    cs = plan_edits(tmp_path, [Edit("src/A.java", "one\n", "ONE\n"),
                               Edit("src/A.java", "ONE\ntwo", "ONE\nTWO"),
                               Edit("src/B.java", "", "created\n")], may_create=True)
    assert a.read_text() == "one\ntwo\ntwo\n"  # planning writes nothing
    cs.write()
    assert a.read_text() == "ONE\nTWO\ntwo\n"
    assert (tmp_path / "src" / "B.java").read_text() == "created\n"
    assert cs.files == ["src/A.java", "src/B.java"]
    assert "+ONE" in cs.diff() and cs.lines_changed == 5
    cs.revert()
    assert a.read_text() == "one\ntwo\ntwo\n"
    assert not (tmp_path / "src" / "B.java").exists()


# ---- recipes and prompts -----------------------------------------------------

def test_recipe_ai_table(tmp_path):
    e2e = next(r for r in load_recipes() if r.id == "E2E-010")
    assert e2e.ai["app_types"] == ["xml-views"] and e2e.ai["replaces_rule"] is True
    bad = tmp_path / "X.toml"
    bad.write_text('id = "X"\ntitle = "t"\nintroduced_in = 35\nseverity = "low"\nautofix = "no"\n'
                   'summary = "s"\nfix = "f"\nmatch = []\n[ai]\nprompt = "nope"\n')
    with pytest.raises(RecipeError, match=r"unknown \[ai\] key"):
        Recipe.from_toml(bad)


def test_prompt_for_demo_app(tmp_path):
    app = demo_app(tmp_path)
    findings = run_checks(app, 37, load_recipes())
    e2e = next(f for f in findings if f.id == "E2E-010")
    assert applies(e2e, app)
    assert ai_owned(app, findings) == {"E2E-010"}
    assert not any(applies(f, app) for f in findings if f.id != "E2E-010")

    ctx = gather_context(app, e2e, AiConfig())
    paths = [p for p, _ in ctx.files]
    assert "app/src/main/java/com/example/notes/MainActivity.java" in paths
    assert "app/src/main/res/layout/activity_main.xml" in paths
    assert "app/src/main/AndroidManifest.xml" in paths
    prompt = build_prompt(app, e2e, ctx, 37, previous="error: cannot find symbol WindowInsets")
    assert "Finding E2E-010" in prompt and "upgrading to target SDK 37" in prompt
    assert "For XML views apps" in prompt
    assert "setContentView(R.layout.activity_main);" in prompt
    assert "cannot find symbol WindowInsets" in prompt
    assert "JSON only" in SYSTEM


def test_prompt_size_limits(tmp_path):
    app = demo_app(tmp_path)
    e2e = next(f for f in run_checks(app, 37, load_recipes()) if f.id == "E2E-010")
    ctx = gather_context(app, e2e, AiConfig(max_file_chars=500, max_context_chars=1500))
    assert ctx.chars <= 1500
    assert any("larger than 500" in why for _, why in ctx.skipped)


def test_cli_print_prompts_sends_and_writes_nothing(tmp_path, capsys):
    app = demo_app(tmp_path)
    before = {p: p.read_text() for p in app.root.rglob("*") if p.is_file()}
    assert main(["fix", str(app.root), "--ai", "--print-prompts"]) == 0
    out = capsys.readouterr().out
    assert "===== notes-xml: E2E-010" in out
    assert "targetSdk = 37" in out  # the prompt sees the rule fixes, though they aren't written
    assert "Nothing was sent." in out
    assert {p: p.read_text() for p in app.root.rglob("*") if p.is_file()} == before


def test_cli_ai_flag_checks(tmp_path, capsys):
    app = demo_app(tmp_path)
    assert main(["fix", str(app.root), "--print-prompts"]) == 2
    assert main(["fix", str(app.root), "--ai", "--provider", "fake"]) == 2
    assert "needs fake_replies" in capsys.readouterr().err
