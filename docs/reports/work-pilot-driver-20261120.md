# Work pilot driver repair

The first driver stopped after Ask opened Work because it compared the complete
browser URL with the bare Work bookmark. Ask correctly kept its conversation ID
in the URL so the operator could return to the answer. The revised driver checks
the origin, path, Work view and original assignment ID across Ask, Goal and Home.
It accepts conversation context and rejects foreign routes and ambiguous IDs.
[Original failure](../../artifacts/work-assignment-real-20261120/live/driver-stop.json) ·
[Route regression](../../artifacts/work-assignment-driver-20261120/before.xml)

The second driver stopped after Jira saved the approved comment. It tried to
revoke a tool grant through the operator runtime. The native authority boundary
correctly refused the write. The revised driver uses a separate grant manager
bound to the isolated workspace and checks that authority before opening the
browser. It revokes and restores the exact grant through the existing native
store. The operator’s own grant write still fails. [Original failure](../../artifacts/work-assignment-real-20261120/live/failure.json) ·
[Manager and recovery proof](../../artifacts/work-assignment-driver-20261120/controlled/recovery.json)

Earlier qualification exercised the product through a separate test harness.
That harness compared the assignment ID and had grant-manager authority in its
operator fixture. The real-model driver differed at both boundaries. Its
replacement uses one executable journey for the controlled preflight and the
real-model path. A model dispatch requires a seal over the passing controlled
journey and the current driver, runtime and browser assets.
[Current driver](../../artifacts/work-assignment-driver-20261120/pilot.py) ·
[Controlled gate](../../artifacts/work-assignment-driver-20261120/controlled.xml)

In the controlled rerun, one process started from Home, accepted the late Slack
reply after resume, obtained exact approval, posted once, denied verification
while revoked, restored the grant, resumed and verified Jira comment 800 on
the original Work link. All existing holds matched. The real-model pilot and
its historical source bundle remain available for review. This correction
used simulated providers and a controlled model.
[Verified Work](../../artifacts/work-assignment-driver-20261120/controlled/original-reopened.json) ·
[Preservation](../../artifacts/work-assignment-driver-20261120/controlled/preservation.json) ·
[Retained real-model Work](http://127.0.0.1:54696/?view=work&work=goal-pursuit%3A3abfa30b65ccc9690c0ecca8103ba277e19b188dbc713d67c412aa6b0cef1c42)
