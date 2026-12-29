"""A player's photo as it comes from a browser, which already cut it to a small square. Nothing of that is taken on trust.

Only JPEG, which every browser can write. The file is taken apart into its segments and put together again from those a
picture needs: size, tables, scans. Everything else is gone, whatever it says: EXIF with place and camera, thumbnails, colour
profiles, comments, and anything after the end. The pixels are not decoded here; their number is, so no small file can become a large one."""
MAX_PHOTO = 12 * 1024
SIDES = range(64, 129)  # a square of this many pixels
_FRAMES = (0xC0, 0xC1, 0xC2)  # baseline, extended, progressive
_KEPT = (0xDB, 0xC4, 0xDD)  # tables, and how often the scan starts anew


def clean(data: bytes) -> bytes:
    """The same picture without anything else in the file. ValueError for whatever is not such a picture."""
    if len(data) > MAX_PHOTO or data[:2] != b"\xff\xd8":
        raise ValueError("no jpeg")
    out, at, parts, scans = bytearray(b"\xff\xd8"), 2, 0, 0
    while True:
        if data[at:at + 1] != b"\xff":
            raise ValueError("no marker")
        while data[at + 1:at + 2] == b"\xff":  # filling
            at += 1
        kind = data[at + 1] if at + 1 < len(data) else 0
        if kind == 0xD9:
            if not scans:
                raise ValueError("no picture")
            return bytes(out + b"\xff\xd9")
        size = int.from_bytes(data[at + 2:at + 4])
        end = at + 2 + size
        if size < 2 or end > len(data):
            raise ValueError("cut off")
        body = data[at + 4:end]
        if kind in _FRAMES:
            if parts or len(body) < 6 or body[0] != 8 or body[5] not in (1, 3) or len(body) != 6 + 3 * body[5]:
                raise ValueError("frame")
            high, wide, parts = int.from_bytes(body[1:3]), int.from_bytes(body[3:5]), body[5]
            if high != wide or wide not in SIDES:
                raise ValueError("size")
            if any(not (1 <= body[i] >> 4 <= 4 and 1 <= body[i] & 15 <= 4) for i in range(7, len(body), 3)):
                raise ValueError("sampling")
        elif kind == 0xDA:
            if not parts or not body or not 1 <= body[0] <= parts or len(body) != 4 + 2 * body[0]:
                raise ValueError("scan")
            scans += 1
            while True:  # the pixels: up to the next marker that is not part of them
                end = data.find(b"\xff", end)
                if end < 0 or end + 1 >= len(data):
                    raise ValueError("no end")
                if data[end + 1] and not 0xD0 <= data[end + 1] <= 0xD7:
                    break
                end += 2
        elif kind not in _KEPT:
            if not (0xE0 <= kind <= 0xEF or kind == 0xFE):  # those are left out; nothing else belongs in a picture from a browser
                raise ValueError("segment")
            at = end
            continue
        out += data[at:end]
        at = end
