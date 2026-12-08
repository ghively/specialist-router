"""The fixed world the demo lives in: made-up services and the kinds of change it can name.

Everything here is invented for the demo. Domains use example.com and network ranges use
the documentation blocks (RFC 5737) and private ranges, so nothing points at a real system.
"""

from __future__ import annotations

SERVICES: dict[str, list[str]] = {
    # canonical name: aliases people use in tickets
    "orders-api": ["order service", "OMS", "orders backend"],
    "search-svc": ["product search", "the search box", "search backend"],
    "auth-gateway": ["login gateway", "sign-in front door", "SSO gateway"],
    "billing-worker": ["invoice worker", "billing jobs", "the billing queue"],
    "notify-svc": ["notifications", "email and push sender", "the notifier"],
    "media-cdn": ["image CDN", "static assets", "media edge"],
    "reports-batch": ["nightly reports", "reporting jobs", "the report runner"],
    "inventory-api": ["stock service", "inventory backend", "stock levels API"],
    "edge-proxy": ["front proxy", "the ingress", "edge layer"],
    "profile-api": ["account service", "user profiles", "profile backend"],
}

# kind id: (plain name, how often it happens, file it lives in)
KINDS: dict[str, tuple[str, float, str]] = {
    "scaling": ("Scaling (replicas, CPU, memory)", 0.20, "deploy.yaml"),
    "feature_flag": ("Feature flag or rollout", 0.17, "flags.yaml"),
    "version_bump": ("Image version bump", 0.15, "deploy.yaml"),
    "timeout_tuning": ("Timeout or retry tuning", 0.10, "deploy.yaml"),
    "access_change": ("Access granted or removed", 0.08, "access.yaml"),
    "network_rule": ("Network allow-list or port", 0.08, "network.yaml"),
    "secret_rotation": ("Secret or credential rotated", 0.08, "secrets.yaml"),
    "alert_threshold": ("Alert threshold", 0.07, "alerts.yaml"),
    "dns_record": ("DNS record", 0.04, "dns.yaml"),
    "cert_renewal": ("TLS certificate renewal", 0.03, "tls.yaml"),
}

KIND_IDS: list[str] = list(KINDS)
NONE_TICKET = "none"


def kind_name(kind_id: str) -> str:
    return KINDS[kind_id][0]


def parse_ts(s: str):
    """ISO 8601 timestamp to an aware datetime. Accepts a trailing Z, which Python 3.10 does not."""
    from datetime import datetime

    return datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
