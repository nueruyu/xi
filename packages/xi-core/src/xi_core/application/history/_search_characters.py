import re
from html import unescape

# CommonMark references require a semicolon and limit the length of numeric references.
_character_reference = re.compile(
    r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{0,31});"
)


def search_characters(text: str, bucketed: bool) -> str | None:
    characters = {c for c in set(text.casefold()) if c.isalnum()}
    if "&" in text:
        for reference in set(_character_reference.findall(text)):
            # The worker can match either the Markdown source or its rendered text.
            characters.update(c for c in unescape(reference).casefold() if c.isalnum())
    if "!" in text:
        characters.update("image")  # Rendered fallback for an image without alt text.
    if len(characters) <= 256:
        return "".join(sorted(characters))
    if not bucketed:
        return None
    # A 960-bit membership filter fits the existing 256-character budget as hex.
    # Collisions only retain extra candidates for the exact Markdown search.
    mask = 0
    for character in characters:
        mask |= 1 << (ord(character) % 960)
    return None if mask.bit_count() == 960 else f"~{mask:x}"
