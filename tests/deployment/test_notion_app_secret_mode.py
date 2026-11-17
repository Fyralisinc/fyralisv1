"""The existing hardened nonroot pod can read fsGroup-projected app credentials."""

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("source", ["notion", "miro"])
def test_actual_nonroot_fsgroup_projection_reads_0440_and_rejects_world_access(tmp_path, source):
    image = os.environ.get("FYRALIS_NOTION_MODE_TEST_IMAGE")
    if not image:
        pytest.skip("requires an existing local qualification image, never pulls")
    prepare = """import json,os,pathlib
root=pathlib.Path('/fixture');os.chmod(root,0o755)
payload={'schema_version':'notion-oauth-app-credentials-v1','tenant_id':'tenant','connector_installation_id':None,'installation_generation':1,'client_id':'21111111-1111-4111-8111-111111111111','client_secret':'synthetic-app-secret','redirect_uri':'https://trial.example/oauth/notion/callback'}
for key,mode in [('good',0o440),('unsafe',0o444)]:
 p=root/key;p.write_text(json.dumps(payload));os.chown(p,0,65532);os.chmod(p,mode)
"""
    if source == "miro":
        prepare = (
            prepare.replace("notion-oauth-app", "miro-oauth-app")
            .replace(
                "'connector_installation_id':None",
                "'source_instance_id':'miro:source','connector_installation_id':'miro-connector'",
            )
            .replace("/oauth/notion/", "/oauth/miro/")
        )
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network",
            "none",
            "--user",
            "0:0",
            "-v",
            f"{tmp_path}:/fixture",
            image,
            "python",
            "-c",
            prepare,
        ],
        check=True,
        capture_output=True,
    )
    read = """import json,os
from pathlib import Path
from types import SimpleNamespace
from fyralis.app.notion_app_credentials import (
 NotionAppCredentialStoreV1,NotionAppConfigurationError)
from fyralis.app.source_onboarding_credential_custody import (
 KubernetesSecretTargetV1,MountedKubernetesSourceCredentialResolverV1)
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
assert os.geteuid()==65532 and os.getegid()==65532
root=Path('/fixture')
assert (root/'good').stat().st_uid==0 and (root/'good').stat().st_gid==65532
for key in ('good','unsafe'):
 target=KubernetesSecretTargetV1('fyralis','notion-app',key)
 store=NotionAppCredentialStoreV1.__new__(NotionAppCredentialStoreV1)
 store._config=SimpleNamespace(secret_mount_root=root,secret_target=target)
 store._current=lambda:None;store._connector=None;store._generation=1;store._tenant='tenant';store._callback='https://trial.example/oauth/notion/callback'
 store._mounted=MountedKubernetesSourceCredentialResolverV1(targets={'notion_app':target},mount_roots={'notion_app':root})
 store._reference=SourceSecretReferenceV1(secret_id='secret://kubernetes/fyralis/notion-app/'+key)
 try:
  app=store._load_mounted()
  assert key=='good' and app.client_secret.get_secret_value()=='synthetic-app-secret'
 except NotionAppConfigurationError:
  assert key=='unsafe'
print(json.dumps({'uid':os.geteuid(),'gid':os.getegid(),'0440_group_read':True,'world_access_denied':True}))
"""
    if source == "miro":
        read = (
            read.replace("notion_app_credentials", "miro_app_credentials")
            .replace("NotionApp", "MiroApp")
            .replace("notion-app", "miro-app")
            .replace("notion_app", "miro_app")
            .replace("/oauth/notion/", "/oauth/miro/")
            .replace(
                "store._connector=None",
                "store._connector='miro-connector';store._source='miro:source';store._expected_team=lambda:None",
            )
        )
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65532:65532",
            "-e",
            "PYTHONPATH=/current-src",
            "-v",
            f"{ROOT / 'src'}:/current-src:ro",
            "-v",
            f"{tmp_path}:/fixture:ro",
            image,
            "python",
            "-c",
            read,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == {
        "uid": 65532,
        "gid": 65532,
        "0440_group_read": True,
        "world_access_denied": True,
    }
