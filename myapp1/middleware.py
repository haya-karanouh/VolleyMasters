from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse


class ActiveUserRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and not request.user.is_active:
            logout(request)
            if request.path != reverse('login'):
                return redirect('login')

        return self.get_response(request)
