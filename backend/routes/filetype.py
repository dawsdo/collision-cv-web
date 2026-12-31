"""Recognize a file by its first bytes, whatever its name says."""

SIGNATURE_BYTES = 12

# MP4 and MOV files are made of boxes, each with its type in bytes 4 to 8. Most
# start with "ftyp", but some valid files put one of the others first.
_FIRST_BOXES = (
    b"ftyp",
    b"styp",
    b"moov",
    b"mdat",
    b"wide",
    b"free",
    b"skip",
    b"pnot",
    b"uuid",
)


def sniff_kind(head: bytes) -> str | None:
    """
    Return "image" for JPEG and PNG, "video" for MP4, MOV and WebM, else None.

    `head` is the start of the file, at least SIGNATURE_BYTES long if it has that many.
    """
    if head.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return "image"
    if head[4:8] in _FIRST_BOXES or head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video"
    return None
