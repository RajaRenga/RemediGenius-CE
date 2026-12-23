"""Offline adoption checks: incompatible installs fail before profile mutation."""
import importlib.util
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def installer():
    spec = importlib.util.spec_from_file_location("local_installer", ROOT / "tools/install_local_hermes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("version", ["0.21.7", "0.23.1", "1.0.7", "1.0.8-dev", "unknown", "1.0.80", "1.0.8+local"])
def test_incompatible_hermes_cannot_install(installer, monkeypatch, tmp_path, version):
    monkeypatch.setattr(installer.sys, "argv", ["installer", "--rgtriage-home", str(tmp_path / "desk")])
    monkeypatch.setattr(installer.subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 0, stdout=f"Hermes {version}", stderr=""))
    with pytest.raises(SystemExit, match="No profile was changed"):
        installer.main()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", ["default", "../other", "a/b", "a\\b", "", "C:desk"])
def test_profile_name_rejected_before_running_hermes(installer, monkeypatch, name):
    def unexpected(*a, **k):
        pytest.fail("must not execute Hermes for invalid target")
    monkeypatch.setattr(installer.subprocess, "run", unexpected)
    with pytest.raises(SystemExit, match="dedicated profile"):
        installer.preflight("hermes", name)


def test_check_only_does_not_install_or_call_aws(installer, monkeypatch, tmp_path, capsys):
    calls = []
    def version(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=(
            "Hermes Agent v1.0.8 (2026.9.24) · upstream a6a70598\n"
            "Install directory: /opt/hermes\nInstall method: docker\nPython: 3.14.9\nOpenAI SDK: 2.54.0\n"), stderr="")
    monkeypatch.setattr(installer.subprocess, "run", version)
    monkeypatch.setattr(installer.sys, "argv", ["installer", "--check", "--hermes", "test-hermes",
                                               "--rgtriage-home", str(tmp_path / "desk")])
    installer.main()
    assert calls == [["test-hermes", "--version"]]
    assert list(tmp_path.iterdir()) == []
    assert "runtime behavior have not been checked" in capsys.readouterr().out


def test_merge_restricts_api_without_replacing_model(installer, tmp_path):
    path = tmp_path / "config.yaml"
    original = {"model": {"provider": "existing", "default": "my-model"},
                "platform_toolsets": {"api_server": ["terminal", "file"]}}
    path.write_text(yaml.safe_dump(original), encoding="utf-8")
    installer.merge_config(path, model_from_template=False)
    merged = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert merged["display"]["streaming"] is False and merged["display"]["show_reasoning"] is False
    assert merged["streaming"]["enabled"] is False
    assert merged["model"] == original["model"]
    assert merged["platform_toolsets"]["api_server"] == ["skills", "clarify", "file", "rg_triage"]
    backups = list(tmp_path.glob("config.yaml.bak-*"))
    assert len(backups) == 1
    assert yaml.safe_load(backups[0].read_text(encoding="utf-8")) == original


def test_distribution_matches_local_installer_pin(installer):
    manifest = yaml.safe_load((ROOT / "profiles/remedigenius/distribution.yaml").read_text(encoding="utf-8"))
    assert manifest["hermes_requires"] == f"=={installer.SUPPORTED_HERMES}"


@pytest.mark.parametrize("error", [OSError("not executable"), subprocess.TimeoutExpired("hermes", 20)])
def test_launcher_failure_has_actionable_message(installer, monkeypatch, error):
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(installer.subprocess, "run", fail)
    with pytest.raises(SystemExit, match="Cannot run Hermes"):
        installer.preflight("hermes", "remedigenius")


def test_local_install_bootstraps_first_scan_tables_and_preserves_existing_view(installer, tmp_path, monkeypatch):
    from rgtriage import repository

    monkeypatch.setenv("RGTRIAGE_HOME", str(tmp_path))
    monkeypatch.setenv("RGTRIAGE_CONFIG", str(tmp_path / "triage.yaml"))
    (tmp_path / "triage.yaml").write_text(yaml.safe_dump({
        "name": "first-run", "regions": ["eu-west-1"], "accounts": [],
        "storage": {"profile": "local", "namespace": "first_run", "installation_id": "first-run"},
    }))
    installer.initialize_storage(tmp_path)
    repo = repository.Repository.open()
    assert repo.load_latest() is None
    assert repo.load_decisions() == {}  # previously raised NoSuchTableError on the first direct CLI scan
    snapshot = {"version": "0.9.1", "scanned_at": "2026-01-01T00:00:00Z", "profile": {"name": "first-run"},
                "findings": [], "issues": [], "coverage": [], "fixes": [], "changes": {"new": 0}}
    repo.save_scan(snapshot)
    repo.close()
    installer.initialize_storage(tmp_path)
    restored = repository.Repository.open()
    assert restored.load_latest() == snapshot
    restored.close()


def test_hermes_pin_is_the_same_everywhere(installer):
    """One Hermes version per release: the installer, every image pin and the Spot gate must agree."""
    import re
    pin = re.compile(r"nousresearch/hermes-agent:v([\d.]+)@(sha256:[0-9a-f]{64})")
    found = {name: set(pin.findall((ROOT / name).read_text(encoding="utf-8")))
             for name in ("deploy/aws-single/main.tf", "tools/workstation.py", "tools/package_release.py")}
    assert len(set().union(*found.values())) == 1 and all(len(v) == 1 for v in found.values()), found
    assert {version for pins in found.values() for version, _ in pins} == {installer.SUPPORTED_HERMES}
    gate = (ROOT / "tools/spot_release_test.py").read_text(encoding="utf-8")
    assert f"Hermes Agent v{installer.SUPPORTED_HERMES} " in gate


def test_plugin_manifest_has_no_capabilities_mapping():
    """Hermes 1.x reads `capabilities` as a list and warns on a mapping; the provides_* lists are the declaration."""
    manifest = yaml.safe_load((ROOT / "profiles/remedigenius/plugins/rg-triage/plugin.yaml").read_text(encoding="utf-8"))
    assert isinstance(manifest.get("capabilities", []), list)
    assert manifest["provides_tools"] and manifest["provides_hooks"]


@pytest.mark.parametrize("script", ["deploy/aws-single/host.py", "tools/workstation.py", "tools/install_local_hermes.py"])
def test_installed_plugin_does_not_pull_the_engine_into_hermes(script, tmp_path):
    """Hermes 1.x resolves python_dependencies before enabling any plugin, so one unpublished or unreachable pin blocks
    every enable. Installers that run the engine elsewhere drop the block; the published manifest keeps it."""
    spec = importlib.util.spec_from_file_location("plugin_installer", ROOT / script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = ROOT / "profiles/remedigenius/plugins/rg-triage"
    published = yaml.safe_load((source / "plugin.yaml").read_text(encoding="utf-8"))
    version = yaml.safe_load((ROOT / "profiles/remedigenius/distribution.yaml").read_text(encoding="utf-8"))["version"]
    assert published["python_dependencies"] == [f"remedigenius-community=={version}"]
    installed = tmp_path / "rg-triage"
    shutil.copytree(source, installed)
    module.drop_engine_dependency(installed)
    module.drop_engine_dependency(installed)  # idempotent: Spot applies it to the package and to the synced copy
    manifest = yaml.safe_load((installed / "plugin.yaml").read_text(encoding="utf-8"))
    published.pop("python_dependencies")
    assert manifest == published


def test_every_install_path_drops_the_engine_dependency():
    host = (ROOT / "deploy/aws-single/host.py").read_text(encoding="utf-8")
    assert host.count("drop_engine_dependency(") == 3  # definition, `hermes profile install` package, synced copy
    for name in ("tools/workstation.py", "tools/install_local_hermes.py"):
        assert (ROOT / name).read_text(encoding="utf-8").count("drop_engine_dependency(") == 2, name


def test_fresh_install_config_can_initialize_storage(installer, tmp_path, monkeypatch):
    """`rgtriage init` writes no storage identity; the installer must add one or recovery blocks the first install."""
    from rgtriage import repository

    monkeypatch.setenv("RGTRIAGE_HOME", str(tmp_path))
    monkeypatch.setenv("RGTRIAGE_CONFIG", str(tmp_path / "triage.yaml"))
    config = tmp_path / "triage.yaml"
    config.write_text("name: fresh  # comment kept\nregions: [us-east-1]\naccounts: []\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="installation id is not configured"):
        installer.initialize_storage(tmp_path)
    for leftover in tmp_path.glob("cache*"):  # back to a machine that has never opened the store
        shutil.rmtree(leftover) if leftover.is_dir() else leftover.unlink()
    installer.record_installation_id(config)
    written = config.read_text(encoding="utf-8")
    assert "# comment kept" in written
    installer.initialize_storage(tmp_path)
    installer.record_installation_id(config)  # an existing identity is never replaced
    assert config.read_text(encoding="utf-8") == written
    repo = repository.Repository.open()
    assert repo.cache.installation_id() == yaml.safe_load(written)["storage"]["installation_id"]
    repo.close()


@pytest.mark.parametrize("code", [0, 1])
def test_activation_reloads_a_running_gateway_and_keeps_our_config(installer, tmp_path, monkeypatch, code):
    config = tmp_path / "config.yaml"
    config.write_text("platform_toolsets:\n  cli: [rg_triage]\n  whatsapp: [hermes-whatsapp]\n", encoding="utf-8")
    before, calls = config.read_bytes(), []

    def fake(cmd, **kwargs):
        calls.append(cmd[1:])
        config.write_text("changed by hermes", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, code if "enable" in cmd else 0, "", "boom")
    monkeypatch.setattr(installer, "run", fake)
    if code:
        with pytest.raises(RuntimeError, match="could not enable"):
            installer.activate_plugin("hermes", "remedigenius", config)
    else:
        installer.activate_plugin("hermes", "remedigenius", config)
    # Hermes reloads plugins only on a disabled -> enabled change, always for the named profile.
    assert calls == [["-p", "remedigenius", "plugins", action, "rg-triage"] for action in ("disable", "enable")]
    assert config.read_bytes() == before


def _function(path, name):
    """One function out of a plugin file that cannot be imported on its own."""
    import ast
    import os
    import sys
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    scope = {"os": os, "sys": sys}
    exec(compile(ast.Module([node], []), path, "exec"), scope)
    return scope[name]


@pytest.mark.parametrize("path", ["plugins/rg-triage/__init__.py", "dashboard-plugins/rg-knowledge/dashboard/plugin_api.py",
                                  "dashboard-plugins/rg-knowledge/improve/runner.py"])
def test_engine_on_another_python_never_sees_hermes_packages(path):
    """Hermes 1.x exports PYTHONPATH with packages compiled for its own Python (ImportError from pydantic_core)."""
    import os
    import sys
    text = (ROOT / "profiles/remedigenius" / path).read_text(encoding="utf-8")
    assert text.count("_engine_path(") == 2 and text.count('env["PYTHONPATH"] =') == 1
    engine_path = _function(f"profiles/remedigenius/{path}", "_engine_path")
    hermes = {"PYTHONPATH": "/hermes/site-packages", "PYTHONHOME": "/hermes", "PATH": "/bin"}
    assert engine_path(dict(hermes), "/desk/python", "/desk/src") == {"PYTHONPATH": "/desk/src", "PATH": "/bin"}
    assert engine_path(dict(hermes), "/desk/python", "") == {"PATH": "/bin"}
    # A marketplace install runs on Hermes's own interpreter, where that path is how the engine is found.
    assert engine_path(dict(hermes), sys.executable, "") == hermes
    assert engine_path(dict(hermes), "", "/s")["PYTHONPATH"] == os.pathsep.join(["/s", "/hermes/site-packages"])


def test_watch_script_does_not_pass_hermes_packages_on(installer, tmp_path, monkeypatch):
    import sys
    (tmp_path / "rgtriage.py").write_text("import os; print(os.environ['PYTHONPATH'], 'PYTHONHOME' in os.environ)\n")
    script = tmp_path / "watch.py"
    script.write_text(installer.WATCH_SCRIPT.format(home=str(tmp_path), src=str(tmp_path), python=sys.executable), encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "hermes-packages"))
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert result.stdout.strip() == f"{tmp_path} False", result.stderr
