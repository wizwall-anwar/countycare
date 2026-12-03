"""Stashes the current request's user and IP in thread-local storage so the
audit signals (which have no request context) can record actor and ip."""

import threading

_state = threading.local()


def get_actor():
    return getattr(_state, 'actor', None)


def get_ip():
    return getattr(_state, 'ip', None)


class AuditContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        _state.actor = user if (user is not None and user.is_authenticated) else None
        _state.ip = self._client_ip(request)
        try:
            return self.get_response(request)
        finally:
            _state.actor = None
            _state.ip = None

    @staticmethod
    def _client_ip(request):
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if forwarded:
            return forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR')
