def osmia(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    from .models import Notification
    out = {'unread_notifications': Notification.objects.filter(user=user, read=False).count()}
    if user.is_superuser:
        from .models import Report
        out['open_reports'] = Report.objects.filter(done=False).count()
    return out
