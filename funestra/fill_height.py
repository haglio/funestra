from __future__ import annotations


def cut_to_fill_height(source: tuple[int, int], viewport: tuple[int, int]) -> tuple[int, int] | None:
    source_width, source_height = source
    viewport_width, viewport_height = viewport
    if min(source_width, source_height, viewport_width) <= 0 or viewport_height <= viewport_width:
        return None
    if source_width * viewport_height <= viewport_width * source_height:
        return None
    kept = max(1, round(source_height * viewport_width / viewport_height))
    return (source_width - kept) // 2, kept
