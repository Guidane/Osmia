def osmia(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    from .models import Notification
    from .groups import groups, here
    group, app = here(request.path)   # the left navbar: the apps of the group this page is in
    out = {'unread_notifications': Notification.objects.filter(user=user, read=False).count(), 'app_groups': groups(),
           'nav_group': group, 'nav_app': app}
    if user.is_superuser:
        from .models import Report
        out['open_reports'] = Report.objects.filter(done=False).count()
    return out
