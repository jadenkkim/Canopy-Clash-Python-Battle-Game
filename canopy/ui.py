"""
Reusable Pygame UI widgets: floating combat text, buttons and the
setup-screen unit slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import pygame

from canopy.config import (
    COL_DISABLED_BG,
    COL_DISABLED_TEXT,
    COL_GOLD,
    COL_TEXT_LIGHT,
    COL_TEXT_MUTED,
    PROFESSIONS,
)

# Setup-screen card geometry (shared by the renderer and the click handler)
SETUP_CARD_WIDTH: int = 268
SETUP_CARD_GAP: int = 22
SETUP_CARD_Y: int = 185
SETUP_CARD_HEIGHT: int = 335


@dataclass
class FloatingText:
    """Animated combat popup (`-HP`, `+EPX`, `CRITICAL!`, `LEVEL UP!`)."""

    text: str
    x: float
    y: float
    color: Tuple[int, int, int]
    lifetime: float = 1.35
    elapsed: float = 0.0
    vy: float = -42.0

    @property
    def is_alive(self) -> bool:
        return self.elapsed < self.lifetime

    def update(self, dt: float) -> None:
        self.elapsed += dt
        self.y += self.vy * dt
        self.vy *= 0.985

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        if not self.is_alive:
            return
        alpha = max(0, min(255, int(255 * (1.0 - (self.elapsed / self.lifetime) ** 1.6))))
        txt_surf = font.render(self.text, True, self.color)
        shadow_surf = font.render(self.text, True, (10, 14, 12))
        txt_surf.set_alpha(alpha)
        shadow_surf.set_alpha(alpha)
        draw_x = int(self.x - txt_surf.get_width() // 2)
        draw_y = int(self.y - txt_surf.get_height() // 2)
        surface.blit(shadow_surf, (draw_x + 2, draw_y + 2))
        surface.blit(txt_surf, (draw_x, draw_y))


# ---------------------------------------------------------------------------
# Lightweight UI Button Helper
# ---------------------------------------------------------------------------
@dataclass
class UIButton:
    """Clickable rectangular button with hover, active, and disabled states."""

    rect: pygame.Rect
    label: str
    sublabel: str = ""
    bg_color: Tuple[int, int, int] = (40, 68, 58)
    hover_color: Tuple[int, int, int] = (54, 92, 78)
    border_color: Tuple[int, int, int] = (92, 148, 126)
    text_color: Tuple[int, int, int] = COL_TEXT_LIGHT
    enabled: bool = True
    selected: bool = False

    def contains(self, pos: Tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(pos)

    def draw(
        self,
        surface: pygame.Surface,
        font_main: pygame.font.Font,
        font_sub: Optional[pygame.font.Font],
        mouse_pos: Tuple[int, int],
    ) -> None:
        if not self.enabled:
            bg = COL_DISABLED_BG
            border = (62, 74, 72)
            fg = COL_DISABLED_TEXT
        else:
            hovered = self.rect.collidepoint(mouse_pos)
            bg = self.hover_color if hovered else self.bg_color
            border = COL_GOLD if self.selected else (COL_TEXT_LIGHT if hovered else self.border_color)
            fg = self.text_color

        pygame.draw.rect(surface, bg, self.rect, border_radius=7)
        pygame.draw.rect(surface, border, self.rect, 2 if self.selected else 1, border_radius=7)

        main_surf = font_main.render(self.label, True, fg)
        if self.sublabel and font_sub is not None:
            sub_fg = COL_DISABLED_TEXT if not self.enabled else COL_TEXT_MUTED
            sub_surf = font_sub.render(self.sublabel, True, sub_fg)
            total_h = main_surf.get_height() + sub_surf.get_height() + 2
            top_y = self.rect.centery - total_h // 2
            surface.blit(main_surf, (self.rect.centerx - main_surf.get_width() // 2, top_y))
            surface.blit(
                sub_surf,
                (
                    self.rect.centerx - sub_surf.get_width() // 2,
                    top_y + main_surf.get_height() + 2,
                ),
            )
        else:
            surface.blit(
                main_surf,
                (
                    self.rect.centerx - main_surf.get_width() // 2,
                    self.rect.centery - main_surf.get_height() // 2,
                ),
            )


@dataclass
class SetupSlot:
    """Editable player unit slot on the Setup screen."""

    name: str
    profession: str = "TrashCan"


def setup_card_x(index: int, count: int, arena_width: int) -> int:
    """Left x of setup card `index` when `count` cards are centred in the arena."""
    total_w = count * SETUP_CARD_WIDTH + (count - 1) * SETUP_CARD_GAP
    return (arena_width - total_w) // 2 + index * (SETUP_CARD_WIDTH + SETUP_CARD_GAP)


def setup_card_rects(
    index: int, count: int, arena_width: int
) -> Tuple[pygame.Rect, Dict[str, pygame.Rect]]:
    """Name box and the three profession buttons of setup card `index`."""
    cx = setup_card_x(index, count, arena_width)
    name_rect = pygame.Rect(cx + 18, 355, SETUP_CARD_WIDTH - 36, 36)
    gap = 6
    btn_w = (SETUP_CARD_WIDTH - 36 - 2 * gap) // len(PROFESSIONS)
    prof_rects = {
        prof: pygame.Rect(cx + 18 + k * (btn_w + gap), 425, btn_w, 46)
        for k, prof in enumerate(PROFESSIONS)
    }
    return name_rect, prof_rects
