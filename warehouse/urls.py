from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from warehouse.views import (
    LoadPalletView,
    LocationListView,
    LoginView,
    PalletEventListView,
    ShuttleStatusView,
    StatsView,
    UnloadPalletView,
)

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("locations/", LocationListView.as_view(), name="locations"),
    path("pallets/load/", LoadPalletView.as_view(), name="load"),
    path("pallets/unload/", UnloadPalletView.as_view(), name="unload"),
    path("shuttle/", ShuttleStatusView.as_view(), name="shuttle"),
    path("stats/", StatsView.as_view(), name="stats"),
    path("events/", PalletEventListView.as_view(), name="events"),
]
