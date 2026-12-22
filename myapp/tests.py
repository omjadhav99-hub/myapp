from datetime import date, time
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from .models import Booking, ProviderProfile


class MultiServiceProviderTests(TestCase):

    def test_provider_register_page_renders_service_checkboxes(self):
        response = self.client.get(reverse("provider_register"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="services"')
        for value, _ in Booking.SERVICE_CHOICES:
            self.assertContains(response, f'value="{escape(value)}"')

    def test_provider_can_register_with_multiple_services(self):
        response = self.client.post(
            reverse("provider_register"),
            {
                "first_name": "Ramesh",
                "last_name": "Sharma",
                "username": "ramesh_multi",
                "email": "ramesh_multi@example.com",
                "phone": "9876543210",
                "services": ["Plumbing", "Electrical", "AC Repair"],
                "address": "123 MG Road, Pune",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "pages/registration_success.html")

        provider = ProviderProfile.objects.get(user__username="ramesh_multi")
        self.assertEqual(provider.service, "Plumbing, Electrical, AC Repair")
        self.assertEqual(
            provider.get_services_list(),
            ["Plumbing", "Electrical", "AC Repair"],
        )
        self.assertEqual(
            provider.get_service_display(),
            "Plumbing, Electrical, AC Repair",
        )
        self.assertTrue(provider.offers_service("Plumbing"))
        self.assertTrue(provider.offers_service("AC Repair"))
        self.assertFalse(provider.offers_service("Painting"))

    def test_provider_register_requires_at_least_one_service(self):
        response = self.client.post(
            reverse("provider_register"),
            {
                "first_name": "Ramesh",
                "last_name": "Sharma",
                "username": "ramesh_none",
                "email": "ramesh_none@example.com",
                "phone": "9876543210",
                "address": "123 MG Road, Pune",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ProviderProfile.objects.filter(user__username="ramesh_none").exists()
        )
        self.assertContains(
            response,
            "Please fill in all required fields and select at least one service.",
        )

    def test_provider_register_rejects_invalid_service(self):
        response = self.client.post(
            reverse("provider_register"),
            {
                "first_name": "Ramesh",
                "last_name": "Sharma",
                "username": "ramesh_bad",
                "email": "ramesh_bad@example.com",
                "phone": "9876543210",
                "services": ["Plumbing", "InvalidService"],
                "address": "123 MG Road, Pune",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ProviderProfile.objects.filter(user__username="ramesh_bad").exists()
        )
        self.assertContains(response, "Please select valid services.")

    def test_admin_can_assign_multi_service_provider_for_matching_service(self):
        admin_user = User.objects.create_user(
            username="admin_test",
            email="admin@example.com",
            password="AdminPass123",
            is_staff=True,
        )
        customer = User.objects.create_user(
            username="cust_test",
            email="cust@example.com",
            password="CustPass123",
        )
        provider_user = User.objects.create_user(
            username="prov_multi",
            email="prov@example.com",
            password="ProvPass123",
        )
        provider = ProviderProfile.objects.create(
            user=provider_user,
            phone="9876543210",
            service="Plumbing, Electrical",
            address="Pune",
            approval_status="approved",
        )
        electrical_booking = Booking.objects.create(
            user=customer,
            service="Electrical",
            price=249,
            customer_name="Cust Test",
            phone="9876543210",
            address="Pune",
            booking_date=date(2026, 12, 20),
            booking_time=time(10, 0),
        )
        painting_booking = Booking.objects.create(
            user=customer,
            service="Painting",
            price=999,
            customer_name="Cust Test",
            phone="9876543210",
            address="Pune",
            booking_date=date(2026, 12, 21),
            booking_time=time(11, 0),
        )

        self.client.force_login(admin_user)

        # Matching service succeeds
        resp_ok = self.client.post(
            reverse("assign_booking", args=[electrical_booking.id]),
            {"provider_id": provider.id},
        )
        self.assertRedirects(resp_ok, reverse("admin_dashboard"))
        electrical_booking.refresh_from_db()
        self.assertEqual(electrical_booking.assigned_provider, provider)

        # Non-matching service is rejected
        resp_fail = self.client.post(
            reverse("assign_booking", args=[painting_booking.id]),
            {"provider_id": provider.id},
        )
        self.assertRedirects(resp_fail, reverse("admin_dashboard"))
        painting_booking.refresh_from_db()
        self.assertIsNone(painting_booking.assigned_provider)

        # Admin dashboard renders cleanly
        dash_resp = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, "Plumbing, Electrical")


class MultiServiceBookingAndNewServicesTests(TestCase):

    def setUp(self):
        self.customer = User.objects.create_user(
            username="cust_book",
            email="cust_book@example.com",
            password="CustPass123",
        )

    def test_new_services_appear_on_services_and_booking_pages(self):
        services_resp = self.client.get(reverse("services_list"))
        self.assertEqual(services_resp.status_code, 200)
        self.assertContains(services_resp, "Gardening")
        self.assertContains(services_resp, "CCTV &amp; Security")
        self.assertContains(services_resp, "Water Purifier Service")
        self.assertContains(services_resp, "Home Drainage")

        self.client.force_login(self.customer)
        book_resp = self.client.get(reverse("book_service") + "?service=Gardening")
        self.assertEqual(book_resp.status_code, 200)
        self.assertContains(book_resp, 'name="services"')
        self.assertContains(book_resp, "Water Purifier Service")
        self.assertContains(book_resp, "Home Drainage")
        self.assertEqual(book_resp.context["selected_services"], ["Gardening"])

    def test_customer_can_book_multiple_services_at_once(self):
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("book_service"),
            {
                "services": ["Plumbing", "Gardening", "Water Purifier Service"],
                "customer_name": "Amit Patel",
                "phone": "9876543210",
                "email": "amit@example.com",
                "address": "42 Park Street, Pune",
                "description": "Pipe leak and RO filter check",
                "booking_date": "2026-12-25",
                "booking_time": "10:30",
            },
        )
        booking = Booking.objects.get(user=self.customer)
        self.assertRedirects(
            resp,
            reverse("dummy_payment", args=[booking.id]),
        )
        self.assertEqual(
            booking.service,
            "Plumbing, Gardening, Water Purifier Service",
        )
        # 500 + 600 + 500 = 1600
        self.assertEqual(booking.price, 1600)
        self.assertEqual(
            booking.get_services_list(),
            ["Plumbing", "Gardening", "Water Purifier Service"],
        )

        # Complete dummy UPI payment
        pay_resp = self.client.post(
            reverse("dummy_payment", args=[booking.id]),
            {"upi_id": "amit@upi"},
        )
        self.assertRedirects(pay_resp, reverse("my_bookings"))
        booking.refresh_from_db()
        self.assertEqual(booking.payment_status, "paid")

        # Another booking at same slot with overlapping service is blocked
        conflict_resp = self.client.post(
            reverse("book_service"),
            {
                "services": ["Electrical", "Gardening"],
                "customer_name": "Amit Patel",
                "phone": "9876543210",
                "email": "amit@example.com",
                "address": "42 Park Street, Pune",
                "description": "Switch check and garden trim",
                "booking_date": "2026-12-25",
                "booking_time": "10:30",
            },
        )
        self.assertEqual(conflict_resp.status_code, 200)
        self.assertContains(
            conflict_resp,
            "This time slot is already booked for: Gardening.",
        )

    def test_admin_filter_and_assign_work_for_multi_service_booking(self):
        admin_user = User.objects.create_user(
            username="admin_multi",
            email="admin_multi@example.com",
            password="AdminPass123",
            is_staff=True,
        )
        provider_user = User.objects.create_user(
            username="cctv_prov",
            email="cctv@example.com",
            password="ProvPass123",
        )
        provider = ProviderProfile.objects.create(
            user=provider_user,
            phone="9876543210",
            service="CCTV & Security, Electrical",
            address="Pune",
            approval_status="approved",
        )
        booking = Booking.objects.create(
            user=self.customer,
            service="Plumbing, CCTV & Security",
            price=898,
            customer_name="Amit Patel",
            phone="9876543210",
            address="Pune",
            booking_date=date(2026, 12, 26),
            booking_time=time(14, 0),
        )

        self.client.force_login(admin_user)
        filtered = self.client.get(
            reverse("admin_dashboard") + "?service=CCTV+%26+Security"
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.context["filtered_booking_count"], 1)

        assign_resp = self.client.post(
            reverse("assign_booking", args=[booking.id]),
            {"provider_id": provider.id},
        )
        self.assertRedirects(assign_resp, reverse("admin_dashboard"))
        booking.refresh_from_db()
        self.assertEqual(booking.assigned_provider, provider)

    def test_requirement_description_adjusts_price_for_less_and_more_work(self):
        self.client.force_login(self.customer)

        book_page = self.client.get(reverse("book_service"))
        self.assertNotContains(book_page, 'name="property_size"')

        # Missing requirement description is rejected
        missing_resp = self.client.post(
            reverse("book_service"),
            {
                "services": ["Home Cleaning"],
                "customer_name": "Amit Patel",
                "phone": "9876543210",
                "email": "amit@example.com",
                "address": "42 Park Street, Pune",
                "description": "",
                "booking_date": "2026-12-27",
                "booking_time": "10:00",
            },
        )
        self.assertEqual(missing_resp.status_code, 200)
        self.assertContains(
            missing_resp,
            "Please write your requirement / work details so the price can be decided.",
        )

        # Less work lowers price (400 -> 300)
        self.client.post(
            reverse("book_service"),
            {
                "services": ["Home Cleaning"],
                "customer_name": "Amit Patel",
                "phone": "9876543210",
                "email": "amit@example.com",
                "address": "42 Park Street, Pune",
                "description": "Minor kitchen sink cleaning only",
                "booking_date": "2026-12-27",
                "booking_time": "11:00",
            },
        )
        less_booking = Booking.objects.order_by("-id").first()
        self.assertEqual(less_booking.work_scope, "less")
        self.assertEqual(less_booking.price, 300)

        # Heavy / more work increases price (400 -> 600)
        self.client.post(
            reverse("book_service"),
            {
                "services": ["Home Cleaning"],
                "customer_name": "Amit Patel",
                "phone": "9876543210",
                "email": "amit@example.com",
                "address": "42 Park Street, Pune",
                "description": "Full house deep cleaning, all rooms, kitchen and 2 bathrooms",
                "booking_date": "2026-12-28",
                "booking_time": "12:00",
            },
        )
        heavy_booking = Booking.objects.order_by("-id").first()
        self.assertEqual(heavy_booking.work_scope, "heavy")
        self.assertEqual(heavy_booking.price, 600)
