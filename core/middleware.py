"""Stashes the current request's user and IP in thread-local storage so the
audit signals (which have no request context) can record actor and ip."""

import logging
import threading
from contextlib import contextmanager

from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext

_state = threading.local()
query_logger = logging.getLogger('core.querycount')


class QueryCountMiddleware:
    """Dev only: logs how many SQL queries each request ran, to spot N+1s."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.DEBUG:
            return self.get_response(request)
        with CaptureQueriesContext(connection) as queries:
            response = self.get_response(request)
        query_logger.info('%s %s -> %d queries', request.method, request.path, len(queries))
        return response


def get_actor():
    return getattr(_state, 'actor', None)


def get_ip():
    return getattr(_state, 'ip', None)


@contextmanager
def acting_as(user):
    """Attribute audit rows written inside the block to `user` (for management commands)."""
    previous = getattr(_state, 'actor', None)
    _state.actor = user
    try:
        yield
    finally:
        _state.actor = previous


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
