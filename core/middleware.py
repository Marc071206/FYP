from django.utils import timezone


class UserTimezoneMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        timezone.activate("Asia/Kuala_Lumpur")
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
