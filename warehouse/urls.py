from django.urls import path

from warehouse.views import (
    CookieTokenRefreshView,
    LoadPalletView,
    LocationListView,
    LoginView,
    LogoutView,
    UserAccessView,
    PalletEventListView,
    ReleaseLocationView,
    ReserveLocationView,
    ShuttleStatusView,
    StatsView,
    UnloadPalletView,
    UserDeactivateView,
    UserDetailView,
    UserListView,
)

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", CookieTokenRefreshView.as_view(), name="refresh"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/access/", UserAccessView.as_view(), name="user-access"),
    path(
        "locations/<str:grid_id>/reserve/",
        ReserveLocationView.as_view(),
        name="reserve-location",
    ),
    path(
        "locations/<str:grid_id>/release/",
        ReleaseLocationView.as_view(),
        name="release-location",
    ),
    path("locations/", LocationListView.as_view(), name="locations"),
    path("pallets/load/", LoadPalletView.as_view(), name="load"),
    path("pallets/unload/", UnloadPalletView.as_view(), name="unload"),
    path("shuttle/", ShuttleStatusView.as_view(), name="shuttle"),
    path("stats/", StatsView.as_view(), name="stats"),
    path("events/", PalletEventListView.as_view(), name="events"),
    path("users/", UserListView.as_view(), name="users"),
    path("users/<int:pk>/", UserDetailView.as_view(), name="user-detail"),
    path(
        "users/<int:pk>/deactivate/",
        UserDeactivateView.as_view(),
        name="user-deactivate",
    ),
]
