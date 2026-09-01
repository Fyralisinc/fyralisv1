# World-model runtime binding correction v2

This gold-blind input extension preserves the frozen `world_model_v1` corpus and adds one missing
pre-resolved Object binding:

- E037 explicitly says ownership changes **from Sales** to Support, with Leo as lead. Runtime
  mutation grounding therefore needs `sales` in addition to the three v1 bindings.

The correction changes no Evidence text, event or arrival time, gold operation, State answer,
question, relationship, Learning trajectory or scorer expectation. It does not expose any gold
identity to the model. Historical v1 receipts continue to use their original binding bytes.
