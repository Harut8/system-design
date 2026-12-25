"""Two deliberately simplified HTTP/1.1 body framers that disagree, and one that refuses ambiguity.

This parses bytes in memory. It opens no sockets and is not an attack tool (security/03).
"""


def split_head(raw: bytes) -> tuple[bytes, list[tuple[str, str]], bytes]:
    head, _, rest = raw.partition(b"\r\n\r\n")
    request_line, *lines = head.split(b"\r\n")
    headers = []
    for line in lines:
        name, _, value = line.decode("latin-1").partition(":")
        headers.append((name.lower(), value.strip()))
    return request_line, headers, rest


def _dechunk(rest: bytes) -> tuple[bytes, bytes]:
    body = b""
    while True:
        size, sep, rest = rest.partition(b"\r\n")
        if not sep:
            raise ValueError("truncated chunk")
        n = int(size, 16)
        if n == 0:
            return body, rest[2:]  # skip the final CRLF; trailers are ignored in this toy
        body, rest = body + rest[:n], rest[n + 2:]


def by_content_length(raw: bytes) -> tuple[bytes, bytes]:
    """A front end that only looks at Content-Length. Returns (body, leftover on the connection)."""
    _, headers, rest = split_head(raw)
    n = int(dict(headers).get("content-length", 0))
    return rest[:n], rest[n:]


def by_transfer_encoding(raw: bytes) -> tuple[bytes, bytes]:
    """A back end that prefers Transfer-Encoding, as RFC 9112 says it must."""
    _, headers, rest = split_head(raw)
    if dict(headers).get("transfer-encoding") == "chunked":
        return _dechunk(rest)
    return by_content_length(raw)


def strict(raw: bytes) -> tuple[bytes, bytes]:
    """Reject anything two parsers could read differently, then parse."""
    head = raw.partition(b"\r\n\r\n")[0]
    if b"\n" in head.replace(b"\r\n", b""):
        raise ValueError("bare LF in headers")
    for line in head.split(b"\r\n")[1:]:
        name = line.partition(b":")[0]
        if not name or name != name.strip() or b":" not in line:
            raise ValueError("malformed header line")
    _, headers, _ = split_head(raw)
    lengths = [v for k, v in headers if k == "content-length"]
    encodings = [v for k, v in headers if k == "transfer-encoding"]
    if lengths and encodings:
        raise ValueError("both Content-Length and Transfer-Encoding")
    if len(lengths) > 1 or len(encodings) > 1:
        raise ValueError("repeated framing header")
    if lengths and not (lengths[0].isascii() and lengths[0].isdigit()):
        raise ValueError("bad Content-Length")
    if encodings and encodings[0].lower() != "chunked":
        raise ValueError("unsupported Transfer-Encoding")
    if encodings:
        return _dechunk(split_head(raw)[2])
    return by_content_length(raw)


AMBIGUOUS = (
    b"POST /search HTTP/1.1\r\nHost: shop.example\r\n"
    b"Content-Length: 34\r\nTransfer-Encoding: chunked\r\n\r\n"
    b"0\r\n\r\n"
    b"GET /leftover HTTP/1.1\r\nX: "
)

if __name__ == "__main__":
    print("front end sees leftover:", by_content_length(AMBIGUOUS)[1])
    print("back end sees leftover: ", by_transfer_encoding(AMBIGUOUS)[1])
    try:
        strict(AMBIGUOUS)
    except ValueError as e:
        print("strict parser:          ", e)
