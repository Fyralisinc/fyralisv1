# Module and function catalogue

This catalogue contains explanations, signatures and source metadata, not complete source code. Read the authored architecture/removal register first. File and function counts describe the declared audit scope, not runtime reachability or a claim that every line of shared subsystems was reviewed.

| Module | Owner | Selected functions | Declared fields | Source matches prior reconstruction |
| --- | --- | --- | --- | --- |
| [src/fyralis/app/learning_worker.py](src-fyralis-app-learning_worker.md) | Cohort and worker control | 18 | 0 | False |
| [src/fyralis/app/learning_goals.py](src-fyralis-app-learning_goals.md) | Authorized Goal-facing Learning reader | 8 | 0 | True |
| [src/fyralis/app/pilot_worker.py](src-fyralis-app-pilot_worker.md) | Configured automation cycle | 6 | 0 | True |
| [src/fyralis/app/goal_reasoning.py](src-fyralis-app-goal_reasoning.md) | Goal orchestration adapter | 21 | 0 | True |
| [src/fyralis/semantic_loop/scientific_learning.py](src-fyralis-semantic_loop-scientific_learning.md) | Native research lifecycle | 172 | 236 | True |
| [src/fyralis/semantic_loop/learning.py](src-fyralis-semantic_loop-learning.md) | Trusted learned-State admission | 25 | 103 | True |
| [src/fyralis/semantic_loop/learning_assessment.py](src-fyralis-semantic_loop-learning_assessment.md) | Assessment and clause admission | 3 | 21 | True |
| [src/fyralis/semantic_loop/learning_pending.py](src-fyralis-semantic_loop-learning_pending.md) | Durable fair backlog | 4 | 0 | True |
| [src/fyralis/semantic_loop/learning_work.py](src-fyralis-semantic_loop-learning_work.md) | Fair work selection | 1 | 4 | True |
| [src/fyralis/semantic_loop/learning_goals.py](src-fyralis-semantic_loop-learning_goals.md) | Learning/Goal typed dependency | 5 | 16 | True |
| [src/fyralis/semantic_loop/learning_reference_repair.py](src-fyralis-semantic_loop-learning_reference_repair.md) | Bounded reference correction | 9 | 8 | True |
| [src/fyralis/semantic_loop/learning_inquiry_review.py](src-fyralis-semantic_loop-learning_inquiry_review.md) | Inquiry novelty correction | 3 | 7 | True |
| [src/fyralis/semantic_loop/learning_inquiry_repair.py](src-fyralis-semantic_loop-learning_inquiry_repair.md) | Inquiry basis correction | 2 | 2 | True |
| [src/fyralis/semantic_loop/capabilities.py](src-fyralis-semantic_loop-capabilities.md) | Capability domain contract | 16 | 86 | True |
| [src/fyralis/semantic_loop/capability_store.py](src-fyralis-semantic_loop-capability_store.md) | Capability versions and publication | 20 | 9 | True |
| [src/fyralis/semantic_loop/investigations.py](src-fyralis-semantic_loop-investigations.md) | Durable unknown and settlement | 45 | 44 | True |
| [src/fyralis/semantic_loop/inquiry_lookup.py](src-fyralis-semantic_loop-inquiry_lookup.md) | Inquiry lookup delivery | 5 | 13 | True |
| [src/fyralis/semantic_loop/inquiry_view.py](src-fyralis-semantic_loop-inquiry_view.md) | Inquiry display projection | 1 | 5 | True |
| [src/fyralis/providers/learning_wire.py](src-fyralis-providers-learning_wire.md) | Current model effect contract | 15 | 0 | True |
| [src/fyralis/providers/learning_handles.py](src-fyralis-providers-learning_handles.md) | Issued reference identity | 11 | 0 | True |
| [src/fyralis/providers/learning_material.py](src-fyralis-providers-learning_material.md) | Conversation material delivery | 21 | 98 | True |
| [src/fyralis/providers/capability_wire.py](src-fyralis-providers-capability_wire.md) | Capability wire adapter | 6 | 0 | True |
| [src/fyralis/providers/conversation_usage.py](src-fyralis-providers-conversation_usage.md) | Physical invocation budget | 16 | 17 | True |
| [src/fyralis/providers/model_budget.py](src-fyralis-providers-model_budget.md) | Alternative generic model adapter | 30 | 49 | True |
| [src/fyralis/providers/codex_transport.py](src-fyralis-providers-codex_transport.md) | CLI physical process lifecycle | 20 | 8 | False |
| [src/fyralis/providers/codex_cli.py](src-fyralis-providers-codex_cli.md) | Physical research conversation adapter | 52 | 0 | False |
| [src/fyralis/providers/codex_search_mcp.py](src-fyralis-providers-codex_search_mcp.md) | Authenticated tool transport | 74 | 0 | True |
| [src/fyralis/retrieval/postgres.py](src-fyralis-retrieval-postgres.md) | Fresh authorized original-source boundary | 15 | 0 | False |
| [src/fyralis/semantic_loop/object_states.py](src-fyralis-semantic_loop-object_states.md) | Observed/learned State lifecycle | 6 | 0 | True |
| [src/fyralis/app/compose.py](src-fyralis-app-compose.md) | Current composition root | 1 | 0 | True |
| [src/fyralis/app/capability_inquiries.py](src-fyralis-app-capability_inquiries.md) | Targeted capability research adapter | 15 | 20 | True |
| [src/fyralis/app/capability_requests.py](src-fyralis-app-capability_requests.md) | Controlled human request workflow | 29 | 10 | True |
| [src/fyralis/app/preparation.py](src-fyralis-app-preparation.md) | Prepared-input reuse and Goal adapter | 17 | 4 | True |
| [src/fyralis/app/workflow_learning.py](src-fyralis-app-workflow_learning.md) | Optional verified-work teaching adapter | 5 | 0 | True |
| [src/fyralis/semantic_loop/runtime.py](src-fyralis-semantic_loop-runtime.md) | Semantic configuration contract | 0 | 0 | True |
| [src/fyralis/semantic_loop/api.py](src-fyralis-semantic_loop-api.md) | Shared semantic API boundary | 0 | 0 | True |
| [src/fyralis/semantic_loop/capability_inquiries.py](src-fyralis-semantic_loop-capability_inquiries.md) | Targeted inquiry domain contract | 2 | 18 | True |
| [src/fyralis/answering/service.py](src-fyralis-answering-service.md) | Answer dependency authorization | 5 | 0 | True |
| [src/fyralis/product/ask.py](src-fyralis-product-ask.md) | Product Ask consumer boundary | 0 | 0 | True |
| [src/fyralis/product/goals.py](src-fyralis-product-goals.md) | Product Goal consumer boundary | 0 | 0 | True |
| [scripts/serve_company_preview.py](scripts-serve_company_preview.md) | Local pilot composition and persisted usage | 11 | 0 | True |
| [scripts/run_current.py](scripts-run_current.md) | Alternate executable composition root | 12 | 0 | True |
