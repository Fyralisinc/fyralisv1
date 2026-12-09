"""The existing root-wheel release fence validates each inert nested plugin."""

import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.company_release import SAP_HELPER_FILES, _require_wheel_source_match


@pytest.fixture
def bundle(tmp_path):
    inputs = {
        "src/fyralis/__init__.py": '__version__ = "0.1.0"\n',
        "src/fyralis/gateway/compatibility.py": 'SCHEMA_VERSION = "gateway-v1"\n',
    }
    modules = {
        "web": "fyralis_gateway_web",
        "whatsapp": "fyralis_whatsapp",
        "sap_b1": "fyralis_sap_b1",
    }
    names = {
        "web": "fyralis-gateway-web",
        "whatsapp": "fyralis-whatsapp",
        "sap_b1": "fyralis-sap-b1",
    }
    for helper in SAP_HELPER_FILES:
        inputs[helper] = "native-helper-source:" + Path(helper).name
    for plugin, package in modules.items():
        inputs[f"plugins/{plugin}/python/src/{package}/__init__.py"] = f'PLUGIN = "{plugin}"\n'
        inputs[f"plugins/{plugin}/python/pyproject.toml"] = (
            '[project]\nname = "' + names[plugin] + '"\nrequires-python = ">=3.12,<3.13"\n'
        )
    for name, content in inputs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    candidate = hashlib.sha256()
    for name, content in sorted(inputs.items()):
        if name.startswith("src/fyralis/") and name.endswith(".py"):
            candidate.update(name.removeprefix("src/fyralis/").encode() + b"\0")
            candidate.update(hashlib.sha256(content.encode()).digest())
    pin = {"version": "0.1.0", "python_sources_sha256": candidate.hexdigest()}

    def build(mutation=None):
        wheel_path = tmp_path / "artifacts/fyralis-0.1.0-py3-none-any.whl"
        wheel_path.parent.mkdir(exist_ok=True)
        with ZipFile(wheel_path, "w") as root_wheel:
            for name, content in inputs.items():
                if name.startswith("src/fyralis/"):
                    root_wheel.writestr(name.removeprefix("src/"), content)
            for helper in SAP_HELPER_FILES:
                root_wheel.writestr("fyralis/sap_b1_helper/" + Path(helper).name, inputs[helper])
            for plugin, package in modules.items():
                data = BytesIO()
                with ZipFile(data, "w") as nested:
                    source = inputs[f"plugins/{plugin}/python/src/{package}/__init__.py"]
                    if mutation == "source" and plugin == "web":
                        source += "changed = True\n"
                    nested.writestr(package + "/__init__.py", source)
                    nested.writestr(
                        package + "/_core_pin.json",
                        json.dumps(
                            pin
                            | (
                                {"python_sources_sha256": "0" * 64}
                                if mutation == "candidate" and plugin == "web"
                                else {}
                            )
                        ),
                    )
                    dependency = "fyralis==0.1.0"
                    if mutation == "dependency" and plugin == "web":
                        dependency = "fyralis>=0.1.0"
                    nested.writestr(
                        names[plugin].replace("-", "_") + ".dist-info/METADATA",
                        f"Name: {names[plugin]}\nVersion: 0.1.0\n"
                        f"Requires-Dist: {dependency}\nRequires-Python: >=3.12,<3.13\n",
                    )
                    if mutation == "entrypoint" and plugin == "web":
                        nested.writestr(
                            "web.dist-info/entry_points.txt",
                            "[console_scripts]\nforged = os:system\n",
                        )
                    if mutation == "package" and plugin == "web":
                        nested.writestr("unselected/__init__.py", "")
                if mutation != "strip_all":
                    root_wheel.writestr(
                        "fyralis/gateway_plugins/" + names[plugin] + ".whl", data.getvalue()
                    )
            if mutation == "fourth":
                root_wheel.writestr("fyralis/gateway_plugins/unselected.whl", b"not a plugin")
        files = {
            name: hashlib.sha256(content.encode()).hexdigest() for name, content in inputs.items()
        }
        if mutation == "missing_helper":
            del files[SAP_HELPER_FILES[0]]
        if mutation == "strip_all":
            files = {
                name: digest for name, digest in files.items() if not name.startswith("plugins/")
            }
        files[wheel_path.relative_to(tmp_path).as_posix()] = hashlib.sha256(
            wheel_path.read_bytes()
        ).hexdigest()
        return files

    return tmp_path, build


@pytest.mark.parametrize(
    "mutation",
    [
        "source",
        "candidate",
        "dependency",
        "entrypoint",
        "package",
        "fourth",
        "missing_helper",
        "strip_all",
    ],
)
def test_root_release_nested_plugin_source_metadata_and_candidate_reject_then_correct(
    bundle, mutation
):
    root, build = bundle
    _require_wheel_source_match(root, build())
    with pytest.raises(ValueError):
        _require_wheel_source_match(root, build(mutation))
    _require_wheel_source_match(root, build())
