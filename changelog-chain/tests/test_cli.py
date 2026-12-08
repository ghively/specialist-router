from smchain import cli
from smchain.gitsource import build_repo
from smchain.mask import DEMO_SALT, SALT_ENV, resolve_salt


def test_salt_comes_from_the_environment_then_the_config(monkeypatch, capsys):
    monkeypatch.setenv(SALT_ENV, "from-env")
    assert resolve_salt({"mask_salt": "from-config"}) == "from-env"
    monkeypatch.delenv(SALT_ENV)
    assert resolve_salt({"mask_salt": "from-config"}) == "from-config"
    assert capsys.readouterr().err == ""


def test_public_salt_is_warned_about(monkeypatch, capsys):
    monkeypatch.setenv(SALT_ENV, "")
    assert resolve_salt({}) == DEMO_SALT
    assert SALT_ENV in capsys.readouterr().err


def test_run_masks_with_the_salt_from_the_environment(small_data, tmp_path, monkeypatch):
    seen = []
    real = cli.Masker
    monkeypatch.setattr(cli, "Masker", lambda salt: seen.append(salt) or real(salt))
    monkeypatch.setenv(SALT_ENV, "from-env")
    repo = build_repo(small_data, tmp_path / "repo")
    cli.main(["run", "--no-llm", "--limit", "3", "--repo", str(repo), "--tickets", str(small_data / "tickets.jsonl"),
              "--state", str(tmp_path / "state.pkl"), "--out", str(tmp_path / "log")])
    assert seen == ["from-env"]


def test_defaults_never_write_over_committed_files(monkeypatch):
    """demo and page, run with no arguments, may only write under ignored folders."""
    got = {}
    monkeypatch.setattr(cli, "cmd_demo", lambda a: got.update(demo=a))
    monkeypatch.setattr(cli, "cmd_page", lambda a: got.update(page=a))
    cli.main(["demo"])
    cli.main(["page"])
    for path in (got["demo"].out, got["demo"].page, got["page"].results, got["page"].out):
        assert path.startswith("results/latest"), path
