"""Lightweight, responsive Tkinter Canvas charts driven strictly by live SQLite data."""
from __future__ import annotations

import tkinter as tk
from typing import Sequence

from app.ui.theme import COLORS, FONTS
from app.utils.currency import format_inr


def _compact_inr(paise: int) -> str:
    rupees = paise / 100.0
    if rupees >= 10_000_000:
        return f"₹{rupees / 10_000_000:.1f}Cr"
    if rupees >= 100_000:
        return f"₹{rupees / 100_000:.1f}L"
    if rupees >= 1_000:
        return f"₹{rupees / 1_000:.0f}K"
    return f"₹{rupees:.0f}"


class MonthlyRevenueChart(tk.Canvas):
    """Grouped bar chart of Monthly Billed vs Collected revenue."""

    def __init__(self, parent: tk.Misc, height: int = 230) -> None:
        super().__init__(parent, bg=COLORS["surface"], height=height, highlightthickness=0, bd=0)
        self._series: list[tuple[str, int, int]] = []
        self._bars: list[tuple[int, str]] = []
        self._tooltip_id: int | None = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self._clear_tooltip())

    def set_data(self, series: Sequence[tuple[str, int, int]]) -> None:
        self._series = list(series)
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        self._bars.clear()
        w = max(self.winfo_width(), 320)
        h = max(self.winfo_height(), 200)

        if not self._series:
            self.create_text(
                w / 2,
                h / 2 - 8,
                text="No billing history yet",
                fill=COLORS["text"],
                font=FONTS["h3"],
            )
            self.create_text(
                w / 2,
                h / 2 + 14,
                text="Monthly billed vs collected trends will appear once invoices are recorded.",
                fill=COLORS["text_muted"],
                font=FONTS["caption"],
            )
            return

        # Legend
        self.create_rectangle(w - 190, 10, w - 178, 20, fill=COLORS["primary"], outline="")
        self.create_text(w - 172, 15, text="Billed", anchor="w", fill=COLORS["text_secondary"], font=FONTS["caption"])
        self.create_rectangle(w - 110, 10, w - 98, 20, fill=COLORS["success"], outline="")
        self.create_text(w - 92, 15, text="Collected", anchor="w", fill=COLORS["text_secondary"], font=FONTS["caption"])

        pad_l, pad_r, pad_t, pad_b = 64, 18, 32, 34
        plot_w = max(60, w - pad_l - pad_r)
        plot_h = max(60, h - pad_t - pad_b)

        max_val = max(max(b, c) for _, b, c in self._series)
        max_val = max(max_val, 100)

        # Horizontal gridlines (4 steps)
        for step in range(5):
            frac = step / 4.0
            y = pad_t + plot_h - frac * plot_h
            self.create_line(pad_l, y, w - pad_r, y, fill=COLORS["border"], dash=(2, 2))
            val = int(max_val * frac)
            self.create_text(pad_l - 8, y, text=_compact_inr(val), anchor="e", fill=COLORS["text_muted"], font=FONTS["caption"])

        group_w = plot_w / len(self._series)
        bar_w = max(6.0, min(24.0, group_w * 0.30))

        for idx, (ym, billed, collected) in enumerate(self._series):
            cx = pad_l + (idx + 0.5) * group_w
            bh = (billed / max_val) * plot_h
            ch = (collected / max_val) * plot_h
            y0 = pad_t + plot_h

            b_id = self.create_rectangle(cx - bar_w - 2, y0 - bh, cx - 2, y0, fill=COLORS["primary"], outline="")
            c_id = self.create_rectangle(cx + 2, y0 - ch, cx + bar_w + 2, y0, fill=COLORS["success"], outline="")
            self._bars.append((b_id, f"{ym} Billed: {format_inr(billed)}"))
            self._bars.append((c_id, f"{ym} Collected: {format_inr(collected)}"))

            self.create_text(cx, y0 + 14, text=ym, fill=COLORS["text_secondary"], font=FONTS["caption"])

    def _on_motion(self, event: tk.Event) -> None:
        self._clear_tooltip()
        overlapping = self.find_overlapping(event.x - 2, event.y - 2, event.x + 2, event.y + 2)
        for item_id, label in self._bars:
            if item_id in overlapping:
                tx = min(max(event.x, 80), max(80, self.winfo_width() - 90))
                ty = max(18, event.y - 16)
                self._tooltip_id = self.create_text(tx, ty, text=label, fill=COLORS["text"], font=FONTS["caption_bold"])
                break

    def _clear_tooltip(self) -> None:
        if self._tooltip_id is not None:
            self.delete(self._tooltip_id)
            self._tooltip_id = None


class InvoiceStatusChart(tk.Canvas):
    """Horizontal stacked breakdown bar for Paid / Partially Paid / Unpaid / Overdue."""

    def __init__(self, parent: tk.Misc, height: int = 120) -> None:
        super().__init__(parent, bg=COLORS["surface"], height=height, highlightthickness=0, bd=0)
        self._counts: list[tuple[str, int, str]] = []
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_counts(self, paid: int, partial: int, unpaid: int, overdue: int) -> None:
        self._counts = [
            ("Paid", paid, COLORS["success"]),
            ("Partially Paid", partial, COLORS["warning"]),
            ("Unpaid", unpaid, COLORS["primary"]),
            ("Overdue", overdue, COLORS["error"]),
        ]
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 280)
        total = sum(c for _, c, _ in self._counts)
        if total == 0:
            self.create_text(w / 2, 54, text="No invoices created yet", fill=COLORS["text_muted"], font=FONTS["body"])
            return

        bar_x0, bar_x1 = 8, w - 8
        bar_w = max(40, bar_x1 - bar_x0)
        y0, y1 = 16, 40

        cur_x = float(bar_x0)
        for _, count, color in self._counts:
            if count <= 0:
                continue
            seg_w = (count / total) * bar_w
            self.create_rectangle(cur_x, y0, cur_x + seg_w, y1, fill=color, outline="#FFFFFF", width=1)
            cur_x += seg_w

        # Legend rows
        lx, ly = 8, 58
        col_w = max(120, (w - 16) / 2)
        for idx, (label, count, color) in enumerate(self._counts):
            col = idx % 2
            row = idx // 2
            x = lx + col * col_w
            y = ly + row * 24
            pct = (count / total) * 100.0
            self.create_rectangle(x, y, x + 10, y + 10, fill=color, outline="")
            self.create_text(
                x + 16,
                y + 5,
                text=f"{label}: {count} ({pct:.0f}%)",
                anchor="w",
                fill=COLORS["text_secondary"],
                font=FONTS["caption_bold"],
            )
