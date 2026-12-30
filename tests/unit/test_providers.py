import stat

import pytest

from harness import keys
from harness.model import providers
from harness.model.router import router_from_env

BOTH = {"OPENROUTER_API_KEY": "sk-or-a", "EXPERIENTIAL_API_KEY": "xpl_b", "MODEL_NAME": "openrouter:v/main",
        "MODEL_FALLBACKS": "experiential:main, openrouter:v/free:free", "MODEL_STRONG": "experiential:strong", "MODEL_VOICE": "experiential:ears"}


def test_models_of_both_providers_work_side_by_side():
    m = router_from_env(BOTH)
    assert [x.name for x in m.chat] == ["openrouter:v/main", "experiential:main", "openrouter:v/free:free"]
    assert [x.model for x in m.chat] == ["v/main", "main", "v/free:free"]
    assert "openrouter.ai" in str(m.chat[0].client.base_url) and "experientiallabs" in str(m.chat[1].client.base_url)
    assert m.strong.name == "experiential:strong" and m.can_read("voice") and not m.can_read("image") and not m.skipped


@pytest.mark.parametrize("gone,left", [("EXPERIENTIAL_API_KEY", ["openrouter:v/main", "openrouter:v/free:free"]), ("OPENROUTER_API_KEY", ["experiential:main"])])
def test_removing_a_key_removes_that_provider_and_says_so(gone, left):
    m = router_from_env({**BOTH, gone: ""})
    assert [x.name for x in m.chat] == left and m.skipped


@pytest.mark.parametrize("change,message", [
    ({"OPENROUTER_API_KEY": "", "EXPERIENTIAL_API_KEY": ""}, "OPENROUTER_API_KEY or EXPERIENTIAL_API_KEY or FREELLM_API_KEY"),
    ({"MODEL_NAME": "", "MODEL_FALLBACKS": ""}, "MODEL_NAME"),
    ({"MODEL_NAME": "v/main"}, "openrouter:v/main or experiential:v/main"),
    ({"EXPERIENTIAL_API_KEY": "", "MODEL_NAME": "experiential:x", "MODEL_FALLBACKS": ""}, "EXPERIENTIAL_API_KEY")])
def test_bad_settings_are_explained(change, message):
    with pytest.raises(ValueError, match=message):
        router_from_env({**BOTH, **change})


def test_a_new_provider_is_one_entry(monkeypatch):
    monkeypatch.setitem(providers.PROVIDERS, "local", providers.Provider("local", "http://127.0.0.1:1/v1", "LOCAL_KEY"))
    assert router_from_env({"LOCAL_KEY": "k", "MODEL_NAME": "local:x"}).chat[0].name == "local:x"


def test_keys_are_saved_privately_and_removed_without_touching_other_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# note\nOPENROUTER_API_KEY=\nMODEL_NAME=openrouter:a/b\n")
    keys.save("openrouter", " sk-or-new\n", env)
    keys.save("experiential", "xpl_new", env)
    assert env.read_text() == "# note\nOPENROUTER_API_KEY=sk-or-new\nMODEL_NAME=openrouter:a/b\nEXPERIENTIAL_API_KEY=xpl_new\n"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    keys.save("openrouter", "", env)
    assert "OPENROUTER_API_KEY=\n" in env.read_text() and "xpl_new" in env.read_text()


@pytest.mark.parametrize("name,key", [("openrouter", "xpl_wrong"), ("experiential", "sk-or-wrong"), ("openrouter", "sk-or-a\nEVIL=1")])
def test_a_key_in_the_wrong_place_is_refused_without_repeating_it(tmp_path, name, key):
    with pytest.raises(ValueError) as e:
        keys.save(name, key, tmp_path / ".env")
    assert key not in str(e.value) and not (tmp_path / ".env").exists()


def test_a_copied_key_is_saved_and_never_shown(tmp_path, monkeypatch, capsys):
    from harness import keys
    env = tmp_path / ".env"
    monkeypatch.setattr(keys, "ENV", env)
    monkeypatch.setattr(keys, "copied", lambda: "sk-or-v1-dummy\n")
    monkeypatch.setattr(keys, "check", lambda p, key: "not checked")
    keys.main(["set", "openrouter", "--copied"])
    assert env.read_text() == "OPENROUTER_API_KEY=sk-or-v1-dummy\n" and "dummy" not in capsys.readouterr().out


@pytest.mark.parametrize("clipboard", ["", "some other text I copied", "xpl_wrong-provider"])
def test_a_wrong_clipboard_changes_nothing_and_is_not_shown(tmp_path, monkeypatch, capsys, clipboard):
    from harness import keys
    monkeypatch.setattr(keys, "ENV", tmp_path / ".env")
    monkeypatch.setattr(keys, "copied", lambda: clipboard)
    with pytest.raises(SystemExit):
        keys.main(["set", "openrouter", "--copied"])
    out = capsys.readouterr()
    assert not (tmp_path / ".env").exists() and (not clipboard or clipboard not in out.out + out.err)


FREE = {"FREELLM_API_KEY": "freellmapi-x", "EXPERIENTIAL_API_KEY": "xpl_b", "MODEL_NAME": "freellm:some-model", "MODEL_FALLBACKS": "experiential:main", "MODEL_IMAGE": "freellm:eyes"}


def test_free_models_answer_on_made_up_loads():
    m = router_from_env(FREE)
    assert [x.name for x in m.chat] == ["freellm:some-model", "experiential:main"] and m.can_read("image")
    assert "127.0.0.1:3002" in str(m.chat[0].client.base_url)


def test_free_models_never_see_real_people():
    """Free services behind it may keep or train on what they are sent."""
    m = router_from_env(FREE, real_people=True)
    assert [x.name for x in m.chat] == ["experiential:main"] and not m.can_read("image")
    assert "real" in m.skipped[0] and "freellm:some-model" in m.skipped[0]


def test_only_free_models_and_real_people_does_not_start():
    with pytest.raises(ValueError, match="real"):
        router_from_env({**FREE, "MODEL_FALLBACKS": ""}, real_people=True)


@pytest.mark.parametrize("answer,said", [('{"data": [{"id": "a"}]}', "key works"), ('{"data": {"limit_remaining": 2.5}}', "$2.50 left"), ('{"data": {}}', "no spending limit")])
def test_a_key_check_understands_each_providers_answer(monkeypatch, answer, said):
    import io
    monkeypatch.setattr(keys, "urlopen", lambda *a, **k: io.StringIO(answer))
    assert said in keys.check(providers.PROVIDERS["openrouter"], "sk-or-a")


def test_free_is_a_known_price():
    assert providers.PROVIDERS["freellm"].price("anything") == 0
