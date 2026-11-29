from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from warehouse.views import LocationListView, LoginView

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("locations/", LocationListView.as_view(), name="locations"),
]
