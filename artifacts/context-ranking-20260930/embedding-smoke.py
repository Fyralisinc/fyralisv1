"""One synthetic request using the existing adapter; no company data or semantic model."""
import json
import shlex
import time
from pathlib import Path
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.semantic_loop.state_embeddings import cosine_similarity, validate_vectors

# Fixed gate before calling the provider: each paraphrase must beat its word-sharing distractor.
cases = (
    ('Security signed off, so we can ship.',
     'What blocks deployment? Release requires independent assurance.',
     'What color are security uniforms? Security uniforms are blue.'),
    ('The customer will leave unless we restore service today.',
     'What threatens renewal? Unresolved availability failures put the account at risk.',
     'Where does the customer leave feedback? The customer leaves feedback in the portal.'),
)
key = None
for line in Path('/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/.env.openai').read_text().splitlines():
    parts = shlex.split(line, comments=True)
    if parts and parts[0] == 'export':
        parts = parts[1:]
    if len(parts) == 1 and parts[0].startswith('OPENAI_API_KEY='):
        key = parts[0].split('=', 1)[1]
if not key:
    raise SystemExit('No embedding credential found in the existing setup')
transport = OpenAIEmbeddingTransport(api_key=key)
texts = tuple(text for case in cases for text in case)
started = time.monotonic()
vectors = transport.embed(texts)
elapsed = time.monotonic() - started
validate_vectors(vectors, len(texts))
results = []
for index in range(len(cases)):
    query, relevant, distractor = vectors[index * 3:index * 3 + 3]
    relevant_score = cosine_similarity(query, relevant)
    distractor_score = cosine_similarity(query, distractor)
    results.append({'case': index + 1, 'relevant_similarity': relevant_score,
                    'distractor_similarity': distractor_score,
                    'passed': relevant_score > distractor_score})
receipt = {'model': transport.model_id, 'dimensions': transport.dimensions,
           'embedding_requests': 1, 'semantic_model_calls': 0, 'synthetic_texts': len(texts),
           'provider_wall_seconds': elapsed, 'token_usage': None, 'cost': None,
           'results': results, 'passed': all(row['passed'] for row in results)}
Path(__file__).with_suffix('.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
if not receipt['passed']:
    raise SystemExit(1)
