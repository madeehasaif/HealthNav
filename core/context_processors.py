def layout(request):
    """Pick the page layout: dashboard layout (with sidebar) for ready accounts, public layout otherwise."""
    user = request.user
    ctx = {"layout_base": "base.html", "sidebar_template": None, "unread_count": 0}
    if user.is_authenticated and user.dashboard_ready:
        ctx["layout_base"] = "dashboard_base.html"
        ctx["sidebar_template"] = f"sidebars/{user.role.lower()}.html"
        ctx["unread_count"] = user.unread_notifications
    return ctx
