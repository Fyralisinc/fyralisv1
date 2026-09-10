"""One live resumption-selection control on an unchanged historical discovery packet."""
import json
from pathlib import Path
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryRequest, normalize_learning_discovery, validate_learning_discovery
from scripts.run_changing_company_story import RecordingTransport
root=Path(__file__).parent/'resumption-control';root.mkdir(exist_ok=False)
rows=json.loads(Path('artifacts/evaluation/rook-full-semantic-review-v1/learning-discovery.json').read_text())
row=rows[3]
request=LearningDiscoveryRequest.model_validate(row['model_request'],strict=False)
(root/'request.json').write_text(request.model_dump_json(indent=2))
(root/'baseline.json').write_text(json.dumps(row['model_response'],indent=2))
provider=CodexCliProvider(CodexCliConfig(timeout_seconds=300),runner=RecordingTransport(root,limit=1))
output=provider.discover_learning(request)
(root/'raw-response.json').write_text(output.model_dump_json(indent=2))
output=normalize_learning_discovery(request,output)
validate_learning_discovery(request,output)
(root/'response.json').write_text(output.model_dump_json(indent=2))
print([(s.ordinal,s.resume_investigation_id,s.hypothesis,s.why_useful) for s in output.seeds],flush=True)
