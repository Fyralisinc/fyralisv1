"""Actual candidate wheels, installed outside checkout, including root-sdist rebuild."""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ("fyralis_gateway_web", "fyralis_whatsapp", "fyralis_sap_b1")


def run(argv, *, cwd, env=None):
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, capture_output=True)
    assert result.returncode == 0, (argv, result.stdout[-3000:], result.stderr[-3000:])
    return result


@pytest.fixture(scope="module")
def installed_candidate():
    # The installed native gate is a separate process after this pytest session.
    # Retain its explicitly owned artifact until that consumer/cleanup completes.
    directory = Path(tempfile.mkdtemp(prefix="fyralis-gateway-installed-"))
    (directory / ".gateway-proof-owner").write_text("gateway-core-v1-20261207\n")
    wheels = directory / "wheels"
    wheels.mkdir()
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.update(SOURCE_DATE_EPOCH="1796601600", UV_PYTHON_DOWNLOADS="never")
    run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(wheels)],
        cwd=ROOT,
        env=env,
    )
    (root_wheel,) = wheels.glob("fyralis-*.whl")
    with ZipFile(root_wheel) as archive:
        nested = [
            name
            for name in archive.namelist()
            if name.startswith("fyralis/gateway_plugins/") and name.endswith(".whl")
        ]
        assert len(nested) == 3
        for name in nested:
            (wheels / Path(name).name).write_bytes(archive.read(name))
    installed = directory / "installed"
    run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-index",
            "--no-deps",
            "--python",
            sys.executable,
            "--target",
            str(installed),
            str(root_wheel),
        ],
        cwd=directory,
        env=env,
    )
    # Core alone is usable while plugins are disabled; no optional source client loads.
    run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys;sys.path.insert(0,sys.argv[1]);import fyralis.gateway.core;assert not any(n.startswith(('fyralis.product','fyralis.app','fyralis.connectors','fyralis.ingestion','fyralis_sap_b1','fyralis_whatsapp','fyralis_gateway_web')) for n in sys.modules);import fyralis.app.source_gateway_runtime;assert not any(n in sys.modules for n in ('pyodbc','hdbcli','clr','fyralis_sap_b1','fyralis_whatsapp','fyralis_gateway_web'))",
            str(installed),
        ],
        cwd=directory,
        env=env,
    )
    plugin_wheels = sorted(path for path in wheels.glob("*.whl") if path != root_wheel)
    run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-index",
            "--no-deps",
            "--python",
            sys.executable,
            "--target",
            str(installed),
            *(str(path) for path in plugin_wheels),
        ],
        cwd=directory,
        env=env,
    )
    return directory, wheels, root_wheel, installed, env


def test_actual_installed_packages_pin_origins_helper_schema_and_entrypoint(installed_candidate):
    directory, wheels, root_wheel, installed, env = installed_candidate
    script = r"""
import hashlib, importlib, importlib.metadata, json, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
installed=Path(sys.argv[1]).resolve()
import fyralis
from fyralis.gateway.compatibility import core_candidate_digest
modules=('fyralis_gateway_web','fyralis_whatsapp.adapter','fyralis_sap_b1')
for name in modules:
    module=importlib.import_module(name)
    assert Path(module.__file__).resolve().is_relative_to(installed), (name,module.__file__)
for name,module in tuple(sys.modules.items()):
    if name.startswith('fyralis') and getattr(module,'__file__',None):
        assert Path(module.__file__).resolve().is_relative_to(installed),(name,module.__file__)
assert not any(name in sys.modules for name in ('pyodbc','hdbcli','clr'))
for package in ('fyralis_gateway_web','fyralis_whatsapp','fyralis_sap_b1'):
    pin=json.loads((installed/package/'_core_pin.json').read_text())
    assert pin=={'version':fyralis.__version__,'python_sources_sha256':core_candidate_digest(installed/'fyralis')}
schema=installed/'fyralis/connectors/sap_b1/real_schema_v2.json'
assert hashlib.sha256(schema.read_bytes()).hexdigest()=='01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4'
helpers=list((installed/'fyralis/sap_b1_helper').iterdir())
assert len(helpers)==15 and not any(path.suffix in {'.dll','.exe','.pdb'} for path in helpers)
entry=next(item for item in importlib.metadata.entry_points(group='console_scripts') if item.name=='fyralis-source-gateway')
assert entry.value=='fyralis.app.source_gateway_runtime:main'
from fyralis.app.source_gateway_runtime import main
sys.argv=['fyralis-source-gateway','--help']
try: main()
except SystemExit as result: assert result.code==0
print('installed core + 3 pinned plugins; native helper/schema/entrypoint: PASS')
"""
    result = run([sys.executable, "-I", "-c", script, str(installed)], cwd=directory, env=env)
    assert "entrypoint: PASS" in result.stdout
    # Preserve a concrete artifact pointer for the separate release-validator and
    # installed native journey checks; this contains no credential or tenant data.
    Path("/tmp/fyralis-gateway-installed-artifacts-20261207.json").write_text(
        json.dumps(
            {
                "directory": str(directory),
                "wheels": str(wheels),
                "root_wheel": str(root_wheel),
                "installed": str(installed),
                "owner_marker": ".gateway-proof-owner",
                "sha256": {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in wheels.glob("*.whl")
                },
            },
            indent=2,
        )
    )


def test_mismatched_installed_candidate_refuses_before_plugin_ownership(installed_candidate):
    directory, _, _, installed, env = installed_candidate
    pin = installed / "fyralis_whatsapp/_core_pin.json"
    original = pin.read_bytes()
    try:
        value = json.loads(original)
        value["python_sources_sha256"] = "f" * 64
        pin.write_text(json.dumps(value))
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import sys;sys.path.insert(0,sys.argv[1]);import fyralis_whatsapp.adapter",
                str(installed),
            ],
            cwd=directory,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0 and "installed core candidate differ" in result.stderr
    finally:
        pin.write_bytes(original)


def test_root_sdist_contains_build_inputs_and_rebuilds_three_pinned_wheels(installed_candidate):
    directory, _, _, _, env = installed_candidate
    output = directory / "sdist"
    output.mkdir()
    run(
        [sys.executable, "-m", "hatchling", "build", "-t", "sdist", "-d", str(output)],
        cwd=ROOT,
        env=env,
    )
    (archive,) = output.glob("*.tar.gz")
    with tarfile.open(archive) as stream:
        stream.extractall(output, filter="data")
    (source,) = (path for path in output.iterdir() if path.is_dir())
    rebuilt = directory / "rebuilt"
    run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(rebuilt)],
        cwd=source,
        env=env,
    )
    (wheel,) = rebuilt.glob("*.whl")
    with ZipFile(wheel) as stream:
        assert (
            len(
                [
                    name
                    for name in stream.namelist()
                    if name.startswith("fyralis/gateway_plugins/") and name.endswith(".whl")
                ]
            )
            == 3
        )
    # Individual plugins deliberately support candidate wheels only; a detached
    # sdist must refuse explicitly instead of failing later on an external path.
    for plugin in ("web", "whatsapp", "sap_b1"):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "hatchling",
                "build",
                "-t",
                "sdist",
                "-d",
                str(directory / "refused"),
            ],
            cwd=ROOT / "plugins" / plugin / "python",
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0 and "controlled candidate wheels only" in result.stderr
