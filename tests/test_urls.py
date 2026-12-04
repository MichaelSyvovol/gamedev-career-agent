import pytest

from hunter.urls import public_https


@pytest.mark.parametrize("u", ["https://example.com/x", "https://jobs.studio.co.uk/a?b=1"])
def test_public_ok(u):
    assert public_https(u)


@pytest.mark.parametrize("u", [
    "http://example.com", "https://127.0.0.1/", "https://[::1]/", "https://10.0.0.1/x", "https://localhost/",
    "https://a.localhost/", "https://printer.local/", "https://db.internal/", "https://trusted.example@evil.example/",
    "https://user:pw@example.com/", "https://intranet/", "https://example.com:bad/", "", None, 5, "javascript:alert(1)"])
def test_public_rejected(u):
    assert not public_https(u)
