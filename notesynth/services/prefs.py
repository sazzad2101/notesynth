"""
Each user's own look: Settings (app font, notes font, theme colour) and, per class, the
notebook page style. Purely personal - nobody else ever sees another person's choices.
The allowed values live in notesynth/design.py.
"""
from sqlalchemy import select

from .. import design as DS
from ..db import ClassPrefs, Membership, User, UserPrefs, now
from . import Invalid, NotFound


def get_prefs(db, user: User) -> dict:
    p = db.get(UserPrefs, user.id)
    chosen = {"app_font": p.app_font, "note_font": p.note_font, "accent": p.accent, "dark": p.dark,
              "bg_light": p.bg_light, "bg_dark": p.bg_dark} if p else {}
    return {**DS.valid_prefs(chosen), "preset": DS.preset()}


def set_prefs(db, user: User, app_font=None, note_font=None, accent=None, dark=None, bg_light=None,
              bg_dark=None) -> dict:
    for val, table, what in ((app_font, DS.APP_FONTS, "app font"), (note_font, DS.NOTE_FONTS, "notes font"),
                             (accent, DS.ACCENTS, "theme colour"), (bg_light, DS.BG_LIGHT, "background"),
                             (bg_dark, DS.BG_DARK, "background")):
        if val is not None and val not in table:
            raise Invalid(f"Unknown {what}: {val}")
    cur = get_prefs(db, user)
    p = db.get(UserPrefs, user.id) or UserPrefs(user_id=user.id, **{k: cur[k] for k in DS.DEFAULTS})
    p.app_font = app_font or p.app_font
    p.note_font = note_font or p.note_font
    p.accent = accent or p.accent
    p.bg_light = bg_light or p.bg_light
    p.bg_dark = bg_dark or p.bg_dark
    if dark is not None:
        p.dark = bool(dark)
    p.updated_at = now()
    db.merge(p); db.commit()
    return get_prefs(db, user)


def reset_prefs(db, user: User) -> dict:
    """Back to the default fonts and colour. Light/dark is kept - it has its own switch."""
    dark = get_prefs(db, user)["dark"]
    db.query(UserPrefs).filter(UserPrefs.user_id == user.id).delete(); db.commit()
    return set_prefs(db, user, dark=dark) if dark else get_prefs(db, user)


def _member(db, user, class_id):
    m = db.scalar(select(Membership).where(Membership.class_id == class_id, Membership.user_id == user.id))
    if not m or m.status not in ("active", "removed"):
        raise NotFound("You're not in this class.")


def get_page_style(db, user: User, class_id: int) -> str:
    cp = db.get(ClassPrefs, (user.id, class_id))
    return cp.page_style if cp and cp.page_style in DS.PAGE_STYLES else DS.DEFAULT_PAGE_STYLE


def set_page_style(db, user: User, class_id: int, style: str) -> str:
    if style not in DS.PAGE_STYLES:
        raise Invalid(f"Unknown page style: {style}")
    _member(db, user, class_id)
    cp = db.get(ClassPrefs, (user.id, class_id)) or ClassPrefs(user_id=user.id, class_id=class_id)
    cp.page_style = style
    db.merge(cp); db.commit()
    return style
