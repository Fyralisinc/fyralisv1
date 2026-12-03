# Declared contract connections

This index connects selected types to their declared function input/return annotations and containing fields. It complements the authored allowed-flow/ownership table; it is not permission, actual dynamic wiring or a complete producer graph. Input signatures are token-scanned, so names in defaults/forward annotations can be candidates too. Unannotated uses, external types and callbacks need the function/source account. Same-named type definitions are marked ambiguous rather than guessed.

A declared return is a typed producer contract, not proof that the function actually constructed or returned the value on a particular run. A field reference is containment, not a write authority.

## `BackgroundLearningWorker`

Owner/component and 0 declared fields: [src/fyralis/app/learning_worker.py](modules/src-fyralis-app-learning_worker.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `GoalLearningReader`

Owner/component and 0 declared fields: [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `PilotAutomationLoop`

Owner/component and 0 declared fields: [src/fyralis/app/pilot_worker.py](modules/src-fyralis-app-pilot_worker.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `GoalReasoningSession`

Owner/component and 0 declared fields: [src/fyralis/app/goal_reasoning.py](modules/src-fyralis-app-goal_reasoning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `GoalReasoningCoordinator.pending` | [src/fyralis/app/goal_reasoning.py](modules/src-fyralis-app-goal_reasoning.md) | False |
| declared_input_signature | `GoalReasoningCoordinator.run_session` | [src/fyralis/app/goal_reasoning.py](modules/src-fyralis-app-goal_reasoning.md) | False |

## `GoalReasoningCoordinator`

Owner/component and 0 declared fields: [src/fyralis/app/goal_reasoning.py](modules/src-fyralis-app-goal_reasoning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `LearningFrontierEntry`

Owner/component and 8 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `LearningMaterialDelivery.__init__` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `LearningDiscoveryRequest.frontier_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningSeedProposal`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningSeedProposal.ordered_references` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryRequest.required_challenges` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryRequest.required_subjects` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryOutput.seeds` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningInvestigationContext`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._decide_inquiry` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryRequest.resumable_investigations` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.investigation` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.investigation` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `MaterialContext.inquiry` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `LearningOwnerCandidate`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._owners_and_active` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryRequest.subject_candidates` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.owner_candidates` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.owner_candidates` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `MaterialContext.owners` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `LearningPendingQuestion`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._pending_question_records` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._pending_publication_questions` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningDiscoveryRequest.pending_publication_questions` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningDiscoveryRequest`

Owner/component and 18 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningDiscoveryRequest.ordered_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `ScientificLearningModel.discover_learning` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningPassModel.run_learning_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `normalize_learning_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_discovery_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_learning_contexts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._insert_frontier_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._validate_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `render_learning_discovery_prompt` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `CodexCliProvider.discover_learning` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.run_learning_pass_with_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_learning_discovery_schema` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_ReviewedWorkflowLearning.run_learning_pass_with_tools` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |

## `LearningDiscoveryOutput`

Owner/component and 1 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningDiscoveryOutput.unique_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `ScientificLearningModel.discover_learning` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningPassModel.run_learning_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `normalize_learning_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `normalize_learning_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_pass_with_tools.select` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._record_frontier_response` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._validate_discovery` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._complete_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `CodexCliProvider.discover_learning` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.run_learning_pass_with_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `_learning_discovery_from_wire` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_ReviewedWorkflowLearning.run_learning_pass_with_tools` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |

## `LearningSearchRound`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._execute_search` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._merge_search_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.search_rounds` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHistoryReadReceipt`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._read_history_page` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.history_read_receipts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.history_read_receipts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisRequest`

Owner/component and 32 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisRequest.issued_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `learning_explanation_current` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `learning_source_progress` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `incomplete_learning_reads` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `learning_publication_readiness` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningHypothesisBatchRequest.individual_requests` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `batch_learning_hypothesis_requests` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_assessment_references` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `ScientificLearningModel.test_learning_hypothesis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningConversationModel.test_learning_hypothesis_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `normalize_learning_hypothesis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._capability_provider_ids` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_native_question.save_read_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_resumed_learning_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_learning_contexts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._load_learning_conversation` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._pending_question_records` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._read_history_page` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._acknowledge_batched_hypothesis_outputs` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._call_hypothesis_model` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._inquiry_review_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._retain_publication_review` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_publication_review` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_pending_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.search_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.search_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._reuse_delivered_source_pages` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._reuse_delivered_source_pages` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.submit_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._normalize_legacy_source_scopes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._normalize_legacy_source_scopes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_source_searches` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_source_searches_many` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._merge_search_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._merge_search_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._merge_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._merge_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._new_inquiry_effect` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._apply_final_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._finish_transition` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._decide_inquiry` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._trusted_owner` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._inquiry_source_basis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `render_learning_hypothesis_prompt` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `learning_hypothesis_stage` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `prepare_reference_repair` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `unsupported_quote_feedback` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `complete_learning_inquiry_review` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_input_signature | `prepare_inquiry_basis_repair` | [src/fyralis/semantic_loop/learning_inquiry_repair.py](modules/src-fyralis-semantic_loop-learning_inquiry_repair.md) | False |
| declared_input_signature | `PostgresCapabilityStore.publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore._publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `learning_effect_schema` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `learning_effect_instructions` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `learning_effect_phase_issues` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `decode_learning_effect` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `learning_effect_policy_issues` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `material_entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `material_context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `read_material` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `LearningMaterialDelivery.entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `LearningMaterialDelivery.read` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `LearningMaterialDelivery.missing_bodies` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `LearningMaterialDelivery.context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `CodexCliProvider.test_learning_hypothesis` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider._learning_question_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.test_learning_hypothesis_with_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_validate_learning_hypothesis_references` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `CapabilityInquiryService.authorize_review_disclosure` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityInquiryService._issued` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_input_signature | `CapabilityInquiryService._authorize_disclosure` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_input_signature | `validate_capability_need_result` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `_LearningHypothesisAttempt.model_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.initial` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.current` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.authorize_view` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningProposal`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._trusted_owner` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisOutput.proposal` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisOutput`

Owner/component and 13 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisOutput.decision_shape` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_assessment_references` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_basis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `ScientificLearningModel.test_learning_hypothesis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningConversationModel.test_learning_hypothesis_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningConversationModel.test_learning_hypothesis_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `normalize_learning_hypothesis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `normalize_learning_hypothesis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_native_question.submit` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._call_hypothesis_model_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._acknowledge_batched_hypothesis_outputs` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._call_hypothesis_model` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._inquiry_review_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_pending_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_question.submit` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._resume_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.submit_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._new_inquiry_effect` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._apply_final_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._finish_transition` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_hypothesis_stage` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `apply_reference_repair` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `validate_repair_preserves_content` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `unsupported_quote_feedback` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `complete_learning_inquiry_review` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_return | `complete_learning_inquiry_review` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_return | `apply_publication_review_decision` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_input_signature | `validate_inquiry_review_repair` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_input_signature | `validate_inquiry_basis_repair` | [src/fyralis/semantic_loop/learning_inquiry_repair.py](modules/src-fyralis-semantic_loop-learning_inquiry_repair.md) | False |
| declared_return | `decode_learning_submission` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_return | `decode_learning_effect` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_input_signature | `learning_effect_policy_issues` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_return | `decode_publication_review_submission` | [src/fyralis/providers/learning_wire.py](modules/src-fyralis-providers-learning_wire.md) | False |
| declared_return | `CodexCliProvider.test_learning_hypothesis` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider._learning_question_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `CodexCliProvider._learning_question_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.test_learning_hypothesis_with_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `CodexCliProvider.test_learning_hypothesis_with_tools` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.test_learning_hypothesis_with_tools.submit_effect` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `CodexCliProvider.run_learning_pass_with_tools.prepare.decode_effect` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `CodexCliProvider.run_learning_pass_with_tools.prepare.submit_effect` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_validate_learning_hypothesis_references` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_return | `CapabilityInquiryService._issued` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_input_signature | `validate_capability_need_result` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `LearningHypothesisBatchResult.output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.submit` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisBatchSearchRound`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisBatchSearchRound.unique_references` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.search_rounds` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisBatchSeed`

Owner/component and 31 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisBatchSeed.issued_references` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchRequest.seeds` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisBatchRequest`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisBatchRequest.complete_catalog` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `batch_learning_hypothesis_requests` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_hypothesis_batch_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningBatchModel.test_learning_hypotheses` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `render_learning_hypothesis_batch_prompt` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `CodexCliProvider.test_learning_hypotheses` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |
| declared_input_signature | `_learning_hypothesis_batch_schema` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |

## `LearningHypothesisBatchResult`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningHypothesisBatchOutput.results` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningHypothesisBatchOutput`

Owner/component and 1 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningHypothesisBatchOutput.unique_results` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `validate_learning_hypothesis_batch_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningBatchModel.test_learning_hypotheses` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `CodexCliProvider.test_learning_hypotheses` | [src/fyralis/providers/codex_cli.py](modules/src-fyralis-providers-codex_cli.md) | False |

## `ScientificLearningModel`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop.__init__` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `compose_runtime` | [src/fyralis/app/compose.py](modules/src-fyralis-app-compose.md) | False |

## `LearningPassModel`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `LearningConversationModel`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `LearningBatchModel`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `ScientificLearningFrontierRequest`

Owner/component and 10 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `BackgroundLearningWorker._run_learning_pass` | [src/fyralis/app/learning_worker.py](modules/src-fyralis-app-learning_worker.md) | False |
| declared_return | `ScientificLearningFrontierRequest.coherent_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._checkpoint_native_budget` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._finish_native_pass` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_frontier_once` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.completed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.observed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._input_publication_state` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._sealed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._pending_publication_questions` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_teaching_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_capability_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_frontier_chunk` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._insert_frontier_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._mark_frontier_inflight` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._record_frontier_response` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._mark_frontier_failed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._complete_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `CapabilityInquiryService._requests` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityInquiryService._saved_requests` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `ScientificLearningFrontierOutcome`

Owner/component and 11 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop.run_frontier_once` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._insert_frontier_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._complete_frontier` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `ScientificLearningSeedRequest`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `BackgroundLearningWorker._run_learning_pass` | [src/fyralis/app/learning_worker.py](modules/src-fyralis-app-learning_worker.md) | False |
| declared_return | `ScientificLearningSeedRequest.coherent_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_capability_provider_objects` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._finish_native_pass` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_next_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_next_seed_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_native_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.completed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.observed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._input_publication_state` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._sealed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_discovery_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_resumed_learning_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_learning_contexts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_learning_state_versions` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._check_learning_state_versions` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._load_learning_conversation` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.run_seed_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._seed_goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._validate_seed_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._load_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._read_history_page` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._read_selected_material` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._trajectory_rows` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._owners_and_active` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._call_hypothesis_model` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._inquiry_review_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_attempt` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._retain_publication_review` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._claim_publication_review` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_pending_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._publication_review_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.search_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.submit_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._normalize_legacy_source_scopes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_source_searches` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_source_searches_many` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_learning_source_pages` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_source_contexts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._execute_search` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._new_inquiry_effect` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._apply_final_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._finish_transition` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._decide_inquiry` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._nonwriting_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._learned_basis_rejection` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._trusted_owner` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._current_synthesized_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._inquiry_source_basis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._state_basis_evidence` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `_seed_context_digest` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresCapabilityStore.publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore._publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `CapabilityInquiryService._requests` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityInquiryService._saved_requests` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_field | `_LearningHypothesisAttempt.request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `_LearningInputBatch.states` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `_LearningInputBatch.sources` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `_LearningInputBatch.providers` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `_LearningInputBatch.inquiries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `_LearningInputBatch.pages` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `ScientificLearningSeedOutcome`

Owner/component and 13 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop.run_next_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.run_next_seed_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._run_native_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._prepare_native_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.run_seed_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._publication_pending_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.submit_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._apply_final_output` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._finish_transition` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._nonwriting_outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._complete_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._complete_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningPassOutcome.outcomes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.outcome` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `_LearningHypothesisAttempt`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._call_hypothesis_model_batch` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._mark_batched_hypothesis_attempts_inflight` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._fail_hypothesis_attempts` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._acknowledge_batched_hypothesis_outputs` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._resume_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._complete_seed` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningBudgetPaused`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `NativeLearningPassOutcome`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `NativeLearningPassOutcome.paused_work` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.run_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._finish_native_pass` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `CapabilityInquiryReview.result` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `NativeLearningQuestion`

Owner/component and 20 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `LearningPassModel.run_learning_pass_with_tools` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.run_pass_with_tools.prepare` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._run_native_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._prepare_native_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._publication_review_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `_ReviewedWorkflowLearning.run_learning_pass_with_tools` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |

## `_LearningInputBatch`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._batch_learning_inputs` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `PostgresScientificLearningLoop`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `BackgroundLearningWorker.__init__` | [src/fyralis/app/learning_worker.py](modules/src-fyralis-app-learning_worker.md) | False |
| declared_input_signature | `CapabilityInquiryService.__init__` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `LearningSourceMetadata`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningStateEntryVersion.source_metadata` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningStateEntryVersion`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `_bounded_case_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `_bounded_case_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningTrajectory.entries` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningTrajectory`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `validate_learning_basis` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._prepare_native_question.authorize_material` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._load_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._read_history_page` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._read_selected_material` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._trajectory_rows` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._owners_and_active` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._merge_trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningTrajectory.ordered_unique_entries` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `learning_trajectory_from_state_records` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `LearningMaterialDelivery.read` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `LearningSearchRound.trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.trajectories` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchRequest.trajectory_catalog` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `NativeLearningQuestion.authorize_material` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `ShadowLearningContext.trajectories` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `LearningModelRequest.trajectories` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningCounterexampleReview`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningCounterexampleReview.coherent_review` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `counterexample_review_digest` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `ShadowLearningContext.counterexample_review` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `ActiveSynthesizedEntry`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._owners_and_active` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._current_synthesized_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `LearningMaterialDelivery.__init__` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `LearningDiscoveryRequest.active_synthesized_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.active_synthesized_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.active_synthesized_entries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `ShadowLearningContext.active_synthesized_entries` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `LearningModelRequest.active_synthesized_entries` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `ShadowLearningContext`

Owner/component and 8 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `ShadowLearningContext.coherent_context` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `assess_shadow_learning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_assess_meaning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `make_shadow_learning_state_mutation` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `_admit_learning_output` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_shadow_context_payload` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `LearningStateTransition.context` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `ShadowLearningProposal`

Owner/component and 11 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `ShadowLearningProposal.ordered_references` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `assess_shadow_learning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_assess_meaning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `make_shadow_learning_state_mutation` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `_admit_learning_output` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_shadow_proposal_payload` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `LearningStateTransition.proposal` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `ShadowLearningReceipt`

Owner/component and 16 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `ShadowLearningReceipt.coherent_receipt` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `assess_shadow_learning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `_assess_meaning_candidate` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `make_shadow_learning_state_mutation` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `_admit_learning_output` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_receipt_digest` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `ScientificLearningSeedOutcome.admission_receipt` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningStateTransition.admission_receipt` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningStateTransition`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._finish_transition` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningStateTransition.admitted_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `PostgresLearningStateWriter.apply` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_return | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningStateWriteOutcome`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresLearningStateWriter.apply` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `ScientificLearningSeedOutcome.state_write` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningModelRequest`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningModelRequest.frozen_selection` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_admit_learning_output` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningModelOutput`

Owner/component and 14 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningModelOutput.complete_decision` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `_admit_learning_output` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningRunRequest`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningRunRequest.coherent_request` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_input_signature | `build_learning_state_transition` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |

## `LearningRunIndeterminate`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `PostgresLearningStateWriter`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop.__init__` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningReadCoverage`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `learning_publication_readiness` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `normalize_native_capability_publication` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `LearningHypothesisRequest.read_coverage` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisOutput.read_coverage` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.read_coverage` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `CapabilityRecord.read_coverage` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityPublication.read_coverage` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityAuthoredPublication.read_coverage` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `LearningObservation`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `capability_observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `_definition` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |
| declared_input_signature | `_ReviewedWorkflowLearning.__init__` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |
| declared_field | `LearningAssessedCase.observations` | [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md) | False |
| declared_field | `CapabilityHumanQuestion.routing_observations` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `CapabilityRequestAssessment.observations` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |

## `LearningAssessedCase`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningAssessedCase.coherent_case` | [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md) | False |
| declared_field | `LearningMeaningAssessment.cases` | [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md) | False |

## `LearningMeaningAssessment`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `assess_learning_meaning` | [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md) | False |
| declared_input_signature | `capability_observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `LearningHypothesisOutput.assessment` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `ShadowLearningContext.assessment` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `LearningModelOutput.assessment` | [src/fyralis/semantic_loop/learning.py](modules/src-fyralis-semantic_loop-learning.md) | False |
| declared_field | `CapabilityRecord.assessment` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `LearningAssessmentResult`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `assess_learning_meaning` | [src/fyralis/semantic_loop/learning_assessment.py](modules/src-fyralis-semantic_loop-learning_assessment.md) | False |

## `LearningWork`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning_work.py](modules/src-fyralis-semantic_loop-learning_work.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `select_learning_work` | [src/fyralis/semantic_loop/learning_work.py](modules/src-fyralis-semantic_loop-learning_work.md) | False |
| declared_return | `select_learning_work` | [src/fyralis/semantic_loop/learning_work.py](modules/src-fyralis-semantic_loop-learning_work.md) | False |

## `LearningRunInput`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `goal_update_steps` | [src/fyralis/app/goal_reasoning.py](modules/src-fyralis-app-goal_reasoning.md) | False |
| declared_return | `PostgresScientificLearningLoop.run_pass_with_tools.before_goal_start` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.completed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop.observed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._sealed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._completed_input_digest` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._load_completed_input_digest` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._observed_input_digest` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._load_observed_input_digest` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.authorize_observed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop.authorize_completed_input` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningGoalLead`

Owner/component and 8 declared fields: [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `GoalLearningReader._proposal` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_input_signature | `GoalLearningReader._lead_key` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_field | `LearningGoalContext.goals` | [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md) | False |

## `LearningGoalContext`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `GoalLearningReader.load` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_input_signature | `GoalLearningReader.authorize` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_input_signature | `GoalLearningReader.authorize_completed` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_input_signature | `GoalLearningReader._authorize_feedback` | [src/fyralis/app/learning_goals.py](modules/src-fyralis-app-learning_goals.md) | False |
| declared_return | `PostgresScientificLearningLoop._goal_context_from_payload` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._authorize_goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._seed_goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._validate_seed_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `LearningGoalReader.load` | [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md) | False |
| declared_input_signature | `LearningGoalReader.authorize` | [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md) | False |
| declared_input_signature | `LearningGoalReader.authorize_completed` | [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md) | False |
| declared_field | `LearningDiscoveryRequest.goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.goal_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningGoalReader`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/learning_goals.py](modules/src-fyralis-semantic_loop-learning_goals.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop.__init__` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningReferenceIssue`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningReferenceRepair.issues` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |

## `LearningReferenceRepair`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `prepare_reference_repair` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `apply_reference_repair` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `validate_repair_preserves_content` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_input_signature | `reference_repair_schema` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |
| declared_field | `LearningHypothesisRequest.repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningReferenceReplacement`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningReferenceRepairOutput.replacements` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |

## `LearningReferenceRepairOutput`

Owner/component and 1 declared fields: [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `apply_reference_repair` | [src/fyralis/semantic_loop/learning_reference_repair.py](modules/src-fyralis-semantic_loop-learning_reference_repair.md) | False |

## `LearningInquiryReviewRepair`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._inquiry_review_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `PostgresScientificLearningLoop._publication_review_request` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_input_signature | `apply_publication_review_decision` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_input_signature | `validate_inquiry_review_repair` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_field | `LearningHypothesisRequest.repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `LearningPublicationReviewDecision`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `apply_publication_review_decision` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |

## `LearningInquiryBasisRepair`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/learning_inquiry_repair.py](modules/src-fyralis-semantic_loop-learning_inquiry_repair.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop._prepare_hypothesis_repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `prepare_inquiry_basis_repair` | [src/fyralis/semantic_loop/learning_inquiry_repair.py](modules/src-fyralis-semantic_loop-learning_inquiry_repair.md) | False |
| declared_field | `LearningHypothesisRequest.repair` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `CapabilityPublicationRejected`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilitySupport`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `capability_observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityStep.support` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityHandoff.support` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityEpisode.support` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityGrounding.observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReview.observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityReference`

Owner/component and 2 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityReview.from_committed` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `validate_capability_review` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `PostgresCapabilityStore._prime_receipt_stamps` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore._verified_receipt` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore.get` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore.get_many` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore._get` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `CapabilityInquiryService.authorize_capability_disclosure` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityNeed.assessment_target` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `LearningHypothesisRequest.capability_writes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.capability_writes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `ScientificLearningSeedOutcome.capability_writes` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `CapabilityStep.component` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReviseInput.target` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityEpisodeInput.target` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityRetireInput.target` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityUse.capability` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReview.capabilities` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityNeed.capability` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `CapabilityRequestAssessment.capability` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |

## `CapabilityStep`

Owner/component and 7 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityDefinition.steps` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityHandoff`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityDefinition.handoffs` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityDefinition`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityDefinition.valid_program` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `_definition` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |
| declared_input_signature | `_ReviewedWorkflowLearning.__init__` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |
| declared_field | `CapabilityRecord.definition` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityChange.definition` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityCreateInput.definition` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReviseInput.definition` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityEpisode`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityChange.authored_episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `CapabilityChange.authored_episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityRecord.episodes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityChange.episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityCreateInput.episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReviseInput.episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityEpisodeInput.episode` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityEpisodeVersion`

Owner/component and 1 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityRecord.episodes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityGrounding`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `capability_observations` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityRecord.assessment` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityChange.assessment` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityCreateInput.assessment` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityReviseInput.assessment` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityRecord`

Owner/component and 9 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `apply_capability_changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `apply_capability_changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `apply_capability_changes.check_composition` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `bind_legacy_episode_versions` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `bind_legacy_episode_versions` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `PostgresCapabilityStore.publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore._publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `WorkflowLearningPublisher.publish` | [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md) | False |
| declared_field | `CapabilityView.record` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `_VerifiedReceipt.record` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_field | `_VerifiedReceipt.records` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |

## `CapabilityChange`

Owner/component and 8 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `_ordered_capability_changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `CapabilityAuthoredPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityPublication`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `normalize_capability_publication` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `normalize_native_capability_publication` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `validate_capability_support` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `_ordered_capability_changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `apply_capability_changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `PostgresCapabilityStore.publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore._publish` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |

## `CapabilityCreateInput`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityAuthoredPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityReviseInput`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityAuthoredPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityEpisodeInput`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityAuthoredPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityRetireInput`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `CapabilityAuthoredPublication.changes` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |

## `CapabilityAuthoredPublication`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilityUse`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilityView`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `normalize_capability_publication` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `normalize_native_capability_publication` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `CapabilityReview.from_committed` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `validate_capability_review` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_return | `PostgresCapabilityStore.current` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore.get` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore.get_many` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore._get` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore.authorize_views` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_input_signature | `PostgresCapabilityStore.source_evidence_ids` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore.catalog` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `PostgresCapabilityStore.catalog_page` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_return | `CapabilityRequestService.catalog` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityNeed.assessment_target` | [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md) | False |
| declared_field | `LearningDiscoveryRequest.requested_capability` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.capability_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.capability_context` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `MaterialContext.capability_context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `CapabilityReview`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityReview.from_committed` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_input_signature | `validate_capability_review` | [src/fyralis/semantic_loop/capabilities.py](modules/src-fyralis-semantic_loop-capabilities.md) | False |
| declared_field | `LearningHypothesisOutput.capability_review` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `_VerifiedReceipt`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresCapabilityStore._verified_receipt` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |
| declared_field | `_FreshReceiptStamps.prepared` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |

## `_FreshReceiptStamps`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresCapabilityStore._prime_receipt_stamps` | [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md) | False |

## `PostgresCapabilityStore`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/capability_store.py](modules/src-fyralis-semantic_loop-capability_store.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `compose_runtime` | [src/fyralis/app/compose.py](modules/src-fyralis-app-compose.md) | False |

## `InvestigationStoreError`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InvestigationStoreConflict`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InvestigationReviewRequired`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InvestigationCapacityExceeded`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InvestigationActivationRecord`

Owner/component and 16 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `InvestigationActivationRecord.valid_match` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_field | `InvestigationActivation.records` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `InvestigationActivation`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `InvestigationActivation.unique_records` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `InvestigationStore.activate` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `InvestigationStore.read_for_question` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `InvestigationStore.reauthorize_activation` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `PostgresInvestigationStore.activate` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `PostgresInvestigationStore.read_for_question` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `PostgresInvestigationStore.reauthorize_activation` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `InvestigationOpenEffect`

Owner/component and 13 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._new_inquiry_effect` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_return | `InvestigationOpenEffect.coherent_opening` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `InvestigationStore.validate_opening` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `InvestigationStore.apply_effects` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `PostgresInvestigationStore.validate_opening` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `PostgresInvestigationStore.apply_effects` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `_record_opening_admission` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `InvestigationDecisionEffect`

Owner/component and 10 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `InvestigationDecisionEffect.unique_evidence` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `InvestigationStore.apply_effects` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `PostgresInvestigationStore.apply_effects` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `_decision_digest` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `InvestigationStore`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `PostgresScientificLearningLoop.__init__` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `PostgresInvestigationStore`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InquiryReviewRequired`

Owner/component and 0 declared fields: [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `InvestigationLookupItem`

Owner/component and 6 declared fields: [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresInvestigationStore._search_open_candidates` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `_lookup_item` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_input_signature | `inquiry_review_coverage` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |
| declared_input_signature | `rank_open_inquiries` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |
| declared_return | `rank_open_inquiries` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |
| declared_input_signature | `review_inquiry_opening` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |
| declared_input_signature | `validate_inquiry_supersession` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |
| declared_field | `LearningInquiryReviewRepair.candidates` | [src/fyralis/semantic_loop/learning_inquiry_review.py](modules/src-fyralis-semantic_loop-learning_inquiry_review.md) | False |
| declared_field | `InvestigationLookupPage.items` | [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md) | False |

## `InvestigationLookupPage`

Owner/component and 4 declared fields: [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `InvestigationStore.search_open` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |
| declared_return | `PostgresInvestigationStore.search_open` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `InquiryLookupDelivery`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/inquiry_lookup.py](modules/src-fyralis-semantic_loop-inquiry_lookup.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningHypothesisRequest.inquiry_lookup_deliveries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.inquiry_lookup_deliveries` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `CurrentInquiry`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/inquiry_view.py](modules/src-fyralis-semantic_loop-inquiry_view.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresInvestigationStore.read_current` | [src/fyralis/semantic_loop/investigations.py](modules/src-fyralis-semantic_loop-investigations.md) | False |

## `LearningHandles`

Owner/component and 0 declared fields: [src/fyralis/providers/learning_handles.py](modules/src-fyralis-providers-learning_handles.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `MaterialPage`

Owner/component and 12 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CodexSearchMcpServer._register_learning_pass.prepare_learning_question` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |

## `LearningPhaseControl`

Owner/component and 4 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `LearningPhaseControl.paused_checkpoint` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.phase_control` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.prepare_learning_question` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.material_read` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.read_learning_material` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.legacy_read_learning_material` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.pass_search_state_history` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_field | `MaterialSourceRead.learning_checkpoint` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialContext.learning_checkpoint` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialRead.learning_checkpoint` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `PublicationReviewView.learning_checkpoint` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `MaterialSourceRead`

Owner/component and 3 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `MaterialIndexEntry`

Owner/component and 11 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `MaterialContext.index` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `MaterialEntry`

Owner/component and 3 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `material_entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `material_entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `material_context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_input_signature | `read_material` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `LearningMaterialDelivery.known_entry` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `LearningMaterialDelivery.entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialContext.selected_entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialContext.target` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialRead.entries` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `MaterialContext`

Owner/component and 44 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `material_context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `LearningMaterialDelivery.context` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.prepare_learning_question` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.pass_search_state_history` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |

## `MaterialRead`

Owner/component and 7 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `read_material` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `LearningMaterialDelivery.read` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.material_read` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.read_learning_material` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |
| declared_return | `CodexSearchMcpServer._register_learning_pass.legacy_read_learning_material` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |

## `MaterialHistoryRead`

Owner/component and 4 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `LearningMaterialDelivery`

Owner/component and 0 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `PublicationReviewView`

Owner/component and 10 declared fields: [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CodexSearchMcpServer._register_learning_pass.prepare_learning_question` | [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md) | False |

## `ConversationUsage`

Owner/component and 14 declared fields: [src/fyralis/providers/conversation_usage.py](modules/src-fyralis-providers-conversation_usage.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `ConversationAllowanceExceeded`

Owner/component and 0 declared fields: [src/fyralis/providers/conversation_usage.py](modules/src-fyralis-providers-conversation_usage.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `main.hold` | [scripts/run_current.py](modules/scripts-run_current.md) | False |

## `_Invocation`

Owner/component and 3 declared fields: [src/fyralis/providers/conversation_usage.py](modules/src-fyralis-providers-conversation_usage.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `ConversationBudget`

Owner/component and 0 declared fields: [src/fyralis/providers/conversation_usage.py](modules/src-fyralis-providers-conversation_usage.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `PhysicalCallLimitExceeded`

Owner/component and 0 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `RenderedPromptLimitExceeded`

Owner/component and 0 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `ModelPricing`

Owner/component and 2 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `BudgetedModelAdapter.__init__` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |
| declared_input_signature | `_usage` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |

## `PromptComponentSizes`

Owner/component and 17 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `_prompt_component_sizes` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |
| declared_return | `_projected_prompt_component_sizes` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |
| declared_field | `ModelCallRecord.prompt_component_sizes` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |

## `ModelCallRecord`

Owner/component and 24 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `BudgetedModelAdapter.__init__` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |
| declared_return | `BudgetedModelAdapter.records` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |
| declared_input_signature | `BudgetedModelAdapter._record` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |

## `_InlineSearchAccounting`

Owner/component and 6 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `_inline_search_accounting` | [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md) | False |

## `BudgetedModelAdapter`

Owner/component and 0 declared fields: [src/fyralis/providers/model_budget.py](modules/src-fyralis-providers-model_budget.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliProviderError`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliUnavailable`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliTimeout`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliExecutionError`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliProtocolError`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CodexCliConfig`

Owner/component and 8 declared fields: [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `_command` | [src/fyralis/providers/codex_transport.py](modules/src-fyralis-providers-codex_transport.md) | False |

## `_ReadContinuations`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `_BearerAuthApp`

Owner/component and 0 declared fields: [src/fyralis/providers/codex_search_mcp.py](modules/src-fyralis-providers-codex_search_mcp.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilityInquiryReview`

Owner/component and 8 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityInquiryService.review` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityInquiryService.process_answer` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_input_signature | `CapabilityRequestService._link_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityReviewIncomplete`

Owner/component and 0 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilityHumanAnswer`

Owner/component and 3 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityInquiryService.submit_answer` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `CapabilityIssuedQuestion`

Owner/component and 5 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityInquiryService.get_question` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `CapabilityAnswerReceipt`

Owner/component and 4 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityInquiryService.submit_answer` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `CapabilityInquiryService`

Owner/component and 0 declared fields: [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityRequestService.__init__` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityOperationGrant`

Owner/component and 2 declared fields: [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityRequestService.grant` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._save` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._human_evidence` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._before_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._link_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._learn_evidence` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityRequestReceipt`

Owner/component and 2 declared fields: [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `CapabilityRequestService._replay` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._save` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService.create` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService.operate` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._before_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._link_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService.assess` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService.answer` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService.learn` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._learn_evidence` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityReviewCommand`

Owner/component and 3 declared fields: [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityRequestService._before_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._link_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService.assess` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService.learn` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._learn_evidence` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityReplyCommand`

Owner/component and 3 declared fields: [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityRequestService._before_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._link_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService.answer` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |

## `CapabilityRequestService`

Owner/component and 0 declared fields: [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `PreparationOrigin`

Owner/component and 4 declared fields: [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `WorkflowTrialReader.trial_origin` | [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md) | False |
| declared_return | `CompanyWorkPreparation._ask_origin` | [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md) | False |
| declared_return | `CompanyWorkPreparation._origin` | [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md) | False |

## `WorkflowTrialReader`

Owner/component and 0 declared fields: [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CompanyWorkPreparation.install_workflow_authoring` | [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md) | False |

## `CompanyWorkPreparation`

Owner/component and 0 declared fields: [src/fyralis/app/preparation.py](modules/src-fyralis-app-preparation.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `_ReviewedWorkflowLearning`

Owner/component and 0 declared fields: [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `WorkflowLearningPublisher`

Owner/component and 0 declared fields: [src/fyralis/app/workflow_learning.py](modules/src-fyralis-app-workflow_learning.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

## `CapabilityNeed`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_input_signature | `CapabilityInquiryService._requests` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_input_signature | `CapabilityInquiryService.review` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_return | `CapabilityRequestService._need` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_return | `CapabilityRequestService._before_review` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_input_signature | `CapabilityRequestService._learn_evidence` | [src/fyralis/app/capability_requests.py](modules/src-fyralis-app-capability_requests.md) | False |
| declared_field | `LearningDiscoveryRequest.capability_need` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.capability_need` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.capability_need` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `ScientificLearningFrontierRequest.capability_need` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |

## `CapabilityHumanQuestion`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningHypothesisOutput.human_question` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `CapabilityInquiryReview.human_question` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |
| declared_field | `CapabilityIssuedQuestion.human_question` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `CapabilityQuestionRecipient`

Owner/component and 3 declared fields: [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_return | `PostgresScientificLearningLoop._question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisRequest.question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `LearningHypothesisBatchSeed.question_recipients` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `MaterialContext.question_recipients` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |
| declared_field | `MaterialHistoryRead.question_recipients` | [src/fyralis/providers/learning_material.py](modules/src-fyralis-providers-learning_material.md) | False |

## `CapabilityRequestAssessment`

Owner/component and 5 declared fields: [src/fyralis/semantic_loop/capability_inquiries.py](modules/src-fyralis-semantic_loop-capability_inquiries.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| declared_field | `LearningHypothesisOutput.request_assessment` | [src/fyralis/semantic_loop/scientific_learning.py](modules/src-fyralis-semantic_loop-scientific_learning.md) | False |
| declared_field | `CapabilityInquiryReview.assessment` | [src/fyralis/app/capability_inquiries.py](modules/src-fyralis-app-capability_inquiries.md) | False |

## `AskCalls`

Owner/component and 0 declared fields: [scripts/serve_company_preview.py](modules/scripts-serve_company_preview.md).

| Declared connection | Symbol | File | Ambiguous spelling |
| --- | --- | --- | --- |
| No selected annotation reference found | — | — | — |

