from django.conf import settings


class BrowserPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response['Permissions-Policy'] = getattr(settings, 'PERMISSIONS_POLICY', 'camera=(), microphone=(), geolocation=()')
        return response
