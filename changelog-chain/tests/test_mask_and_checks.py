import pytest

from smchain.checks import check_summary, check_ticket_fields
from smchain.mask import Masker, leak_check


def ev(changes, service="orders-api", path="services/orders-api/deploy.yaml"):
    return {"event_id": "evt-1", "service": service, "path": path, "file": path.rsplit("/", 1)[-1], "message": "", "changes": changes}


def test_secrets_and_emails_are_masked():
    m = Masker("s")
    e = ev([{"key": "db.password", "old": "tok_9fA3kLm2Qx8vZp1R", "new": "tok_Zq81LmNx0aP4bR7c"},
            {"key": "owner", "old": "dev-01@example.com", "new": "sre-02@example.com"}])
    masked, report = m.event(e)
    text = str(masked)
    assert "tok_" not in text and "@example.com" not in text
    assert "[MASKED SECRET]" in text and "<person-" in text
    assert report["secrets"] == 2 and report["emails"] == 2


def test_pseudonyms_are_stable_so_tickets_still_match():
    m = Masker("s")
    assert m.pseudonym("Dev-01@example.com") == m.pseudonym("dev-01@example.com")
    assert m.pseudonym("dev-01@example.com") != m.pseudonym("dev-02@example.com")


def test_leak_check_catches_known_and_shaped_secrets():
    assert leak_check("set it to tok_9fA3kLm2Qx8vZp1R", ["tok_9fA3kLm2Qx8vZp1R"])
    assert leak_check("mail dev-01@example.com")
    assert not leak_check("orders-api now runs 6 replicas instead of 4.")


def test_summary_checks():
    e = ev([{"key": "replicas", "old": "4", "new": "6"}])
    assert check_summary("orders-api now runs 6 replicas instead of 4.", e).ok
    assert not check_summary("orders-api now runs 9 replicas.", e).ok                 # invented number, missing fact
    assert not check_summary("orders-api scaled down to 6 replicas from 4.", e).ok   # wrong direction
    assert not check_summary("Replicas went to 6.", e).ok                             # no service
    assert not check_summary("orders-api now runs 6 replicas " + "and more " * 30, e).ok  # too long


def test_ticket_fields_check_drops_values_not_in_ticket():
    res, clean = check_ticket_fields({"service": "orders-api", "kind": "scaling", "value": "6"}, "Please run orders-api with 6 replicas")
    assert res.ok and clean["value"] == "6"
    res, clean = check_ticket_fields({"service": "orders-api", "kind": "scaling", "value": "12"}, "Please run orders-api with 6 replicas")
    assert res.ok and not clean.get("value")
    res, _ = check_ticket_fields({"service": "made-up-svc", "kind": "scaling"}, "x")
    assert not res.ok
    res, _ = check_ticket_fields(None, "x")
    assert not res.ok


# Invented values, built from pieces so that secret scanners do not flag this file.
JWT_LIKE = ".".join(["eyJhbGciOiJIUzI1NiJ9", "eyJzdWIiOiJub2JvZHkifQ", "c2lnbmF0dXJlLW5vdC1yZWFs"])
SLASH_KEY = "/".join(["qT7xLmZ2vN9pR", "4cWk8HsPqe", "bYd3FgJ6aQe", "1UtXo5iRw"])
URL_KEY = "https://hooks.example.com/services/" + "x9Qm2Lr7TzB4vKd8NcW3" + "/notify"


@pytest.mark.parametrize("secret", [JWT_LIKE, SLASH_KEY, URL_KEY], ids=["jwt", "slash-key", "token-in-url"])
def test_secrets_with_dots_or_slashes_are_masked_and_blocked(secret):
    m = Masker("s")
    masked, report = m.event(ev([{"key": "url", "old": "", "new": secret}]))
    assert masked["changes"][0]["new"] == "[MASKED SECRET]" and report["secrets"] == 1
    assert secret not in m.text(f"please use {secret}.")[0]
    assert leak_check(f"url is now {secret}.")


@pytest.mark.parametrize("key, value", [
    ("db.credentials.primary", "Summer" + "2026!"),
    ("secrets.db", "hunter2" + "-prod"),
    ("url", "postgres://svc:" + "Winter88" + "@db/x"),
], ids=["secret-section", "secret-top-level", "password-in-url"])
def test_a_secret_is_masked_wherever_the_key_or_url_names_it(key, value):
    masked, report = Masker("s").event(ev([{"key": key, "old": "", "new": value}]))
    assert masked["changes"][0]["new"] == "[MASKED SECRET]" and report["raw_secrets"] == [value]


def test_a_password_in_a_url_is_masked_in_free_text_and_blocked():
    url = "postgres://svc:" + "Winter88" + "@db/x"
    assert "Winter88" not in Masker("s").text(f"please use {url} from now on")[0]
    assert leak_check(f"orders-api now uses {url}.")


def test_a_secret_in_a_list_is_known_to_the_final_check():
    token = "tok_" + "ABCDEFGHIJKL1234"
    masked, report = Masker("s").event(ev([{"key": "keys", "old": "", "new": "", "added": [token, "plain"], "removed": []}]))
    assert masked["changes"][0]["added"] == ["[MASKED SECRET]", "plain"]
    assert report["secrets"] == 1 and report["raw_secrets"] == [token]


@pytest.mark.parametrize("value", [
    "registry.example.com/inventory-api:1.8.0",
    "https://auth.example.com/oauth2/callback",
    "https://auth.example.com:8443/users/@me",
    "services/orders-api/deploy.yaml",
    "lb-2.example.net",
    "10.20.0.0/16",
    "/var/lib/orders/exports/2026/archive",
])
def test_ordinary_config_values_are_left_alone(value):
    assert Masker("s").value("url", value) == (value, False)
    assert not leak_check(f"url is now {value}.")


def test_a_long_email_address_gets_a_pseudonym_not_a_secret_mask():
    m = Masker("s")
    assert m.value("owner", "dev-on-call-07@example.com") == (m.pseudonym("dev-on-call-07@example.com"), False)
