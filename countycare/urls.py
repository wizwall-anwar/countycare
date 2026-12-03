from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    # One login page for everyone: send the admin's own login to ours (keeps ?next=).
    path(
        'admin/login/',
        login_not_required(RedirectView.as_view(pattern_name='login', query_string=True)),
    ),
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
]
