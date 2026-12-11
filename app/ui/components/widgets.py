"""Reusable desktop UI widgets: Card, StatCard, SearchBar, DataTable, ToastBanner, EmptyState."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Sequence

from app.ui.theme import COLORS, FONTS, STATUS_DISPLAY


class Card(tk.Frame):
    """Surface card with crisp 1px border."""

    def __init__(self, parent: tk.Misc, padding: int = 16, **kwargs: Any) -> None:
        super().__init__(
            parent,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            bd=0,
            **kwargs,
        )
        self.body = tk.Frame(self, bg=COLORS["surface"])
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


class StatCard(tk.Frame):
    """Dashboard KPI card with semantic accent stripe."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        value: str = "—",
        subtitle: str = "",
        accent: str = COLORS["primary"],
    ) -> None:
        super().__init__(
            parent,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            bd=0,
        )
        stripe = tk.Frame(self, bg=accent, height=3)
        stripe.pack(fill="x", side="top")

        inner = tk.Frame(self, bg=COLORS["surface"])
        inner.pack(fill="both", expand=True, padx=16, pady=12)

        self.title_lbl = tk.Label(inner, text=title, bg=COLORS["surface"], fg=COLORS["text_muted"], font=FONTS["caption_bold"], anchor="w")
        self.title_lbl.pack(fill="x")

        self.value_lbl = tk.Label(inner, text=value, bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["kpi"], anchor="w")
        self.value_lbl.pack(fill="x", pady=(4, 2))

        self.sub_lbl = tk.Label(inner, text=subtitle, bg=COLORS["surface"], fg=COLORS["text_secondary"], font=FONTS["caption"], anchor="w")
        self.sub_lbl.pack(fill="x")

    def update_data(self, value: str, subtitle: str = "") -> None:
        self.value_lbl.configure(text=value)
        self.sub_lbl.configure(text=subtitle)


class SearchBar(tk.Frame):
    """Search input with placeholder label and clear button."""

    def __init__(
        self,
        parent: tk.Misc,
        placeholder: str = "Search...",
        on_change: Callable[[str], None] | None = None,
        width: int = 28,
    ) -> None:
        super().__init__(parent, bg=COLORS["surface"], highlightbackground=COLORS["border_strong"], highlightthickness=1)
        self._on_change = on_change
        self.var = tk.StringVar()
        self._after_id: str | None = None

        tk.Label(self, text="Search:", bg=COLORS["surface"], fg=COLORS["text_muted"], font=FONTS["caption_bold"]).pack(side="left", padx=(8, 4))
        self.entry = tk.Entry(
            self,
            textvariable=self.var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            relief="flat",
            font=FONTS["body"],
            width=width,
        )
        self.entry.pack(side="left", fill="x", expand=True, pady=5)
        self.entry.bind("<KeyRelease>", self._schedule_change)
        self.entry.bind("<Return>", lambda _e: self._trigger_now())

        clear_btn = tk.Button(
            self,
            text="✕",
            command=self.clear,
            bg=COLORS["surface"],
            fg=COLORS["text_muted"],
            activebackground=COLORS["surface_muted"],
            relief="flat",
            bd=0,
            cursor="hand2",
            font=FONTS["caption_bold"],
            padx=6,
        )
        clear_btn.pack(side="right", padx=2)
        if placeholder:
            self.entry.configure(takefocus=True)

    def _schedule_change(self, _event: tk.Event | None = None) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(160, self._trigger_now)

    def _trigger_now(self) -> None:
        self._after_id = None
        if self._on_change:
            self._on_change(self.var.get())

    def clear(self) -> None:
        self.var.set("")
        self._trigger_now()

    def get(self) -> str:
        return self.var.get().strip()


class EmptyState(tk.Frame):
    """Friendly empty-state placeholder inside tables or containers."""

    def __init__(self, parent: tk.Misc, title: str, message: str) -> None:
        super().__init__(parent, bg=COLORS["surface"])
        tk.Label(self, text=title, bg=COLORS["surface"], fg=COLORS["text"], font=FONTS["h3"]).pack(pady=(24, 4))
        tk.Label(self, text=message, bg=COLORS["surface"], fg=COLORS["text_muted"], font=FONTS["body"], wraplength=420, justify="center").pack(pady=(0, 24))


def _sort_key(value: Any) -> tuple[int, float | str]:
    text = str(value or "").strip()
    cleaned = re.sub(r"[₹,\s%]", "", text)
    if cleaned and re.fullmatch(r"-?\d+(?:\.\d+)?", cleaned):
        return (0, float(cleaned))
    return (1, text.lower())


class DataTable(tk.Frame):
    """Sortable Treeview wrapper with scrollbars, zebra striping, and empty state."""

    def __init__(
        self,
        parent: tk.Misc,
        columns: Sequence[tuple[str, str, int, str]],  # (key, heading, width, anchor)
        empty_title: str = "No records found",
        empty_message: str = "Try adjusting filters or add a new record.",
        on_select: Callable[[Any], None] | None = None,
        on_double_click: Callable[[Any], None] | None = None,
        height: int = 12,
    ) -> None:
        super().__init__(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        self._columns = list(columns)
        self._on_select = on_select
        self._on_double_click = on_double_click
        self._sort_state: dict[str, bool] = {}
        self._row_payloads: dict[str, Any] = {}

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        col_ids = [c[0] for c in self._columns]
        self.tree = ttk.Treeview(
            self,
            columns=col_ids,
            show="headings",
            style="App.Treeview",
            selectmode="browse",
            height=height,
        )
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        for key, heading, width, anchor in self._columns:
            self.tree.heading(key, text=heading, anchor=anchor, command=lambda k=key: self.sort_by(k))
            self.tree.column(key, width=width, minwidth=max(60, width // 2), anchor=anchor, stretch=True)

        self.tree.tag_configure("odd", background="#FFFFFF")
        self.tree.tag_configure("even", background="#F8FAFC")
        self.tree.tag_configure("status_paid", foreground=COLORS["success"])
        self.tree.tag_configure("status_overdue", foreground=COLORS["error"])
        self.tree.tag_configure("status_partial", foreground=COLORS["warning"])
        self.tree.tag_configure("status_archived", foreground=COLORS["text_muted"])

        self.empty_view = EmptyState(self, empty_title, empty_message)

        self.tree.bind("<<TreeviewSelect>>", self._handle_select)
        self.tree.bind("<Double-1>", self._handle_double_click)

    def set_rows(self, rows: Sequence[tuple[Sequence[Any], Any, str | None]]) -> None:
        """Populate table with (display_values, payload, optional_tag)."""
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._row_payloads.clear()

        if not rows:
            self.empty_view.place(relx=0.5, rely=0.5, anchor="center")
            return

        self.empty_view.place_forget()
        for idx, (values, payload, extra_tag) in enumerate(rows):
            tags = ["even" if idx % 2 == 1 else "odd"]
            if extra_tag:
                tags.append(extra_tag)
            iid = self.tree.insert("", "end", values=list(values), tags=tuple(tags))
            self._row_payloads[iid] = payload

    def selected_payload(self) -> Any | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return self._row_payloads.get(sel[0])

    def sort_by(self, col_key: str) -> None:
        reverse = not self._sort_state.get(col_key, False)
        self._sort_state[col_key] = reverse
        items = [(self.tree.set(iid, col_key), iid) for iid in self.tree.get_children("")]
        items.sort(key=lambda pair: _sort_key(pair[0]), reverse=reverse)
        for index, (_, iid) in enumerate(items):
            self.tree.move(iid, "", index)
            old_tags = [t for t in self.tree.item(iid, "tags") if t not in ("odd", "even")]
            zebra = "even" if index % 2 == 1 else "odd"
            self.tree.item(iid, tags=(zebra, *old_tags))

    def _handle_select(self, _event: tk.Event) -> None:
        if self._on_select:
            self._on_select(self.selected_payload())

    def _handle_double_click(self, _event: tk.Event) -> None:
        if self._on_double_click:
            payload = self.selected_payload()
            if payload is not None:
                self._on_double_click(payload)


class ToastBanner(tk.Frame):
    """Non-blocking semantic notification bar with icon/text and auto-dismiss."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=COLORS["info_bg"], highlightbackground=COLORS["info_border"], highlightthickness=1)
        self._timer_id: str | None = None
        self.icon_lbl = tk.Label(self, text="", bg=COLORS["info_bg"], fg=COLORS["info"], font=FONTS["body_bold"])
        self.icon_lbl.pack(side="left", padx=(12, 6), pady=8)

        self.msg_lbl = tk.Label(self, text="", bg=COLORS["info_bg"], fg=COLORS["text"], font=FONTS["body"], anchor="w", justify="left")
        self.msg_lbl.pack(side="left", fill="x", expand=True, pady=8)

        self.close_btn = tk.Button(
            self,
            text="✕",
            command=self.hide,
            bg=COLORS["info_bg"],
            fg=COLORS["text_secondary"],
            relief="flat",
            bd=0,
            cursor="hand2",
            font=FONTS["caption_bold"],
            padx=10,
        )
        self.close_btn.pack(side="right")

    def show(self, message: str, level: str = "info", duration_ms: int = 5000) -> None:
        styles = {
            "success": ("✓", COLORS["success"], COLORS["success_bg"], COLORS["success_border"]),
            "error": ("✕", COLORS["error"], COLORS["error_bg"], COLORS["error_border"]),
            "warning": ("!", COLORS["warning"], COLORS["warning_bg"], COLORS["warning_border"]),
            "info": ("i", COLORS["info"], COLORS["info_bg"], COLORS["info_border"]),
        }
        icon, fg, bg, border = styles.get(level, styles["info"])
        self.configure(bg=bg, highlightbackground=border)
        self.icon_lbl.configure(text=icon, bg=bg, fg=fg)
        self.msg_lbl.configure(text=message, bg=bg, fg=COLORS["text"])
        self.close_btn.configure(bg=bg)

        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None
        self.pack(fill="x", padx=20, pady=(12, 0))
        if duration_ms > 0:
            self._timer_id = self.after(duration_ms, self.hide)

    def hide(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None
        self.pack_forget()


def format_status_label(status: str) -> str:
    return STATUS_DISPLAY.get(status, {}).get("label", status)
