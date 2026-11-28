import socket

import pytest
from xi_core.infrastructure.pydantic_agent._public_pages import (
    _public_socket,
    permitted_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "http://docs.example.org/",
        "https://docs.example.org:8443/",
        "https://reader@docs.example.org/",
        "https://sub.docs.example.org/",
        "https://elsewhere.test/",
    ],
)
def test_research_requires_the_exact_permitted_https_origin(url: str) -> None:
    assert not permitted_url(url, ("docs.example.org",))


def test_private_address_is_rejected_before_opening_a_socket() -> None:
    with pytest.raises(OSError, match="public network"):
        _public_socket((socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", 443)))
