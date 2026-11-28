import pytest
from xi_core.application.history import search_characters


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("**\u79fb\u884c** [plan](url)", "alnpru\u79fb\u884c"),
        ("&#109;", "019m"),
        ("cat && ls", "aclst"),
        ("&#x99c5;", "59cx\u99c5"),
        ("&Aacute;", "acetu\u00e1"),
        ("&#" + "9" * 5000 + ";", "9"),
        ("![](x)", "aegimx"),
        ("\u212a", "k"),
    ],
)
def test_characters_cover_source_and_rendered_markdown(
    text: str, expected: str
) -> None:
    assert search_characters(text, bucketed=False) == expected


def test_large_inventory_bounds_and_preserves_membership() -> None:
    alphabet = "".join(chr(0x4E00 + i) for i in range(320))
    text = alphabet + "&#x99c5;"
    assert search_characters(text, bucketed=False) is None
    encoded = search_characters(text, bucketed=True)
    assert encoded is not None and encoded.startswith("~") and len(encoded) <= 256
    mask = int(encoded[1:], 16)
    assert all(mask & (1 << (ord(c) % 960)) for c in alphabet + "59cx\u99c5")
    saturated = "".join(chr(0x4E00 + i) for i in range(960))
    assert search_characters(saturated, bucketed=True) is None
