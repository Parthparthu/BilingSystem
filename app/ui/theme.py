"""Design system tokens, typography scale, and ttk styling."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

COLORS = {
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "surface_muted": "#F1F5F9",
    "surface_hover": "#E2E8F0",
    "border": "#E2E8F0",
    "border_strong": "#CBD5E1",
    "sidebar_bg": "#0F172A",
    "sidebar_hover": "#1E293B",
    "sidebar_active": "#1D4ED8",
    "sidebar_text": "#CBD5E1",
    "sidebar_text_active": "#FFFFFF",
    "text": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "primary": "#1D4ED8",
    "primary_hover": "#1E40AF",
    "primary_tint": "#DBEAFE",
    "success": "#15803D",
    "success_bg": "#DCFCE7",
    "success_border": "#86EFAC",
    "warning": "#B45309",
    "warning_bg": "#FEF3C7",
    "warning_border": "#FCD34D",
    "error": "#B91C1C",
    "error_bg": "#FEE2E2",
    "error_border": "#FCA5A5",
    "info": "#1D4ED8",
    "info_bg": "#DBEAFE",
    "info_border": "#93C5FD",
}

FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Consolas"

FONTS = {
    "h1": (FONT_FAMILY, 17, "bold"),
    "h2": (FONT_FAMILY, 13, "bold"),
    "h3": (FONT_FAMILY, 11, "bold"),
    "kpi": (FONT_FAMILY, 19, "bold"),
    "body": (FONT_FAMILY, 10),
    "body_bold": (FONT_FAMILY, 10, "bold"),
    "caption": (FONT_FAMILY, 9),
    "caption_bold": (FONT_FAMILY, 9, "bold"),
    "nav": (FONT_FAMILY, 10, "bold"),
    "mono": (MONO_FAMILY, 10),
}

STATUS_DISPLAY = {
    "Paid": {"label": "[Paid]", "fg": COLORS["success"], "bg": COLORS["success_bg"], "border": COLORS["success_border"]},
    "Partially Paid": {"label": "[Partial]", "fg": COLORS["warning"], "bg": COLORS["warning_bg"], "border": COLORS["warning_border"]},
    "Unpaid": {"label": "[Unpaid]", "fg": COLORS["info"], "bg": COLORS["info_bg"], "border": COLORS["info_border"]},
    "Overdue": {"label": "[Overdue]", "fg": COLORS["error"], "bg": COLORS["error_bg"], "border": COLORS["error_border"]},
    "Active": {"label": "[Active]", "fg": COLORS["success"], "bg": COLORS["success_bg"], "border": COLORS["success_border"]},
    "Archived": {"label": "[Archived]", "fg": COLORS["text_muted"], "bg": COLORS["surface_muted"], "border": COLORS["border_strong"]},
    "Inactive": {"label": "[Inactive]", "fg": COLORS["text_muted"], "bg": COLORS["surface_muted"], "border": COLORS["border_strong"]},
}


def configure_ttk_styles(root: tk.Misc) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", font=FONTS["body"], background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Surface.TFrame", background=COLORS["surface"])
    style.configure("Muted.TFrame", background=COLORS["surface_muted"])

    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=FONTS["body"])
    style.configure("Surface.TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=FONTS["body"])
    style.configure("Muted.TLabel", background=COLORS["surface"], foreground=COLORS["text_muted"], font=FONTS["caption"])
    style.configure("FieldLabel.TLabel", background=COLORS["surface"], foreground=COLORS["text_secondary"], font=FONTS["caption_bold"])

    style.configure("TEntry", fieldbackground=COLORS["surface"], foreground=COLORS["text"], bordercolor=COLORS["border_strong"], lightcolor=COLORS["primary"], padding=6)
    style.configure("TCombobox", fieldbackground=COLORS["surface"], foreground=COLORS["text"], bordercolor=COLORS["border_strong"], padding=5)
    style.map("TCombobox", fieldbackground=[("readonly", COLORS["surface"])], selectbackground=[("readonly", COLORS["primary_tint"])], selectforeground=[("readonly", COLORS["text"])])

    style.configure("TCheckbutton", background=COLORS["surface"], foreground=COLORS["text"], font=FONTS["body"])
    style.configure("TRadiobutton", background=COLORS["surface"], foreground=COLORS["text"], font=FONTS["body"])

    style.configure(
        "Primary.TButton",
        background=COLORS["primary"],
        foreground="#FFFFFF",
        borderwidth=0,
        focusthickness=1,
        focuscolor=COLORS["primary_hover"],
        padding=(14, 7),
        font=FONTS["body_bold"],
    )
    style.map("Primary.TButton", background=[("active", COLORS["primary_hover"]), ("disabled", COLORS["border_strong"])])

    style.configure(
        "Secondary.TButton",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border_strong"],
        borderwidth=1,
        padding=(12, 7),
        font=FONTS["body"],
    )
    style.map("Secondary.TButton", background=[("active", COLORS["surface_muted"])])

    style.configure(
        "Success.TButton",
        background=COLORS["success"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(14, 7),
        font=FONTS["body_bold"],
    )
    style.map("Success.TButton", background=[("active", "#166534")])

    style.configure(
        "Danger.TButton",
        background=COLORS["error"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(12, 7),
        font=FONTS["body_bold"],
    )
    style.map("Danger.TButton", background=[("active", "#991B1B")])

    style.configure(
        "App.Treeview",
        background=COLORS["surface"],
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        rowheight=32,
        font=FONTS["body"],
    )
    style.configure(
        "App.Treeview.Heading",
        background=COLORS["surface_muted"],
        foreground=COLORS["text_secondary"],
        bordercolor=COLORS["border"],
        relief="flat",
        padding=(8, 7),
        font=FONTS["caption_bold"],
    )
    style.map(
        "App.Treeview",
        background=[("selected", COLORS["primary_tint"])],
        foreground=[("selected", COLORS["text"])],
    )
    style.map("App.Treeview.Heading", background=[("active", COLORS["border"])])

    style.configure("App.TNotebook", background=COLORS["bg"], borderwidth=0)
    style.configure("App.TNotebook.Tab", background=COLORS["surface_muted"], foreground=COLORS["text_secondary"], padding=(14, 7), font=FONTS["body_bold"])
    style.map(
        "App.TNotebook.Tab",
        background=[("selected", COLORS["surface"])],
        foreground=[("selected", COLORS["primary"])],
    )
    return style
