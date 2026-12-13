import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "claude-remote"
RECORD_TMUX = '#!/bin/sh\n[ "$1" = has-session ] && exit 1\nprintf "%s\\n" "$@" > "$TMUX_LOG"\n'


def _executable(path: Path, body: str = "#!/bin/sh\n") -> None:
    path.write_text(body)
    path.chmod(0o755)


def _start(tmp_path, *, loop_on_path=False, loop_in_home=False, env_load_on_path=False, env_load_in_home=False, extra=()):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    home = tmp_path / "home"
    (home / ".dotfiles" / "bin").mkdir(parents=True)
    if loop_on_path:
        _executable(fake_bin / "claude-pane-loop")
    if loop_in_home:
        _executable(home / ".dotfiles" / "bin" / "claude-pane-loop")
    if env_load_on_path:
        _executable(fake_bin / "claude-env-load")
    if env_load_in_home:
        _executable(home / ".dotfiles" / "bin" / "claude-env-load")
    repo = tmp_path / "my repo"
    repo.mkdir()
    env = {
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "HOME": str(home),
        "TMUX_LOG": str(tmp_path / "tmux.log"),
        "CLAUDE_REMOTE_SETTINGS": "",
    }
    result = subprocess.run(
        [str(SCRIPT), *extra, str(repo)], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    argv = (tmp_path / "tmux.log").read_text().splitlines()
    return shlex.split(argv[-1]), home, fake_bin


def test_claude_runs_under_the_pane_loop_found_on_path(tmp_path):
    command, _, fake_bin = _start(tmp_path, loop_on_path=True)
    assert command == ["env", "-u", "CLAUDE_CONFIG_DIR", str(fake_bin / "claude-pane-loop"), "claude", "--remote-control", "my repo"]


def test_claude_runs_under_the_pane_loop_in_the_dotfiles_bin(tmp_path):
    command, home, _ = _start(tmp_path, loop_in_home=True)
    assert command[:4] == ["env", "-u", "CLAUDE_CONFIG_DIR", str(home / ".dotfiles" / "bin" / "claude-pane-loop")]


def test_a_relative_path_entry_still_yields_an_absolute_loop_path(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    _executable(fake_bin / "claude-pane-loop")
    (tmp_path / "my repo").mkdir()
    env = {
        "PATH": "bin:/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "TMUX_LOG": str(tmp_path / "tmux.log"),
        "CLAUDE_REMOTE_SETTINGS": "",
    }
    subprocess.run(
        [str(SCRIPT), str(tmp_path / "my repo")], env=env, cwd=tmp_path, capture_output=True, text=True, check=True,
    )
    command = shlex.split((tmp_path / "tmux.log").read_text().splitlines()[-1])
    assert command[3] == str(fake_bin / "claude-pane-loop")


def test_without_a_pane_loop_claude_runs_bare(tmp_path):
    command, _, _ = _start(tmp_path)
    assert command == ["env", "-u", "CLAUDE_CONFIG_DIR", "claude", "--remote-control", "my repo"]


def test_claude_runs_under_the_env_loader_which_wraps_the_account_env(tmp_path):
    command, _, fake_bin = _start(tmp_path, loop_on_path=True, env_load_on_path=True)
    assert command == ["env", "CLAUDE_OTEL_ACCOUNT=main", str(fake_bin / "claude-env-load"),
                       "env", "-u", "CLAUDE_CONFIG_DIR",
                       str(fake_bin / "claude-pane-loop"), "claude", "--remote-control", "my repo"]


def test_the_env_loader_is_found_in_the_dotfiles_bin(tmp_path):
    command, home, _ = _start(tmp_path, env_load_in_home=True)
    assert command[:4] == ["env", "CLAUDE_OTEL_ACCOUNT=main",
                           str(home / ".dotfiles" / "bin" / "claude-env-load"), "env"]


def test_server_runs_under_the_env_loader(tmp_path):
    command, _, fake_bin = _start(tmp_path, loop_on_path=True, env_load_on_path=True, extra=("--server",))
    assert command == ["env", "CLAUDE_OTEL_ACCOUNT=main", str(fake_bin / "claude-env-load"),
                       "env", "-u", "CLAUDE_CONFIG_DIR", "claude", "remote-control", "--name", "my repo"]


def test_a_dot_claude_config_dir_names_the_otel_account(tmp_path):
    config_dir = tmp_path / ".claude-burst"
    config_dir.mkdir()
    command, _, fake_bin = _start(tmp_path, env_load_on_path=True, extra=("--config-dir", str(config_dir)))
    assert command[:5] == ["env", "CLAUDE_OTEL_ACCOUNT=burst", str(fake_bin / "claude-env-load"),
                           "env", f"CLAUDE_CONFIG_DIR={config_dir}"]


def test_a_config_dir_from_secrets_cannot_override_the_chosen_account(tmp_path):
    config_dir = tmp_path / "acct"
    config_dir.mkdir()
    command, _, fake_bin = _start(tmp_path, env_load_on_path=True, extra=("--config-dir", str(config_dir)))
    assert command[:3] == [str(fake_bin / "claude-env-load"), "env", f"CLAUDE_CONFIG_DIR={config_dir}"]


def test_an_unrecognised_config_dir_sets_no_otel_account(tmp_path):
    config_dir = tmp_path / "acct"
    config_dir.mkdir()
    command, _, _ = _start(tmp_path, env_load_on_path=True, extra=("--config-dir", str(config_dir)))
    assert not any(part.startswith("CLAUDE_OTEL_ACCOUNT=") for part in command)


def test_without_the_env_loader_no_otel_account_is_set(tmp_path):
    command, _, _ = _start(tmp_path)
    assert not any(part.startswith("CLAUDE_OTEL_ACCOUNT=") for part in command)


def test_the_account_env_stays_outside_the_loop_so_a_resumed_claude_keeps_it(tmp_path):
    config_dir = tmp_path / "acct"
    config_dir.mkdir()
    command, _, fake_bin = _start(tmp_path, loop_on_path=True, extra=("--config-dir", str(config_dir)))
    assert command[:3] == ["env", f"CLAUDE_CONFIG_DIR={config_dir}", str(fake_bin / "claude-pane-loop")]


def test_server_runs_the_subcommand_without_the_pane_loop(tmp_path):
    command, _, _ = _start(tmp_path, loop_on_path=True, extra=("--server",))
    assert command == ["env", "-u", "CLAUDE_CONFIG_DIR", "claude", "remote-control", "--name", "my repo"]


def test_server_keeps_the_account_env(tmp_path):
    config_dir = tmp_path / "acct"
    config_dir.mkdir()
    command, _, _ = _start(tmp_path, extra=("--server", "--config-dir", str(config_dir)))
    assert command[:5] == ["env", f"CLAUDE_CONFIG_DIR={config_dir}", "claude", "remote-control", "--name"]


def test_spawn_mode_is_passed_to_the_server(tmp_path):
    command, _, _ = _start(tmp_path, extra=("--server", "--spawn", "same-dir"))
    assert command[-2:] == ["--spawn", "same-dir"]


@pytest.mark.parametrize("extra", [("--spawn", "same-dir"), ("--server", "--spawn", "bogus")])
def test_spawn_without_server_or_with_a_bad_mode_exits_64(tmp_path, extra):
    (tmp_path / "repo").mkdir()
    result = subprocess.run([str(SCRIPT), *extra, str(tmp_path / "repo")], capture_output=True, text=True, check=False)
    assert result.returncode == 64


@pytest.mark.parametrize("flag", ["--instal-boot", "-x"])
def test_an_unknown_flag_exits_64_naming_it(tmp_path, flag):
    (tmp_path / "repo").mkdir()
    result = subprocess.run([str(SCRIPT), flag, str(tmp_path / "repo")], capture_output=True, text=True, check=False)
    assert result.returncode == 64
    assert flag in result.stderr


def test_a_server_never_shares_a_name_with_a_plain_session_on_a_sibling_dir(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "x" / "repo").mkdir(parents=True)
    (tmp_path / "x" / "repo-server").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": ""}

    def name(*args):
        out = subprocess.run([str(SCRIPT), *args], env=env, capture_output=True, text=True, check=True).stdout
        return next(line for line in out.splitlines() if line.startswith("started session ")).split()[-1]

    server = name("--server", "--name", "repo", str(tmp_path / "x" / "repo"))
    plain = name("--name", "repo-server", str(tmp_path / "x" / "repo-server"))
    assert server.rsplit("-", 1)[0] == plain.rsplit("-", 1)[0]
    assert server != plain


def test_install_boot_bakes_server_and_spawn_into_a_suffixed_unit(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    for tool in ("systemctl", "loginctl"):
        _executable(fake_bin / tool)
    home = tmp_path / "home"
    home.mkdir()
    (tmp_path / "repo").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(home), "USER": "tester",
           "CLAUDE_REMOTE_SETTINGS": ""}
    args = ["--install-boot", "--server", "--spawn", "same-dir", str(tmp_path / "repo")]
    subprocess.run([str(SCRIPT), *args], env=env, capture_output=True, text=True, check=True)
    (unit,) = (home / ".config" / "systemd" / "user").glob("claude-remote-repo-server-*.service")
    exec_start = next(line for line in unit.read_text().splitlines() if line.startswith("ExecStart="))
    assert '"--server" "--spawn" "same-dir"' in exec_start
    text = unit.read_text()
    assert "Wants=network-online.target" in text
    assert "ExecStartPre=/usr/bin/env curl" in text and "https://api.anthropic.com" in text
    assert "Restart=on-failure" in text


def _trust_run(tmp_path, pane_text, *extra):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(
        fake_bin / "tmux",
        '#!/bin/sh\ncase "$1" in\n  has-session) exit 1 ;;\n  capture-pane) printf "%s\\n" "$PANE_TEXT" ;;\n'
        '  send-keys) printf "%s\\n" "$*" >> "$KEYS_LOG" ;;\nesac\n',
    )
    _executable(fake_bin / "sleep")
    (tmp_path / "repo").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "PANE_TEXT": pane_text,
           "KEYS_LOG": str(tmp_path / "keys.log"), "CLAUDE_REMOTE_SETTINGS": ""}
    subprocess.run([str(SCRIPT), "--trust", *extra, str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=True)
    keys = tmp_path / "keys.log"
    return keys.read_text().splitlines() if keys.exists() else []


def test_server_trust_answers_the_y_n_question(tmp_path):
    keys = _trust_run(tmp_path, "Trust /home/x/repo? [y/N]", "--server")
    assert len(keys) == 1 and keys[0].endswith(" y Enter")


def test_a_directory_named_connected_still_gets_the_trust_answer(tmp_path):
    keys = _trust_run(tmp_path, "Trust /tmp/Connected? [y/N]", "--server")
    assert len(keys) == 1 and keys[0].endswith(" y Enter")


def test_server_trust_stops_waiting_once_connected(tmp_path):
    assert _trust_run(tmp_path, "Connected · repo", "--server") == []


def test_plain_session_trust_still_uses_the_folder_dialog(tmp_path):
    keys = _trust_run(tmp_path, "Do you trust this folder?\n  1. Yes\n  2. No")
    assert keys and keys[0].endswith("Down Enter")


def test_trust_that_never_sees_a_prompt_exits_70_naming_the_session(tmp_path):
    with pytest.raises(subprocess.CalledProcessError) as caught:
        _trust_run(tmp_path, "still loading")
    assert caught.value.returncode == 70 and "tmux attach -t claude-repo-" in caught.value.stderr


def test_a_caller_inside_another_tmux_server_still_uses_the_default_one(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", '#!/bin/sh\necho "$1 ${TMUX-unset} ${TMUX_PANE-unset}" >> "$TMUX_LOG"\n[ "$1" != has-session ]\n')
    (tmp_path / "repo").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": "", "TMUX": "/run/user/1000/private,1,0", "TMUX_PANE": "%0"}
    subprocess.run([str(SCRIPT), str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=True)
    calls = (tmp_path / "tmux.log").read_text().splitlines()
    assert calls == ["has-session unset unset", "new-session unset unset"]


def test_a_missing_settings_file_exits_66_before_starting_anything(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "repo").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": str(tmp_path / "missing.json")}
    r = subprocess.run([str(SCRIPT), str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=False)
    assert r.returncode == 66 and "missing.json" in r.stderr
    assert not (tmp_path / "tmux.log").exists()


def test_an_existing_settings_file_is_passed_to_claude(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "repo").mkdir()
    (tmp_path / "s.json").write_text("{}")
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": str(tmp_path / "s.json")}
    subprocess.run([str(SCRIPT), str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=True)
    command = shlex.split((tmp_path / "tmux.log").read_text().splitlines()[-1])
    assert command[-2:] == ["--settings", str(tmp_path / "s.json")]


def test_a_relative_settings_file_is_passed_as_an_absolute_path(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "repo").mkdir()
    (tmp_path / "s.json").write_text("{}")
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": "s.json"}
    subprocess.run([str(SCRIPT), str(tmp_path / "repo")], env=env, cwd=tmp_path, capture_output=True, text=True, check=True)
    command = shlex.split((tmp_path / "tmux.log").read_text().splitlines()[-1])
    assert command[-2:] == ["--settings", str(tmp_path / "s.json")]


def test_a_settings_path_through_a_symlinked_directory_keeps_its_target(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "repo").mkdir()
    (tmp_path / "srv" / "account" / "child").mkdir(parents=True)
    (tmp_path / "srv" / "account" / "s.json").write_text("{}")
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "link").symlink_to(tmp_path / "srv" / "account" / "child")
    settings = tmp_path / "work" / "link" / ".." / "s.json"
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": str(settings)}
    r = subprocess.run([str(SCRIPT), str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    command = shlex.split((tmp_path / "tmux.log").read_text().splitlines()[-1])
    assert command[-2] == "--settings"
    assert Path(command[-1]).resolve() == tmp_path / "srv" / "account" / "s.json"


def test_install_boot_leaves_no_temporary_unit_behind(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    for tool in ("systemctl", "loginctl"):
        _executable(fake_bin / tool)
    home = tmp_path / "home"
    home.mkdir()
    (tmp_path / "repo").mkdir()
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(home), "USER": "tester", "CLAUDE_REMOTE_SETTINGS": ""}
    subprocess.run([str(SCRIPT), "--install-boot", str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=True)
    names = [p.name for p in (home / ".config" / "systemd" / "user").iterdir()]
    assert len(names) == 1 and names[0].endswith(".service")


def _session_name(tmp_path, *extra):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    _executable(fake_bin / "tmux", RECORD_TMUX)
    (tmp_path / "repo").mkdir(exist_ok=True)
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMUX_LOG": str(tmp_path / "tmux.log"),
           "CLAUDE_REMOTE_SETTINGS": ""}
    out = subprocess.run([str(SCRIPT), *extra, str(tmp_path / "repo")], env=env, capture_output=True, text=True, check=True)
    return next(line for line in out.stdout.splitlines() if line.startswith("started session ")).split()[-1]


def test_server_and_session_for_one_repo_get_distinct_tmux_names(tmp_path):
    plain = _session_name(tmp_path)
    server = _session_name(tmp_path, "--server")
    assert server.startswith("claude-repo-server-")
    assert plain != server


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_script_passes_shellcheck():
    result = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout


ZSH = ["zsh", "-ic", 'claude "$@"', "claude"]


def test_account_runs_claude_through_the_shell_function_without_a_config_dir(tmp_path):
    command, _, _ = _start(tmp_path, extra=("--account", "burst"))
    assert command == ["env", "-u", "CLAUDE_CONFIG_DIR", *ZSH, "--account", "burst", "--remote-control", "my repo"]


def test_burst_is_the_burst_account(tmp_path):
    command, _, _ = _start(tmp_path, extra=("--burst",))
    assert command[3:] == [*ZSH, "--account", "burst", "--remote-control", "my repo"]


def test_with_is_passed_to_the_shell_function(tmp_path):
    command, _, _ = _start(tmp_path, extra=("--with", "idea,sonarqube"))
    assert command[3:5] == ["zsh", "-ic"]
    assert command[-4:] == ["--with", "idea,sonarqube", "--remote-control", "my repo"]


@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")
@pytest.mark.parametrize("chosen", [True, False])
def test_with_keeps_the_chosen_account_when_zshrc_sets_another(tmp_path, chosen):
    config_dir = tmp_path / "acct"
    config_dir.mkdir()
    extra = ("--with", "idea", *(("--config-dir", str(config_dir)) if chosen else ()))
    command, _, _ = _start(tmp_path, extra=extra)
    (tmp_path / ".zshrc").write_text(
        "export CLAUDE_CONFIG_DIR=/from/secrets\n"
        'claude() { print -r -- "${CLAUDE_CONFIG_DIR-unset}|$*" }\n'
    )
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "ZDOTDIR": str(tmp_path)}
    result = subprocess.run(command[command.index("zsh"):], env=env, capture_output=True, text=True, check=True)
    expected = str(config_dir) if chosen else "unset"
    assert result.stdout.strip() == f"{expected}|--with idea --remote-control my repo"


def test_account_and_with_apply_to_the_server(tmp_path):
    command, _, _ = _start(tmp_path, extra=("--server", "--account", "work", "--with", "idea"))
    assert command[3:] == [*ZSH, "--account", "work", "--with", "idea", "remote-control", "--name", "my repo"]


@pytest.mark.parametrize(
    "extra",
    [("--account", "Bad Name"), ("--with", "a b"), ("--with", "a,,b"), ("--account", "x", "--config-dir", "/tmp")],
)
def test_bad_account_or_with_exits_64(tmp_path, extra):
    (tmp_path / "repo").mkdir()
    result = subprocess.run([str(SCRIPT), *extra, str(tmp_path / "repo")], capture_output=True, text=True, check=False)
    assert result.returncode == 64


def test_account_and_with_change_the_session_name(tmp_path):
    names = {_session_name(tmp_path, *extra) for extra in [(), ("--account", "burst"), ("--with", "idea")]}
    assert len(names) == 3
