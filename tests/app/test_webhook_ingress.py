import http.client
import threading

import pytest

from fyralis.app.webhook_ingress import (
    WebhookIngressLimitsV1,
    WebhookIngressRequestV1,
    WebhookIngressResponseV1,
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)

PROVIDER_PATHS = (
    "/webhooks/github",
    "/webhooks/slack",
    "/webhooks/fireflies",
    "/webhooks/grafana",
    "/webhooks/figma",
)


def test_dispatches_post_to_only_the_exact_bound_provider_path_and_preserves_raw_body() -> None:
    handled: list[WebhookIngressRequestV1] = []
    ingress = WebhookIngressV1(
        tuple(WebhookRouteBindingV1(path, handled.append) for path in PROVIDER_PATHS)
    )
    raw = b'{"provider":"bytes\\x00stay exact"}'
    headers = {"X-Signature": "sha256=synthetic", "Content-Type": "application/json"}

    response = ingress.handle("POST", "/webhooks/figma", headers, raw)

    assert response.status == 204
    assert response.body == b""
    assert len(handled) == 1
    assert handled[0].path == "/webhooks/figma"
    assert handled[0].body is raw
    assert dict(handled[0].headers) == headers


def test_unknown_path_path_variants_and_non_post_methods_never_dispatch() -> None:
    handled: list[WebhookIngressRequestV1] = []
    ingress = WebhookIngressV1((WebhookRouteBindingV1("/webhooks/github", handled.append),))

    assert ingress.handle("POST", "/webhooks/unknown", {}, b"").status == 404
    assert ingress.handle("POST", "/webhooks/github/", {}, b"").status == 404
    assert ingress.handle("POST", "/webhooks/github?secret=value", {}, b"").status == 404
    response = ingress.handle("GET", "/webhooks/github", {}, b"")

    assert response.status == 405
    assert response.headers["Allow"] == "POST"
    assert handled == []


def test_body_and_header_bounds_fail_closed_before_dispatch() -> None:
    handled: list[WebhookIngressRequestV1] = []
    ingress = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/slack", handled.append),),
        limits=WebhookIngressLimitsV1(
            max_body_bytes=4,
            max_header_count=1,
            max_header_bytes=8,
        ),
    )

    assert ingress.handle("POST", "/webhooks/slack", {}, b"12345").status == 413
    assert ingress.handle("POST", "/webhooks/slack", {"A": "1", "B": "2"}, b"").status == 431
    assert ingress.handle("POST", "/webhooks/slack", {"Header": "long"}, b"").status == 431
    assert handled == []


def test_success_is_emitted_only_after_handler_completion_and_exceptions_are_secret_free() -> None:
    completed = False

    def custody_then_return(request: WebhookIngressRequestV1) -> None:
        nonlocal completed
        assert request.body == b"accepted"
        completed = True

    accepted = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/fireflies", custody_then_return),)
    ).handle("POST", "/webhooks/fireflies", {}, b"accepted")
    assert completed is True
    assert accepted.status == 204

    provider_secret = "provider-secret-must-not-escape"

    def fail_after_verification(request: WebhookIngressRequestV1) -> None:
        del request
        raise RuntimeError(provider_secret)

    failed = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/grafana", fail_after_verification),)
    ).handle(
        "POST",
        "/webhooks/grafana",
        {"Authorization": provider_secret},
        provider_secret.encode(),
    )

    assert failed.status == 503
    assert failed.body == b""
    assert provider_secret not in repr(failed)


def test_verified_provider_can_return_one_bounded_challenge_response() -> None:
    def challenge(request: WebhookIngressRequestV1) -> WebhookIngressResponseV1:
        assert request.body == b'{"type":"url_verification"}'
        return WebhookIngressResponseV1(
            status=200,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            body=b"verified-challenge",
        )

    response = WebhookIngressV1((WebhookRouteBindingV1("/webhooks/slack", challenge),)).handle(
        "POST", "/webhooks/slack", {}, b'{"type":"url_verification"}'
    )

    assert response.status == 200
    assert response.body == b"verified-challenge"
    assert response.headers["Content-Length"] == "18"
    assert response.headers["Cache-Control"] == "no-store"


def test_handler_cannot_escape_response_bounds_or_control_http_framing() -> None:
    for response in (
        WebhookIngressResponseV1(302, {}, b"redirect"),
        WebhookIngressResponseV1(200, {"Content-Length": "1"}, b"x"),
        WebhookIngressResponseV1(200, {"Transfer-Encoding": "chunked"}, b"x"),
    ):
        ingress = WebhookIngressV1(
            (WebhookRouteBindingV1("/webhooks/slack", lambda request, value=response: value),)
        )
        assert ingress.handle("POST", "/webhooks/slack", {}, b"").status == 503


def test_bindings_and_limits_reject_ambiguous_or_unbounded_construction() -> None:
    def handler(request: WebhookIngressRequestV1) -> None:
        del request

    for path in ("relative", "/", "/hook?token=value", "/hook#fragment"):
        try:
            WebhookRouteBindingV1(path, handler)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid path: {path}")

    binding = WebhookRouteBindingV1("/hook", handler)
    try:
        WebhookIngressV1((binding, binding))
    except ValueError:
        pass
    else:
        raise AssertionError("accepted duplicate route")

    try:
        WebhookIngressLimitsV1(max_body_bytes=0)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted unbounded limits")


def test_loopback_http_server_exposes_only_the_exact_dispatcher() -> None:
    handled: list[WebhookIngressRequestV1] = []
    application = WebhookIngressV1((WebhookRouteBindingV1("/webhooks/github", handled.append),))
    server = build_webhook_ingress_server_v1(application)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request(
            "POST",
            "/webhooks/github",
            body=b'{"exact":true}',
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        assert response.status == 204
        assert response.read() == b""
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request("POST", "/sources", body=b"")
        response = connection.getresponse()
        assert response.status == 404
        response.read()
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert [request.body for request in handled] == [b'{"exact":true}']


def test_http_server_rejects_duplicate_signature_and_content_length_headers() -> None:
    handled: list[WebhookIngressRequestV1] = []
    application = WebhookIngressV1((WebhookRouteBindingV1("/webhooks/github", handled.append),))
    server = build_webhook_ingress_server_v1(application)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for name, first, second in (
            ("X-Hub-Signature-256", "sha256=first", "sha256=second"),
            ("Content-Length", "0", "0"),
        ):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            connection.putrequest("POST", "/webhooks/github", skip_host=False)
            connection.putheader(name, first)
            connection.putheader(name, second)
            if name != "Content-Length":
                connection.putheader("Content-Length", "0")
            connection.endheaders()
            response = connection.getresponse()
            assert response.status == 431
            response.read()
            connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert handled == []


def test_webhook_http_server_rejects_non_loopback_binding() -> None:
    application = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/github", lambda request: None),)
    )
    try:
        build_webhook_ingress_server_v1(application, host="0.0.0.0")
    except ValueError as error:
        assert "loopback" in str(error)
    else:
        raise AssertionError("accepted a public webhook listener without an external TLS boundary")


def test_webhook_http_server_allows_approved_cluster_wildcard_binding() -> None:
    application = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/github", lambda request: None),)
    )
    server = build_webhook_ingress_server_v1(
        application,
        host="0.0.0.0",
        allow_non_loopback=True,
    )
    try:
        assert server.server_address[0] == "0.0.0.0"
    finally:
        server.server_close()


def test_nonce_suffix_is_opt_in_and_preserves_the_original_request_path() -> None:
    calls = []
    prefix = "/webhooks/notion/setup/"
    ingress = WebhookIngressV1(
        (
            WebhookRouteBindingV1(prefix, lambda request: calls.append(request), nonce_suffix=True),
            WebhookRouteBindingV1(prefix + "fixed", lambda request: calls.append("exact")),
        )
    )
    path = prefix + "opaque_nonce-123"
    assert ingress.handle("POST", path, {}, b"exact body").status == 204
    assert calls[0].path == path
    assert calls[0].body == b"exact body"
    assert ingress.handle("POST", prefix + "fixed", {}, b"").status == 204
    assert calls[1] == "exact"


def test_nonce_suffix_rejects_path_and_query_variants_before_dispatch() -> None:
    calls = []
    prefix = "/webhooks/notion/setup/"
    ingress = WebhookIngressV1((WebhookRouteBindingV1(prefix, calls.append, nonce_suffix=True),))
    for suffix in ("", "a/b", "a?x=y", "a#fragment", "%2F", "%61", "a.b", "a" * 1025):
        assert ingress.handle("POST", prefix + suffix, {}, b"").status == 404
    assert ingress.handle("GET", prefix + "nonce", {}, b"").status == 405
    assert not calls
    with pytest.raises(ValueError):
        WebhookRouteBindingV1("/webhooks/notion/setup", calls.append, nonce_suffix=True)


def test_nonce_suffix_keeps_existing_request_bounds_before_dispatch() -> None:
    calls = []
    ingress = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/notion/setup/", calls.append, nonce_suffix=True),),
        limits=WebhookIngressLimitsV1(max_body_bytes=4, max_header_count=1, max_header_bytes=16),
    )
    path = "/webhooks/notion/setup/nonce"
    assert ingress.handle("POST", path, {}, b"12345").status == 413
    assert ingress.handle("POST", path, {"x": "a", "y": "b"}, b"").status == 431
    assert not calls


@pytest.mark.parametrize(
    "path", (*PROVIDER_PATHS, "/webhooks/ashby", "/webhooks/hibob", "/webhooks/notion/setup/nonce")
)
def test_native_truncated_webhook_has_feedback_and_corrects_without_dispatch(path):
    import socket

    handled = []
    binding = (
        WebhookRouteBindingV1("/webhooks/notion/setup/", handled.append, nonce_suffix=True)
        if path.startswith("/webhooks/notion/setup/")
        else WebhookRouteBindingV1(path, handled.append)
    )
    application = WebhookIngressV1((binding,))
    server = build_webhook_ingress_server_v1(application)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    body = b'{"original":"exact-body"}'
    try:
        with socket.create_connection(server.server_address, timeout=2) as client:
            client.sendall(f"POST {path} HTTP/1.0\r\nContent-Length: 1000\r\n\r\n".encode() + body)
            client.shutdown(socket.SHUT_WR)
            response = http.client.HTTPResponse(client)
            response.begin()
            assert response.status == 400
            assert b"resend" in response.read()
        assert not handled
        client = http.client.HTTPConnection(*server.server_address, timeout=2)
        try:
            client.request("POST", path, body)
            response = client.getresponse()
            assert response.status == 204
            response.read()
        finally:
            client.close()
        assert len(handled) == 1 and handled[0].body == body
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
