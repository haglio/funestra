from __future__ import annotations


def tiles_across(source: tuple[int, int], viewport: tuple[int, int]) -> int:
    source_width, source_height = source
    viewport_width, viewport_height = viewport
    if source_width >= source_height or viewport_width <= viewport_height:
        return 1
    return viewport_width * source_height // (viewport_height * source_width)
