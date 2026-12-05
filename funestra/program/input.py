from __future__ import annotations

from collections.abc import Callable

import pygame

_HELD = (("shift", pygame.KMOD_SHIFT), ("ctrl", pygame.KMOD_CTRL), ("alt", pygame.KMOD_ALT))


def held_with(mod: int) -> str:
    return "+".join(name for name, mask in _HELD if mod & mask)


class Input:
    def __init__(self, funestra, *, keys: Callable[[str, str], None] | None = None,
                 focused: Callable[[], None] | None = None,
                 pointer_at: Callable[[], tuple[int, int]] = pygame.mouse.get_pos) -> None:
        self._funestra = funestra
        self._keys = keys
        self._focused = focused
        self._pointer_at = pointer_at

    def deal(self, events, viewport: tuple[int, int]) -> None:
        for ev in events:
            if ev.type == pygame.QUIT:
                self._funestra.close_requested()
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self._funestra.press(*ev.pos, viewport=viewport)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                self._funestra.right_press(*ev.pos, viewport=viewport)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 2:
                self._funestra.wheel_press(*ev.pos, viewport=viewport)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                self._funestra.release()
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 2:
                self._funestra.wheel_release()
            elif ev.type == pygame.MOUSEMOTION:
                self._funestra.motion(*ev.pos, held=bool(ev.buttons[0]), viewport=viewport)
            elif ev.type == pygame.MOUSEWHEEL:
                self._funestra.wheel(*self._pointer_at(), ev.y, viewport=viewport)
            elif ev.type == pygame.WINDOWLEAVE:
                self._funestra.leave()
            elif ev.type == pygame.KEYDOWN and self._keys is not None:
                self._keys(pygame.key.name(ev.key), held_with(ev.mod))
            elif ev.type == pygame.WINDOWFOCUSGAINED and self._focused is not None:
                self._focused()
