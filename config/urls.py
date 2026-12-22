from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    # AllService application URLs
    path("", include("myapp.urls")),

    # Django Admin
    path("admin/", admin.site.urls),
]