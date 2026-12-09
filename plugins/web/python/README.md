# Web channel

The `web` ChannelPort registers one fixed configured Product application. Browser
session, logout, origin, CSRF and session-context checks remain outside it in
`ProductBrowserSessionApp`. Every HTTP request admitted to `ProductGoalApiHttpApp`
enters that binding once, including denied/unavailable business routes. Non-HTTP
lifespan, static serving, source onboarding and edge operator repair retain their
existing owners.

The stable installation key hashes canonical framed tenant, principal and native
actor references, with explicit generation 1. Permission sets and policy revisions
do not change installation identity; native owners freshly authorize each request. It is independent of cookie, bearer,
process, path and transport exchange IDs. The registered principal is host context;
it does not authenticate an exchange. The unchanged native ASGI dispatcher still
checks native authentication and role/source/review authority on every operation.
No callback or service is selected from a request field, and no HTTP loopback runs.

Native request, command, thread, review, Work and persistence identities remain
unchanged. The transport exchange UUID supplies no replay, delivery or execution
authority. Native journals remain the recovery owners. Explicit signed review
tokens remain decisive; HTTP202, response-start and SSE delivery establish no
browser presentation proof. No implicit presentation acknowledgement is invented.
The analytics Ask follow-up confirmation path additionally consumes completed
parent previews; its existing checks are not render evidence. It is unreachable
in the selected six-routine profile without analytics/follow-up owners and is not
qualified as an implicit-review browser profile by this adapter.

Finite requests normalize to the closed serializable `NativeWebRequest`; core
returns `NativeWebResponse` containing exact response bytes and their SHA-256.
Internal ASGI rehydration calls only the fixed configured native dispatcher.
Serializable request headers reject authorization, cookie, CSRF and session-context
headers. These remain in an active-exchange ContextVar restored only at the fixed
native authentication boundary and reset in `finally`; they never enter JSON or
gateway metadata. Serializability is not permission to persist user content.
Native parsing, authentication, command journals and fresh release remain decisive.
Cold retries preserve the native request/command IDs and use those journals.

Named streaming/upload exceptions are classified in [ROUTES.md](ROUTES.md). They
still enter the same registered core once, with direct native transport callbacks
kept outside durable data. Stream start and successful writes do not prove browser
presentation. No new gateway request journal or business executor is introduced.

Finite ingress retains complete bodies through the largest existing native reader
bound (24MiB); overflow retains an explicit incomplete flag and the native reader
still applies its own smaller limit. A disconnect before completion causes no
application dispatch. Native 100KiB human-input and 1MiB tool limits are preserved;
there is no 16KiB gateway truncation. Delivery uses a per-exchange ContextVar sink,
returns only `http_written` evidence and never certifies browser presentation.
