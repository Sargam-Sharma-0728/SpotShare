def navigation(request):
    is_owner = False
    if request.user.is_authenticated:
        try:
            is_owner = request.user.profile.role == 'owner'
        except Exception:
            is_owner = False
    return {'is_owner': is_owner}
