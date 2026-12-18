def format_bytes(size_bytes: int, binary: bool = True, precision: int = 2) -> str:
    if size_bytes < 0:
        raise ValueError("size_bytes must be non-negative")
    if size_bytes == 0:
        return "0 B"

    base = 1024 if binary else 1000
    units = (
        ["B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB", "ZiB", "YiB"]
        if binary
        else ["B", "KB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB"]
    )

    idx = 0
    value = float(size_bytes)
    while value >= base and idx < len(units) - 1:
        value /= base
        idx += 1

    return f"{size_bytes} B" if idx == 0 else f"{value:.{precision}f} {units[idx]}"
