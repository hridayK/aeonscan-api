from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from warehouse.models import Location, Pallet, User
from warehouse.reservations import clear_all, get as get_reservation, reserve
from warehouse.services import generate_pallet_number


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
        cls.admin = User.objects.create_user(
            username="admin", password="pw", role=User.Role.ADMIN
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


class CoreBehaviourTests(TestCase):
    """Regressions for validation, number generation and derived capacity."""

    @classmethod
    def setUpTestData(cls):
        cls.tech = User.objects.create_user(
            username="tech", password="pw", role=User.Role.TECHNICIAN
        )
        cls.auditor = User.objects.create_user(
            username="auditor", password="pw", role=User.Role.AUDITOR
        )
        cls.admin = User.objects.create_user(
            username="admin", password="pw", role=User.Role.ADMIN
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
        self.client.force_authenticate(user=self.tech)

    def _payload(self, **overrides):
        payload = {
            "pallet_number": "PN-1",
            "barcode": "BAR-1",
            "item_name": "Widget",
            "quantity": 1,
            "destination_grid_id": "B2",
        }
        payload.update(overrides)
        return payload

    def test_custom_number_with_same_suffix_does_not_break_generation(self):
        suffix = timezone.localdate().strftime("%Y-%m-%d")
        Pallet.objects.create(
            pallet_number=f"CUSTOM-{suffix}",
            barcode="BAR-CUSTOM",
            item_name="Widget",
            quantity=1,
            location=Location.objects.get(grid_id="C2"),
        )
        self.assertEqual(generate_pallet_number(), f"A-0001-{suffix}")

    def test_pallet_number_and_barcode_are_normalized(self):
        response = self.client.post(
            "/api/pallets/load/",
            self._payload(pallet_number="  PN-1  ", barcode="  BAR-1  "),
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["pallet_number"], "PN-1")
        self.assertEqual(Pallet.objects.get().barcode, "BAR-1")

    def test_invalid_destination_is_rejected_by_serializer(self):
        response = self.client.post(
            "/api/pallets/load/", self._payload(destination_grid_id="Z9")
        )
        self.assertEqual(response.status_code, 400)

    def test_capacity_comes_from_location_rows(self):
        Location.objects.filter(grid_id__in=["E4", "E5"]).delete()
        self.client.force_authenticate(user=self.auditor)
        response = self.client.get("/api/stats/")
        self.assertEqual(response.data["capacity"], 22)

    def test_admin_patch_validates_password(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/users/{self.tech.id}/", {"password": "x"}
        )
        self.assertEqual(response.status_code, 400)
