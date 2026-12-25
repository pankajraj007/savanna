import pytest

from app.agent.tools import _check_url_syntax


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://localhost/admin",
        "http://127.0.0.1/",
        "http://192.168.1.10/",
        "http://example.com:8080/",
        "http://user:password@example.com/",
    ],
)
def test_rejects_unsafe_url(url: str) -> None:
    with pytest.raises(ValueError):
        _check_url_syntax(url)


def test_accepts_public_https_url_syntax() -> None:
    assert _check_url_syntax("https://example.com/path") == ("example.com", 443)
