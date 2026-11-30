from django.test import TestCase
from rest_framework.test import APIClient

from warehouse.models import Location, User
from warehouse.reservations import clear_all, get as get_reservation, reserve


class ReservationTests(TestCase):
    """Grid reservations are exclusive, expiring, and consumed by operations."""

    @classmethod
    def setUpTestData(cls):
        cls.tech_a = User.objects.create_user(
            username="tech_a", password="pw", role=User.Role.TECHNICIAN
        )
        cls.tech_b = User.objects.create_user(
            username="tech_b", password="pw", role=User.Role.TECHNICIAN
        )
        cls.auditor = User.objects.create_user(
            username="auditor", password="pw", role=User.Role.AUDITOR
        )
        for row in range(1, 6):
            for col in "ABCDE":
                grid_id = f"{col}{row}"
                Location.objects.get_or_create(
                    grid_id=grid_id,
                    defaults={
                        "row": row,
                        "col": col,
                        "is_transfer_point": grid_id == "A1",
                    },
                )

    def setUp(self):
        clear_all()
        self.client = APIClient()

    def _reserve(self, user, grid_id="B2"):
        self.client.force_authenticate(user=user)
        return self.client.post(f"/api/locations/{grid_id}/reserve/")

    def _load(self, user, grid_id="B2"):
        self.client.force_authenticate(user=user)
        return self.client.post(
            "/api/pallets/load/",
            {
                "barcode": f"BAR-{grid_id}",
                "item_name": "Widget",
                "quantity": 1,
                "destination_grid_id": grid_id,
            },
        )

    def test_reserve_is_exclusive_to_one_user(self):
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        conflict = self._reserve(self.tech_b)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["reserved_by"], "tech_a")
        self.assertGreater(conflict.data["expires_in"], 0)

    def test_same_user_can_refresh_a_reservation(self):
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        self.assertEqual(get_reservation("B2").username, "tech_a")

    def test_reservation_expires_after_ttl(self):
        reserve("B2", self.tech_a, ttl=0)
        self.assertIsNone(get_reservation("B2"))

    def test_release_only_affects_the_owner(self):
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        self.client.force_authenticate(user=self.tech_b)
        self.assertEqual(
            self.client.post("/api/locations/B2/release/").status_code, 200
        )
        self.assertEqual(get_reservation("B2").username, "tech_a")
        self.client.force_authenticate(user=self.tech_a)
        self.client.post("/api/locations/B2/release/")
        self.assertIsNone(get_reservation("B2"))

    def test_load_is_blocked_for_other_user_and_consumes_lease(self):
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        conflict = self._load(self.tech_b)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["reserved_by"], "tech_a")
        self.assertEqual(self._load(self.tech_a).status_code, 201)
        self.assertIsNone(get_reservation("B2"))

    def test_locations_expose_reservation_state(self):
        self.assertEqual(self._reserve(self.tech_a).status_code, 200)
        self.client.force_authenticate(user=self.auditor)
        locations = self.client.get("/api/locations/").data
        cell = next(row for row in locations if row["grid_id"] == "B2")
        self.assertEqual(cell["reserved_by"], "tech_a")
        self.assertIsNotNone(cell["reserved_until"])

    def test_auditor_cannot_reserve(self):
        self.assertEqual(self._reserve(self.auditor).status_code, 403)

    def test_transfer_point_cannot_be_reserved(self):
        self.assertEqual(self._reserve(self.tech_a, "A1").status_code, 400)
