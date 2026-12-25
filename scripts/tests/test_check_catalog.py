import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "check_catalog", Path(__file__).resolve().parents[1] / "check_catalog.py"
)
check_catalog = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_catalog)


def test_names_joined_in_one_code_span_count_separately():
    assert check_catalog.tokens("see `/a, b/c` and `d`") == {"a", "b", "c", "d"}


def test_pane_commands_come_from_command_constants():
    source = "const SHOW_COMMAND = 'babysit-pane'\nconst X = 'other'\nconst HIDE_COMMAND = 'babysit-panel'\n"
    assert check_catalog.pane_command_names(source) == {"babysit-pane", "babysit-panel"}


def test_a_name_the_catalog_never_mentions_is_missing():
    assert check_catalog.check({"alpha", "beta"}, "| `alpha` | x |") == ["missing from docs/catalog.md: beta"]


def test_a_first_column_name_the_marketplace_lacks_is_stale():
    problems = check_catalog.check({"alpha"}, "| `alpha` | x |\n| `gone` | `alpha` |")
    assert problems == ["in docs/catalog.md but not in the marketplace: gone"]


def test_names_outside_the_first_column_are_never_stale():
    assert check_catalog.check({"alpha"}, "| `alpha` | `elsewhere` |\nprose `free`") == []


def test_expected_names_cover_plugins_skills_and_pane_commands(tmp_path, monkeypatch):
    commands = tmp_path / "plug" / "commands"
    commands.mkdir(parents=True)
    (commands / "go.md").write_text("")
    monkeypatch.setattr(check_catalog, "ROOT", tmp_path)
    plugins = [{"name": "plug", "source": "./plug", "skills": ["./plug/skill-one"]}]
    assert check_catalog.expected_names(plugins, {"pane-cmd"}) == {"plug", "skill-one", "go", "pane-cmd"}


def test_listed_commands_replace_the_default_commands_folder(tmp_path, monkeypatch):
    commands = tmp_path / "plug" / "commands"
    commands.mkdir(parents=True)
    (commands / "unlisted.md").write_text("")
    monkeypatch.setattr(check_catalog, "ROOT", tmp_path)
    plugin = {"name": "plug", "source": "./plug", "commands": ["./elsewhere/listed.md"]}
    assert check_catalog.command_names(plugin) == {"listed"}


def test_mod_commands_come_from_the_modules_hooks_json_lists(tmp_path, monkeypatch):
    hooks = tmp_path / "mod" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "hooks.json").write_text('{ "modules": ["./main.tsx"] }')
    (hooks / "main.tsx").write_text("const OPEN_COMMAND = 'mod-open'\n")
    (hooks / "unlisted.tsx").write_text("const STRAY_COMMAND = 'stray'\n")
    (tmp_path / "plain" / "hooks").mkdir(parents=True)
    (tmp_path / "plain" / "hooks" / "hooks.json").write_text('{ "hooks": {} }')
    monkeypatch.setattr(check_catalog, "ROOT", tmp_path)
    plugins = [{"name": "mod", "source": "./mod"}, {"name": "plain", "source": "./plain"}, {"name": "bare", "source": "./bare"}]
    assert check_catalog.mod_command_names(plugins) == {"mod-open"}


def test_a_listed_module_that_does_not_exist_is_reported(tmp_path, monkeypatch):
    hooks = tmp_path / "mod" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "hooks.json").write_text('{ "modules": ["./gone.tsx"] }')
    monkeypatch.setattr(check_catalog, "ROOT", tmp_path)
    assert check_catalog.missing_modules([{"name": "mod", "source": "./mod"}]) == ["mod/hooks/gone.tsx"]


def test_a_plugin_json_skill_list_that_differs_from_the_marketplace_is_reported(tmp_path, monkeypatch):
    for name, skills in {"same": '["./b", "./a"]', "differs": '["./a"]'}.items():
        manifest = tmp_path / name / ".claude-plugin"
        manifest.mkdir(parents=True)
        (manifest / "plugin.json").write_text(f'{{ "skills": {skills} }}')
    monkeypatch.setattr(check_catalog, "ROOT", tmp_path)
    plugins = [
        {"name": "same", "source": "./same", "skills": ["./a", "./b"]},
        {"name": "differs", "source": "./differs", "skills": ["./a", "./b"]},
        {"name": "bare", "source": "./bare", "skills": ["./a"]},
    ]
    assert check_catalog.mismatched_skill_lists(plugins) == ["differs"]


def test_the_repository_catalog_is_in_sync():
    assert check_catalog.main() == 0
