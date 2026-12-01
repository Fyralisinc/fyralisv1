"""Narrow transport classification; never infer retry authority from a nested cause or message."""

from __future__ import annotations

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.pq import PGconn, Ping

from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshTransientError
from fyralis.connectors.github.errors import GitHubAcquisitionUnavailable
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.jira.errors import JiraAcquisitionUnavailable
from fyralis.connectors.miro.errors import MiroAcquisitionUnavailable
from fyralis.connectors.notion.client import NotionAcquisitionUnavailable
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from fyralis.connectors.runtime.s3 import RawObjectStoreUnavailable
from fyralis.connectors.slack.client import SlackAcquisitionUnavailable


def retryable_source_transport_failure(
    error: Exception, *, database_url: str | None = None, connect_timeout: int = 10
) -> bool:
    if isinstance(
        error,
        (
            SourceOAuthCredentialRefreshTransientError,
            KafkaTransportUnavailable,
            RawObjectStoreUnavailable,
            SourceHttpUnavailable,
            GitHubAcquisitionUnavailable,
            NotionAcquisitionUnavailable,
            JiraAcquisitionUnavailable,
            MiroAcquisitionUnavailable,
            SlackAcquisitionUnavailable,
        ),
    ):
        return True
    if not isinstance(error, psycopg.OperationalError):
        return False
    if error.sqlstate is not None:
        return error.sqlstate in {
            "08000",
            "08001",
            "08003",
            "08006",
            "08007",
            "57P01",
            "57P02",
            "57P03",
            "53300",
        }
    if database_url is None:
        return False
    # A broken established connection may lack SQLSTATE even after the server recovers.
    # Authenticate with the same credentials first; reachability alone cannot prove that case.
    conninfo = make_conninfo(database_url, connect_timeout=connect_timeout)
    try:
        with psycopg.connect(conninfo):
            return True
    except psycopg.OperationalError as probe_error:
        if probe_error.sqlstate is not None:
            return retryable_source_transport_failure(probe_error)
        # libpq authentication failures can also lack SQLSTATE. PQping reports server status
        # independently of valid credentials; an accepting server rejecting them is not an outage.
        return PGconn.ping(conninfo.encode()) in {Ping.NO_RESPONSE, Ping.REJECT}
