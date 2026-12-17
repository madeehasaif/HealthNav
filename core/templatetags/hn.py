from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

ICONS = {
    "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
    "hospital": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M12 7.5v6M9 10.5h6"/><path d="M9.5 21v-4h5v4"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.5"/><path d="M17 14c2.8 0 4.5 2.2 4.5 5"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    "scale": '<path d="M12 3v18M7 21h10M5 7h14"/><path d="M5 7l-3 7a3.5 3.5 0 006 0L5 7zM19 7l-3 7a3.5 3.5 0 006 0l-3-7z"/>',
    "flask": '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 001.3 2.2h12.4a1.5 1.5 0 001.3-2.2L14 9V3"/><path d="M7.5 15h9"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    "logout": '<path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 012-2h2a2 2 0 012 2v2M3 13h18"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    "stethoscope": '<path d="M6 3v6a4 4 0 008 0V3"/><path d="M5 3h2M13 3h2"/><path d="M10 13v2a5 5 0 0010 0v-2"/><circle cx="20" cy="11" r="2"/>',
    "file": '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8l-5-5z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "link": '<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/>',
    "star": '<path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4 6.1 20.5l1.2-6.5L2.5 9.4l6.6-.9L12 2.5z"/>',
    "pin": '<path d="M12 21s7-6.2 7-11.5A7 7 0 005 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "phone": '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
    "check": '<path d="M4 12.5l5 5L20 6.5"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"/><path d="M8.5 12l2.5 2.5L16 9.5"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    "flag": '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
    "chart": '<path d="M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-8"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "activity": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "headset": '<path d="M4 14v-2a8 8 0 0116 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
    "bell": '<path d="M6 16v-5a6 6 0 0112 0v5l2 2H4l2-2z"/><path d="M10 21h4"/>',
    "chevron": '<path d="M6 9l6 6 6-6"/>',
}
FILLED = {"star"}


@register.simple_tag
def icon(name, size=18, cls=""):
    inner = ICONS.get(name, "")
    if name in FILLED:
        attrs = 'fill="currentColor" stroke="none"'
    else:
        attrs = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
    return format_html(
        '<svg class="ic {}" width="{}" height="{}" viewBox="0 0 24 24" {} aria-hidden="true">{}</svg>',
        cls, size, size, mark_safe(attrs), mark_safe(inner),
    )


@register.simple_tag
def logo(size=34):
    """HealthNav logo: a heart with a medical cross."""
    return mark_safe(
        f'<svg class="logo-mark" width="{size}" height="{size}" viewBox="0 0 40 40" aria-hidden="true">'
        '<defs><linearGradient id="hnG" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2f7cf6"/>'
        '<stop offset="1" stop-color="#143d9c"/></linearGradient></defs>'
        '<path d="M20 36C9 28.5 3.5 22.5 3.5 14.6 3.5 9.4 7.5 5.5 12.4 5.5c3 0 5.8 1.5 7.6 4 1.8-2.5 4.6-4 7.6-4 4.9 0 8.9 3.9 8.9 9.1C36.5 22.5 31 28.5 20 36z" fill="url(#hnG)"/>'
        '<path d="M17.4 12.5h5.2v4.9h4.9v5.2h-4.9v4.9h-5.2v-4.9h-4.9v-5.2h4.9z" fill="#fff"/></svg>'
    )


@register.simple_tag
def stars(rating, size=15):
    """Five stars, filled according to `rating` (None = no ratings yet)."""
    value = round(float(rating or 0))
    out = []
    for i in range(1, 6):
        cls = "star on" if i <= value else "star off"
        out.append(str(icon("star", size, cls)))
    return mark_safe('<span class="stars" aria-label="%s out of 5">%s</span>' % (rating or 0, "".join(out)))


@register.filter
def inr(value):
    try:
        return mark_safe("&#8377;{:,.0f}".format(float(value)))
    except (TypeError, ValueError):
        return "—"


@register.filter
def rating1(value):
    try:
        return "{:.1f}".format(float(value))
    except (TypeError, ValueError):
        return "New"


@register.filter
def pill(status):
    return {"APPROVED": "green", "ACTIVE": "green", "PENDING": "orange", "REJECTED": "red"}.get(str(status).upper(), "blue")


@register.filter
def initials(name):
    parts = [p for p in str(name).replace("Dr.", "").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "U"


@register.filter
def is_wide(field):
    return field.field.widget.__class__.__name__ in ("Textarea", "MultipleFileInput")


@register.filter
def hospital_image(pk):
    return "img/hospital-%s.svg" % "abc"[int(pk) % 3]


@register.filter
def percent(value, total):
    try:
        return round(float(value) * 100 / float(total)) if float(total) else 0
    except (TypeError, ValueError):
        return 0
