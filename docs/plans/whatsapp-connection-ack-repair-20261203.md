# WhatsApp native receive acknowledgement repair — 2026-12-03

Requirement: received messages must get native transport ACKs without a later stream-ack timeout,
while application admission, cryptography, custody, provider-send ambiguity and terminal credential
fences remain intact. Generation2status500was logged without the raw stream reason; do not claim
that historical incident's exact reason is proven. Current installed6.7.24does demonstrably omit
clean-decrypt message ACK and upstream Baileys#1910 reports this with a~50minute server timeout.

Inventory: pinned native messages-recv registered CB:message handler, decrypt/mutex path,
sendMessageAck->sendNode, upsert/event delivery for live/offline, app admission and durable inbox,
release/control/provider send (unchanged), disconnect classification/revocation, operator successor
and encrypted restart. No model/Ask/semantic change. Existing native early acknowledgements, error
NACKs and unavailable handling are deliberately preserved, not duplicated.

Add exact-version/full-source-digest postinstall/build repair at native owner and a native installed
module probe. No untracked manual node_modules change: installs/builds deterministically apply or
verify the patch, and unknown vendor source/version fails. Native tests execute the real registered
handler with decryption/transport mocked; positive clean/media/offline/failed-local-write paths,
ACK failure and NACK/ignored-msmsg controls plus mutation-removal failure. Add bounded stream_ack /
stream_other / connection_failure diagnostics, never raw stanza content or identifiers. Keep current
terminal policy; do not reinterpret every500as transient or resurrect revoked generation2.

No schema/migration/new dependency/version/UI/queue/config key, no paid/model call. Modify package
scripts/lock install marker and current gateway diagnostic wiring only. Native patch owner is the
WhatsApp maintainer; remove when reviewed upstream replacement and native positive/mutation/control
plus real receive/restart/stability beyond historical timeout gates pass. No explicit cleanup
deferral is agreed, so do not invent a todo agreement. Historical revocations/logs/receipts remain.

Real proof needs generation3operator repair, human QR scan and a new foreground text. Start in
metadata-only diagnostic mode to avoid model spending; do not reset old allowances. Original medium
spent1plus successor spent7=8of approved25; remaining17Ask and5of8visual reservation slots remain.
Carry exact settings/budget custody before future intelligent activation. Live sustained repair
remains open until actual provider receipt and monitoring beyond prior failure window, not merely
component test counts. No automated scheduler, background Learning or model retry is authorized.
