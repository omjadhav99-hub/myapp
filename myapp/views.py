from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models import Q, Count, Avg, Sum
from django.db.models.functions import TruncMonth
from django.core.paginator import Paginator
from collections import Counter
from datetime import datetime
from django.db.models import Avg

import re
import uuid

from .models import (
    Booking,
    ContactMessage,
    ProviderProfile,
    CustomerProfile,
    Complaint,
    Review,
)


SERVICE_PRICES = {
    "Home Cleaning": 400,
    "Plumbing": 500,
    "Electrical": 450,
    "AC Repair": 600,
    "Painting": 2500,
    "Carpentry": 500,
    "Appliance Repair": 550,
    "Pest Control": 800,
    "Gardening": 600,
    "CCTV & Security": 900,
    "Water Purifier Service": 500,
    "Home Drainage": 600,
}

WORK_PRICING_CONFIG = {
    "less_keywords": [
        "minor", "small", "tiny", "little", "quick", "basic", "light",
        "simple", "single", "only", "chota", "chhota", "thoda", "kam",
        "sirf", "ek", "one", "touch up", "touch-up",
    ],
    "more_keywords": [
        "full", "complete", "entire", "all", "deep", "heavy", "major",
        "multiple", "many", "extra", "urgent", "emergency", "installation",
        "install", "rewiring", "renovation", "waterproofing", "refill",
        "unclog", "replacement", "replace", "jyada", "zyada", "pura",
        "poora", "sab", "bahut", "bada", "badi", "everything", "whole",
    ],
    "multipliers": {
        "less": 0.75,
        "standard": 1.0,
        "heavy": 1.5,
    },
    "labels": {
        "less": "Less Work (-25%)",
        "standard": "Standard Work",
        "heavy": "More / Heavy Work (+50%)",
    },
}


def analyze_work_requirement(description):
    """Classify customer requirement into 'less', 'standard', or 'heavy'."""
    text = (description or "").strip().lower()
    if not text:
        return "standard"

    less_hits = sum(
        1 for kw in WORK_PRICING_CONFIG["less_keywords"]
        if re.search(r"\b" + re.escape(kw) + r"\b", text)
    )
    more_hits = sum(
        1 for kw in WORK_PRICING_CONFIG["more_keywords"]
        if re.search(r"\b" + re.escape(kw) + r"\b", text)
    )

    score = (more_hits * 2) - (less_hits * 2)

    numbers = [int(n) for n in re.findall(r"\b\d+\b", text)]
    if any(num >= 3 for num in numbers):
        score += 2
    elif 1 in numbers and more_hits == 0 and len(text) < 60:
        score -= 1

    separator_count = len(
        re.findall(r",|\+|&|\band\b|\baur\b", text)
    )
    if separator_count >= 2:
        score += 2

    if len(text) >= 120:
        score += 2

    if score <= -2:
        return "less"
    if score >= 2:
        return "heavy"
    return "standard"


def calculate_booking_price(selected_services, description):
    """Calculate base price, work scope, and final rounded price."""
    base_price = sum(
        SERVICE_PRICES[svc]
        for svc in selected_services
    )
    work_scope = analyze_work_requirement(description)
    multiplier = WORK_PRICING_CONFIG["multipliers"][work_scope]
    raw_price = base_price * multiplier
    final_price = max(150, int((raw_price + 25) // 50) * 50)
    return work_scope, base_price, final_price


# ADMIN CHECK
def is_admin(user):
    return user.is_authenticated and user.is_staff


# GET APPROVED PROVIDER
def get_approved_provider(user):
    try:
        profile = user.provider_profile

        if profile.approval_status == "approved":
            return profile

    except ProviderProfile.DoesNotExist:
        return None

    return None


# FILL MISSING CUSTOMER DETAILS IN BOOKINGS
def fill_booking_customer_details(bookings):

    invalid_addresses = [
        "",
        "customer ka full address",
        "full address",
        "address",
        "not provided"
    ]

    for booking in bookings:

        profile = CustomerProfile.objects.filter(
            user_id=booking.user_id
        ).first()

        update_fields = []

        if not booking.phone and profile and profile.phone:
            booking.phone = profile.phone
            update_fields.append("phone")

        if not booking.email and booking.user.email:
            booking.email = booking.user.email
            update_fields.append("email")

        current_address = (booking.address or "").strip().lower()

        if (
            current_address in invalid_addresses
            and profile
            and profile.address
            and profile.address.strip().lower() not in invalid_addresses
        ):
            booking.address = profile.address.strip()
            update_fields.append("address")

        if (
            not booking.description
            and profile
            and profile.requirement
        ):
            booking.description = profile.requirement
            update_fields.append("description")

        if update_fields:
            booking.save(update_fields=update_fields)

    return bookings


# HOME PAGE
def home(request):
    return render(request, "pages/home.html")


def choose_account_type(request):
    return render(request, "pages/choose_account_type.html")


def login_choice(request):
    return render(request, "pages/login_choice.html")


def about(request):
    return render(request, "pages/about.html")


# SERVICES PAGE
def services_list(request):

    services = [
        {"name": "Plumbing", "icon": "🔧"},
        {"name": "Electrical", "icon": "⚡"},
        {"name": "Home Cleaning", "icon": "🧹"},
        {"name": "AC Repair", "icon": "❄️"},
        {"name": "Painting", "icon": "🎨"},
        {"name": "Carpentry", "icon": "🪚"},
        {"name": "Appliance Repair", "icon": "🛠️"},
        {"name": "Pest Control", "icon": "🐜"},
        {"name": "Gardening", "icon": "🌱"},
        {"name": "CCTV & Security", "icon": "📷"},
        {"name": "Water Purifier Service", "icon": "💧"},
        {"name": "Home Drainage", "icon": "🚰"},
    ]

    query = request.GET.get("q", "").strip()

    if query:
        services = [
            service for service in services
            if query.lower() in service["name"].lower()
        ]

    return render(
        request,
        "pages/services.html",
        {
            "services": services,
            "query": query
        }
    )


# CUSTOMER REGISTRATION
def register_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        requirement = request.POST.get("requirement", "").strip()

        password1 = request.POST.get("password1", "")
        password2 = request.POST.get("password2", "")

        if not all([
            first_name, username, email, phone,
            address, password1, password2
        ]):
            messages.error(request, "Please fill in all required fields.")

        elif not phone.isdigit() or len(phone) != 10:
            messages.error(request, "Enter a valid 10-digit phone number.")

        elif User.objects.filter(username=username).exists():
            messages.error(request, "This username is already registered.")

        elif User.objects.filter(email=email).exists():
            messages.error(request, "This email is already registered.")

        elif password1 != password2:
            messages.error(request, "Passwords do not match.")

        elif len(password1) < 8:
            messages.error(request, "Password must be at least 8 characters.")

        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password1,
                first_name=first_name,
                last_name=last_name,
            )

            CustomerProfile.objects.create(
                user=user,
                phone=phone,
                address=address,
                requirement=requirement
            )

            messages.success(
                request,
                "Registration successful! Please log in."
            )
            return redirect("login")

    return render(request, "pages/register.html")


# CUSTOMER LOGIN
def login_view(request):

    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            if ProviderProfile.objects.filter(user=user).exists():
                messages.error(
                    request,
                    "Please use the Service Provider Login."
                )
                return redirect("provider_login")

            login(request, user)
            messages.success(request, "Login successful!")

            next_url = request.GET.get("next")

            if (
                next_url
                and next_url.startswith("/")
                and not next_url.startswith("//")
            ):
                return redirect(next_url)

            if user.is_staff:
                return redirect("admin_dashboard")

            return redirect("dashboard")

        messages.error(
            request,
            "Invalid username or password."
        )

    return render(request, "pages/login.html")


# CUSTOMER LOGOUT
@login_required
def logout_view(request):

    if request.method == "POST":
        logout(request)
        messages.success(
            request,
            "You have been logged out."
        )

    return redirect("home")


# PROVIDER REGISTRATION
def provider_register(request):

    if request.user.is_authenticated:
        return redirect("home")

    selected_services = []

    if request.method == "POST":

        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        selected_services = [
            s.strip() for s in request.POST.getlist("services") if s.strip()
        ]
        if not selected_services:
            single_service = request.POST.get("service", "").strip()
            if single_service:
                selected_services = [single_service]
        selected_services = list(dict.fromkeys(selected_services))
        address = request.POST.get("address", "").strip()
        requirement = request.POST.get("requirement", "").strip()
        password1 = request.POST.get("password1", "")
        password2 = request.POST.get("password2", "")

        valid_services = dict(Booking.SERVICE_CHOICES)

        if not all([
            first_name, username, email, phone,
            address, password1, password2
        ]) or not selected_services:
            messages.error(
                request,
                "Please fill in all required fields and select at least one service."
            )

        elif not phone.isdigit() or len(phone) != 10:
            messages.error(
                request,
                "Enter a valid 10-digit phone number."
            )

        elif User.objects.filter(username=username).exists():
            messages.error(
                request,
                "Username is already registered."
            )

        elif User.objects.filter(email=email).exists():
            messages.error(
                request,
                "Email is already registered."
            )

        elif not all(item in valid_services for item in selected_services):
            messages.error(
                request,
                "Please select valid services."
            )

        elif password1 != password2:
            messages.error(
                request,
                "Passwords do not match."
            )

        elif len(password1) < 8:
            messages.error(
                request,
                "Password must be at least 8 characters."
            )

        else:

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password1,
                first_name=first_name,
                last_name=last_name
            )

            ProviderProfile.objects.create(
                user=user,
                phone=phone,
                service=", ".join(selected_services),
                address=address,
                requirement=requirement,
                approval_status="pending"
            )

            return render(
                request,
                "pages/registration_success.html",
                {
                    "account_type": "Service Provider",
                    "login_url": "provider_login",
                    "success_message": "Your registration has been submitted successfully!",
                    "success_note": "Your account is waiting for admin approval. You can log in after approval."
                }
            )

    return render(
        request,
        "pages/provider_register.html",
        {
            "service_choices": Booking.SERVICE_CHOICES,
            "selected_services": selected_services,
        }
    )


# PROVIDER LOGIN
def provider_login(request):

    if request.user.is_authenticated:

        profile = get_approved_provider(request.user)

        if profile:
            return redirect("provider_dashboard")

        return redirect("home")

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is None:

            messages.error(
                request,
                "Invalid username or password."
            )

        else:

            try:
                profile = user.provider_profile

            except ProviderProfile.DoesNotExist:
                profile = None

            if profile is None:

                messages.error(
                    request,
                    "Provider account not found. Please register first."
                )

            elif profile.approval_status == "pending":

                messages.warning(
                    request,
                    "Your account is waiting for admin approval."
                )

            elif profile.approval_status == "rejected":

                messages.error(
                    request,
                    "Your provider registration was not approved."
                )

            elif not user.is_active:

                messages.error(
                    request,
                    "Your account is inactive. Contact the administrator."
                )

            else:

                login(request, user)

                messages.success(
                    request,
                    "Provider login successful!"
                )

                return redirect("provider_dashboard")

    return render(
        request,
        "pages/provider_login.html"
    )

# PROVIDER DASHBOARD
@login_required
def provider_dashboard(request):

    provider = get_approved_provider(request.user)

    if provider is None:
        messages.error(
            request,
            "You do not have an approved provider account."
        )
        return redirect("home")

    bookings = Booking.objects.filter(
        assigned_provider=provider
    ).select_related("user")

    bookings = fill_booking_customer_details(bookings)

    # PROVIDER RATINGS
    reviews = Review.objects.filter(
        booking__assigned_provider=provider
    )

    total_reviews = reviews.count()

    average_rating = reviews.aggregate(
        avg_rating=Avg("rating")
    )["avg_rating"] or 0

    rating_breakdown = {
        star: reviews.filter(rating=star).count()
        for star in range(5, 0, -1)
    }

    context = {
        "provider": provider,
        "bookings": bookings,
        "total_bookings": bookings.count(),
        "pending_bookings": bookings.filter(
            status="pending"
        ).count(),
        "confirmed_bookings": bookings.filter(
            status="confirmed"
        ).count(),
        "completed_bookings": bookings.filter(
            status="completed"
        ).count(),

        # RATING DATA
        "average_rating": round(average_rating, 1),
        "total_reviews": total_reviews,
        "rating_breakdown": rating_breakdown,

        # CUSTOMER REVIEWS
        "customer_reviews": reviews.select_related(
            "customer"
        ).order_by("-created_at"),
    }


    return render(
        request,
        "pages/provider_dashboard.html",
        context
    )


# PROVIDER UPDATES ASSIGNED BOOKING STATUS
@login_required
def provider_update_booking(request, booking_id):

    provider = get_approved_provider(request.user)

    if provider is None:
        messages.error(
            request,
            "Provider approval is required."
        )
        return redirect("home")

    if request.method == "POST":

        booking = get_object_or_404(
            Booking,
            id=booking_id,
            assigned_provider=provider
        )

        new_status = request.POST.get("status", "")

        allowed_statuses = ["confirmed", "completed"]

        if new_status in allowed_statuses:

            if (
                new_status == "completed"
                and booking.status != "confirmed"
            ):
                messages.error(
                    request,
                    "Only confirmed bookings can be marked completed."
                )

            else:

                booking.status = new_status

                booking.save(
                    update_fields=["status", "updated_at"]
                )

                messages.success(
                    request,
                    "Booking status updated successfully."
                )

        else:
            messages.error(
                request,
                "Invalid booking status."
            )

    return redirect("provider_dashboard")


# CUSTOMER BOOK A SERVICE
@login_required
def book_service(request):

    if request.user.is_staff:
        messages.error(
            request,
            "Admin accounts cannot book services. Please log in with a customer account."
        )
        return redirect("admin_dashboard")

    # Keep your existing book_service code below this point

    profile, created = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            "phone": "",
            "address": "",
            "requirement": "",
        }
    )

    selected_services = [
        s.strip() for s in request.GET.getlist("services") if s.strip()
    ]
    if not selected_services:
        single_get_service = request.GET.get("service", "").strip()
        if single_get_service:
            selected_services = [single_get_service]
    selected_services = [
        s for s in dict.fromkeys(selected_services) if s in SERVICE_PRICES
    ]

    if request.method == "POST":
        selected_services = [
            s.strip() for s in request.POST.getlist("services") if s.strip()
        ]
        if not selected_services:
            single_service = request.POST.get("service", "").strip()
            if single_service:
                selected_services = [single_service]
        selected_services = list(dict.fromkeys(selected_services))

        customer_name = request.POST.get("customer_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        email = request.POST.get("email", "").strip() or request.user.email
        address = request.POST.get("address", "").strip()
        description = request.POST.get("description", "").strip()
        booking_date = request.POST.get("booking_date", "").strip()
        booking_time = request.POST.get("booking_time", "").strip()

        if not selected_services or not all(
            item in SERVICE_PRICES for item in selected_services
        ):
            messages.error(request, "Please select at least one valid service.")

        elif not customer_name or not phone or not address:
            messages.error(request, "Name, phone and address are required.")

        elif not description:
            messages.error(
                request,
                "Please write your requirement / work details so the price can be decided."
            )

        elif not phone.isdigit() or len(phone) != 10:
            messages.error(request, "Please enter a valid 10-digit phone number.")

        elif not booking_date or not booking_time:
            messages.error(request, "Please select booking date and time.")

        else:
            try:
                booking_date_obj = datetime.strptime(
                    booking_date, "%Y-%m-%d"
                ).date()

                booking_time_obj = datetime.strptime(
                    booking_time, "%H:%M"
                ).time()

                if booking_date_obj < timezone.localdate():
                    messages.error(request, "Past date par booking nahi kar sakte.")

                else:
                    existing_paid_bookings = Booking.objects.filter(
                        booking_date=booking_date_obj,
                        booking_time=booking_time_obj,
                        status__in=["pending", "confirmed"],
                        payment_status="paid",
                    )

                    conflicting_services = [
                        svc for svc in selected_services
                        if any(
                            svc in existing.get_services_list()
                            for existing in existing_paid_bookings
                        )
                    ]

                    if conflicting_services:
                        messages.error(
                            request,
                            f"This time slot is already booked for: {', '.join(conflicting_services)}. Please select another time."
                        )

                    else:
                        work_scope, _, total_price = calculate_booking_price(
                            selected_services,
                            description,
                        )

                        profile.phone = phone
                        profile.address = address
                        profile.requirement = description
                        profile.save(
                            update_fields=["phone", "address", "requirement"]
                        )

                        booking = Booking.objects.create(
                            user=request.user,
                            service=", ".join(selected_services),
                            work_scope=work_scope,
                            price=total_price,
                            customer_name=customer_name,
                            phone=phone,
                            email=email,
                            address=address,
                            description=description,
                            booking_date=booking_date_obj,
                            booking_time=booking_time_obj,
                            payment_method="UPI",
                            payment_status="pending",
                            status="pending",
                        )

                        return redirect("dummy_payment", booking_id=booking.id)

            except ValueError:
                messages.error(request, "Invalid booking date or time.")

    service_items = [
        {
            "value": value,
            "label": label,
            "price": SERVICE_PRICES.get(value, 0),
        }
        for value, label in Booking.SERVICE_CHOICES
    ]

    context = {
        "selected_services": selected_services,
        "service_items": service_items,
        "service_choices": Booking.SERVICE_CHOICES,
        "service_prices": SERVICE_PRICES,
        "work_pricing_config": WORK_PRICING_CONFIG,
        "profile": profile,
        "customer_email": request.user.email,
        "customer_name": request.user.get_full_name(),
    }

    return render(request, "pages/book_service.html", context)


# DUMMY UPI PAYMENT
@login_required
def dummy_payment(request, booking_id):

    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user
    )

    if booking.payment_status == "paid":
        messages.info(
            request,
            "This booking is already paid."
        )
        return redirect("my_bookings")

    if request.method == "POST":

        upi_id = request.POST.get(
            "upi_id",
            ""
        ).strip()

        # DEMO PAYMENT ONLY
        # No bank is contacted.
        # No real money is transferred.

        if (
            not upi_id
            or "@" not in upi_id
            or " " in upi_id
        ):
            messages.error(
                request,
                "Please enter a valid demo UPI ID."
            )

            return render(
                request,
                "pages/dummy_payment.html",
                {
                    "booking": booking
                }
            )

        booking.payment_method = "UPI"
        booking.payment_status = "paid"

        booking.transaction_id = (
            "DEMO-" + uuid.uuid4().hex[:12].upper()
        )

        booking.save(
            update_fields=[
                "payment_method",
                "payment_status",
                "transaction_id",
                "updated_at"
            ]
        )

        messages.success(
            request,
            "Demo payment successful! No real money was transferred."
        )

        return redirect("my_bookings")

    return render(
        request,
        "pages/dummy_payment.html",
        {
            "booking": booking
        }
    )


# CUSTOMER DASHBOARD
@login_required
def dashboard(request):

    if request.user.is_staff:
        return redirect("admin_dashboard")

    if ProviderProfile.objects.filter(user=request.user).exists():
        return redirect("provider_dashboard")

    user_bookings = Booking.objects.filter(
        user=request.user
    ).select_related("user")

    user_bookings = fill_booking_customer_details(user_bookings)

    context = {
        "total_bookings": user_bookings.count(),
        "pending_bookings": user_bookings.filter(status="pending").count(),
        "confirmed_bookings": user_bookings.filter(status="confirmed").count(),
        "completed_bookings": user_bookings.filter(status="completed").count(),
        "recent_bookings": user_bookings[:5],
    }

    return render(
        request,
        "pages/dashboard.html",
        context
    )
# CUSTOMER MY BOOKINGS
@login_required
def my_bookings(request):

    bookings = Booking.objects.filter(
        user=request.user
    ).select_related(
        "user",
        "assigned_provider__user"
    )

    bookings = fill_booking_customer_details(bookings)

    context = {
        "bookings": bookings,
        "total_bookings": bookings.count(),
        "pending_bookings": bookings.filter(status="pending").count(),
        "completed_bookings": bookings.filter(status="completed").count(),
    }

    return render(
        request,
        "pages/my_bookings.html",
        context
    )


# CUSTOMER SUBMITS SERVICE REVIEW
@login_required
def submit_review(request, booking_id):

    if request.user.is_staff or ProviderProfile.objects.filter(
        user=request.user
    ).exists():
        messages.error(request, "Only customers can submit reviews.")
        return redirect("home")

    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user
    )

    if booking.status.lower() != "completed":
        messages.error(
            request,
            "You can review only completed bookings."
        )
        return redirect("my_bookings")

    if Review.objects.filter(booking=booking).exists():
        messages.info(
            request,
            "You have already reviewed this booking."
        )
        return redirect("my_bookings")

    if request.method == "POST":

        rating = request.POST.get("rating", "").strip()
        comment = request.POST.get("comment", "").strip()

        if rating not in ["1", "2", "3", "4", "5"]:
            messages.error(
                request,
                "Please select a valid star rating."
            )

        elif len(comment) > 1000:
            messages.error(
                request,
                "Review cannot exceed 1000 characters."
            )

        else:
            Review.objects.create(
                booking=booking,
                customer=request.user,
                rating=int(rating),
                comment=comment
            )

            messages.success(
                request,
                "Thank you! Your review has been submitted."
            )

            return redirect("my_bookings")

    return render(
        request,
        "pages/review_booking.html",
        {"booking": booking}
    )


# CUSTOMER PROFILE UPDATE
@login_required
def customer_profile(request):

    if request.user.is_staff or ProviderProfile.objects.filter(
        user=request.user
    ).exists():
        messages.error(request, "Customer profile is only available to customers.")
        return redirect("home")

    profile, created = CustomerProfile.objects.get_or_create(
        user=request.user
    )

    if request.method == "POST":

        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        requirement = request.POST.get("requirement", "").strip()

        if not all([email, phone, address]):
            messages.error(request, "Email, phone and address are required.")

        elif not phone.isdigit() or len(phone) != 10:
            messages.error(request, "Enter a valid 10-digit phone number.")

        elif User.objects.exclude(
            id=request.user.id
        ).filter(email__iexact=email).exists():
            messages.error(request, "This email is already registered.")

        else:
            user = request.user

            first_name = first_name or user.first_name
            last_name = last_name or user.last_name

            user.first_name = first_name
            user.last_name = last_name
            user.email = email
            user.save(update_fields=[
                "first_name",
                "last_name",
                "email"
            ])

            profile.phone = phone
            profile.address = address
            profile.requirement = requirement
            profile.save()

            # Update customer details in all existing bookings
            Booking.objects.filter(user=user).update(
                customer_name=f"{first_name} {last_name}".strip(),
                phone=phone,
                email=email,
                address=address
            )

            messages.success(request, "Your profile has been updated successfully!")
            return redirect("customer_profile")

    return render(
        request,
        "pages/customer_profile.html",
        {
            "profile": profile,
            "customer": request.user
        }
    )
# CUSTOMER SUBMITS COMPLAINT
@login_required
def submit_complaint(request, booking_id):

    if (
        request.user.is_staff
        or ProviderProfile.objects.filter(user=request.user).exists()
    ):
        messages.error(
            request,
            "Only customers can submit complaints."
        )
        return redirect("home")

    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user
    )

    if request.method != "POST":
        return redirect("my_bookings")

    if booking.status == "cancelled":
        messages.error(
            request,
            "You cannot submit a complaint for a cancelled booking."
        )
        return redirect("my_bookings")

    if booking.assigned_provider is None:
        messages.error(
            request,
            "No service provider has been assigned to this booking yet."
        )
        return redirect("my_bookings")

    subject = request.POST.get("subject", "").strip()
    description = request.POST.get("description", "").strip()

    if not subject or not description:
        messages.error(
            request,
            "Please fill in the complaint subject and description."
        )
        return redirect("my_bookings")

    Complaint.objects.create(
        booking=booking,
        customer=request.user,
        provider=booking.assigned_provider,
        subject=subject,
        description=description
    )

    messages.success(
        request,
        "Your complaint has been submitted successfully. Admin will review it."
    )

    return redirect("my_bookings")


# CONTACT PAGE
def contact(request):

    if request.method == "POST":

        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip()
        subject = request.POST.get("subject", "").strip()
        message = request.POST.get("message", "").strip()

        if not all([name, email, subject, message]):
            messages.error(
                request,
                "Please fill in all contact form fields."
            )

        else:

            ContactMessage.objects.create(
                name=name,
                email=email,
                subject=subject,
                message=message
            )

            messages.success(
                request,
                "Your message has been submitted successfully!"
            )

            return redirect("contact")

    return render(
        request,
        "pages/contact.html"
    )


@login_required
@user_passes_test(is_admin)
def admin_dashboard(request):

    service_takers = User.objects.filter(
        is_staff=False,
        is_superuser=False,
        provider_profile__isnull=True
    ).order_by("-date_joined")

    providers = ProviderProfile.objects.select_related(
        "user"
    ).order_by("-created_at")

    normal_accounts = User.objects.filter(
        is_staff=False,
        is_superuser=False
    )

    all_bookings = Booking.objects.all()

    active_bookings = all_bookings.exclude(
        status="cancelled"
    )

    # ==============================
    # BOOKING STATUS ANALYTICS
    # ==============================

    status_counts = dict(
        all_bookings.values("status")
        .annotate(total=Count("id"))
        .values_list("status", "total")
    )

    status_chart = [
        {
            "label": label,
            "count": status_counts.get(value, 0),
        }
        for value, label in Booking.STATUS_CHOICES
    ]

    # ==============================
    # POPULAR SERVICES
    # ==============================

    service_counter = Counter()
    for booking_item in active_bookings:
        for svc in booking_item.get_services_list():
            service_counter[svc] += 1

    service_labels = dict(Booking.SERVICE_CHOICES)

    popular_services = [
        {
            "name": service_labels.get(svc, svc),
            "count": count,
        }
        for svc, count in service_counter.most_common(5)
    ]

    max_service_count = max(
        [item["count"] for item in popular_services],
        default=1
    )

    # ==============================
    # COMPLETION RATE
    # ==============================

    total_active = active_bookings.count()

    completed_total = active_bookings.filter(
        status="completed"
    ).count()

    completion_rate = round(
        (completed_total / total_active) * 100,
        1
    ) if total_active else 0

    # ==============================
    # REVENUE ANALYTICS - DEMO UPI
    # ==============================

    paid_bookings = all_bookings.filter(
        payment_status="paid"
    )

    demo_revenue_total = paid_bookings.aggregate(
        total=Sum("price")
    )["total"] or 0

    demo_paid_count = paid_bookings.count()

    unpaid_booking_count = all_bookings.exclude(
        payment_status="paid"
    ).exclude(
        status="cancelled"
    ).count()

    completed_demo_revenue = paid_bookings.filter(
        status="completed"
    ).aggregate(
        total=Sum("price")
    )["total"] or 0

    monthly_revenue_rows = list(
        paid_bookings.annotate(
            revenue_month=TruncMonth("created_at")
        ).values(
            "revenue_month"
        ).annotate(
            total=Sum("price")
        ).order_by(
            "revenue_month"
        )
    )[-6:]

    revenue_chart = [
        {
            "month": row["revenue_month"].strftime("%b %Y"),
            "amount": float(row["total"] or 0),
        }
        for row in monthly_revenue_rows
        if row["revenue_month"] is not None
    ]

    # ==============================
    # PROVIDER PERFORMANCE
    # ==============================

    provider_performance = []

    for provider in providers:

        provider_bookings = Booking.objects.filter(
            assigned_provider=provider
        )

        provider_total = provider_bookings.count()

        provider_completed = provider_bookings.filter(
            status="completed"
        ).count()

        provider_pending = provider_bookings.filter(
            status="pending"
        ).count()

        provider_reviews = Review.objects.filter(
            booking__assigned_provider=provider
        )

        provider_average_rating = provider_reviews.aggregate(
            average=Avg("rating")
        )["average"] or 0

        provider_completion_rate = round(
            (provider_completed / provider_total) * 100,
            1
        ) if provider_total else 0

        provider_performance.append({
            "name": (
                provider.user.get_full_name()
                or provider.user.username
            ),
            "username": provider.user.username,
            "service": provider.get_service_display(),
            "approval_status": provider.approval_status,
            "total_bookings": provider_total,
            "completed_bookings": provider_completed,
            "pending_bookings": provider_pending,
            "average_rating": round(
                provider_average_rating,
                1
            ),
            "total_reviews": provider_reviews.count(),
            "completion_rate": provider_completion_rate,
        })

    provider_performance.sort(
        key=lambda item: (
            item["completed_bookings"],
            item["average_rating"],
            item["total_bookings"]
        ),
        reverse=True
    )

    # ==============================
    # BOOKING FILTERS
    # ==============================

    search_query = request.GET.get(
        "search", ""
    ).strip()

    status_filter = request.GET.get(
        "status", "all"
    )

    service_filter = request.GET.get(
        "service", "all"
    )

    provider_filter = request.GET.get(
        "provider", "all"
    )

    date_from = request.GET.get(
        "date_from", ""
    )

    date_to = request.GET.get(
        "date_to", ""
    )

    sort_by = request.GET.get(
        "sort", "newest"
    )

    bookings = all_bookings

    if status_filter == "all":
        bookings = bookings.exclude(
            status="cancelled"
        )

    if search_query:

        search_filter = (
            Q(customer_name__icontains=search_query)
            | Q(phone__icontains=search_query)
            | Q(email__icontains=search_query)
        )

        if search_query.isdigit():
            search_filter |= Q(
                id=int(search_query)
            )

        bookings = bookings.filter(
            search_filter
        )

    valid_statuses = dict(
        Booking.STATUS_CHOICES
    )

    if status_filter in valid_statuses:
        bookings = bookings.filter(
            status=status_filter
        )

    valid_services = dict(
        Booking.SERVICE_CHOICES
    )

    if service_filter in valid_services:
        bookings = bookings.filter(
            Q(service=service_filter)
            | Q(service__startswith=f"{service_filter}, ")
            | Q(service__endswith=f", {service_filter}")
            | Q(service__contains=f", {service_filter}, ")
        )

    if provider_filter == "unassigned":

        bookings = bookings.filter(
            assigned_provider__isnull=True
        )

    elif provider_filter.isdigit():

        bookings = bookings.filter(
            assigned_provider_id=int(provider_filter)
        )

    if date_from:
        bookings = bookings.filter(
            booking_date__gte=date_from
        )

    if date_to:
        bookings = bookings.filter(
            booking_date__lte=date_to
        )

    if sort_by == "oldest":

        bookings = bookings.order_by(
            "created_at",
            "id"
        )

    elif sort_by == "service_date":

        bookings = bookings.order_by(
            "booking_date",
            "booking_time",
            "id"
        )

    else:

        bookings = bookings.order_by("-id")

    # ==============================
    # PAGINATION
    # ==============================

    paginator = Paginator(
        bookings.select_related(
            "user",
            "assigned_provider__user"
        ),
        10
    )

    page_number = request.GET.get(
        "page", 1
    )

    recent_bookings = paginator.get_page(
        page_number
    )

    recent_bookings = fill_booking_customer_details(
        recent_bookings
    )

    approved_active_providers = [
        provider for provider in providers
        if provider.approval_status == "approved" and provider.user.is_active
    ]

    for booking in recent_bookings:
        booking_services = booking.get_services_list()
        booking.eligible_providers = [
            provider for provider in approved_active_providers
            if any(provider.offers_service(svc) for svc in booking_services)
        ]

    # ==============================
    # DASHBOARD CONTEXT
    # ==============================

    context = {

        "total_users": normal_accounts.count(),

        "total_service_takers": service_takers.count(),

        "total_providers": providers.count(),

        "active_users": normal_accounts.filter(
            is_active=True
        ).count(),

        "blocked_users": normal_accounts.filter(
            is_active=False
        ).count(),

        "service_takers": service_takers,

        "total_bookings": active_bookings.count(),

        "pending_bookings": active_bookings.filter(
            status="pending"
        ).count(),

        "completed_bookings": active_bookings.filter(
            status="completed"
        ).count(),

        "recent_bookings": recent_bookings,

        "status_choices": Booking.STATUS_CHOICES,

        "service_choices": Booking.SERVICE_CHOICES,

        "providers": providers,

        "pending_providers": providers.filter(
            approval_status="pending"
        ),

        # FILTER VALUES
        "search_query": search_query,
        "status_filter": status_filter,
        "service_filter": service_filter,
        "provider_filter": provider_filter,
        "date_from": date_from,
        "date_to": date_to,
        "sort_by": sort_by,

        # EXISTING ANALYTICS
        "status_chart": status_chart,
        "popular_services": popular_services,
        "max_service_count": max_service_count,
        "completion_rate": completion_rate,

        # REVENUE ANALYTICS
        "demo_revenue_total": demo_revenue_total,
        "demo_paid_count": demo_paid_count,
        "unpaid_booking_count": unpaid_booking_count,
        "completed_demo_revenue": completed_demo_revenue,
        "revenue_chart": revenue_chart,

        # PROVIDER PERFORMANCE
        "provider_performance": provider_performance,

        "filtered_booking_count": paginator.count,
    }

    return render(
        request,
        "pages/admin_dashboard.html",
        context
    )

# ADMIN BLOCKS OR UNBLOCKS USER
@login_required
@user_passes_test(is_admin)
def toggle_user_access(request, user_id):

    if request.method != "POST":
        return redirect("admin_dashboard")

    target_user = get_object_or_404(
        User,
        id=user_id,
        is_staff=False,
        is_superuser=False
    )

    target_user.is_active = not target_user.is_active

    target_user.save(
        update_fields=["is_active"]
    )

    action = (
        "unblocked"
        if target_user.is_active
        else "blocked"
    )

    messages.success(
        request,
        f"User '{target_user.username}' has been {action} successfully."
    )

    return redirect("admin_dashboard")


# ADMIN APPROVES OR REJECTS PROVIDER
@login_required
@user_passes_test(is_admin)
def update_provider_approval(request, provider_id):

    if request.method == "POST":

        provider = get_object_or_404(
            ProviderProfile,
            id=provider_id
        )

        new_status = request.POST.get(
            "approval_status",
            ""
        )

        valid_statuses = dict(
            ProviderProfile.APPROVAL_CHOICES
        )

        if new_status in valid_statuses:

            provider.approval_status = new_status

            provider.save(
                update_fields=["approval_status"]
            )

            messages.success(
                request,
                f"Provider {provider.user.username} status updated."
            )

        else:
            messages.error(
                request,
                "Invalid provider approval status."
            )

    return redirect("admin_dashboard")


# ADMIN ASSIGNS BOOKING TO APPROVED PROVIDER
@login_required
@user_passes_test(is_admin)
def assign_booking(request, booking_id):

    if request.method != "POST":
        return redirect("admin_dashboard")

    booking = get_object_or_404(
        Booking,
        id=booking_id
    )

    provider_id = request.POST.get(
        "provider_id",
        ""
    ).strip()

    if not provider_id:
        messages.error(
            request,
            "Please select a provider."
        )
        return redirect("admin_dashboard")

    provider = ProviderProfile.objects.filter(
        id=provider_id,
        approval_status="approved",
    ).select_related("user").first()

    if provider is None or not any(
        provider.offers_service(svc) for svc in booking.get_services_list()
    ):
        messages.error(
            request,
            "No approved provider found for this service."
        )
        return redirect("admin_dashboard")

    booking.assigned_provider = provider

    booking.save(
        update_fields=[
            "assigned_provider",
            "updated_at"
        ]
    )

    messages.success(
        request,
        f"Booking #{booking.id} assigned to {provider.user.username}."
    )

    return redirect("admin_dashboard")


# ADMIN UPDATES BOOKING STATUS
@login_required
@user_passes_test(is_admin)
def update_booking_status(request, booking_id):

    if request.method != "POST":
        return redirect("admin_dashboard")

    booking = get_object_or_404(
        Booking,
        id=booking_id
    )

    new_status = request.POST.get(
        "status",
        ""
    )

    valid_statuses = dict(
        Booking.STATUS_CHOICES
    )

    # Admin booking cancel nahi kar sakta
    if new_status == "cancelled":

        messages.error(
            request,
            "Admin cannot cancel bookings. Only customers can cancel their bookings."
        )

        return redirect("admin_dashboard")

    if new_status in valid_statuses:

        booking.status = new_status

        booking.save(
            update_fields=[
                "status",
                "updated_at"
            ]
        )

        messages.success(
            request,
            "Booking status updated successfully."
        )

    else:
        messages.error(
            request,
            "Invalid booking status."
        )

    return redirect("admin_dashboard")


# ADMIN COMPLAINT MANAGEMENT
@login_required
def admin_complaints(request):

    if not request.user.is_staff:
        messages.error(
            request,
            "Only admin can access complaints."
        )
        return redirect("home")

    complaints = Complaint.objects.select_related(
        "booking",
        "customer",
        "provider",
        "provider__user"
    ).all()

    if request.method == "POST":

        complaint_id = request.POST.get("complaint_id")
        status = request.POST.get("status")
        admin_response = request.POST.get(
            "admin_response",
            ""
        ).strip()

        complaint = get_object_or_404(
            Complaint,
            id=complaint_id
        )

        valid_statuses = dict(
            Complaint.STATUS_CHOICES
        )

        if status not in valid_statuses:
            messages.error(
                request,
                "Invalid complaint status."
            )
            return redirect("admin_complaints")

        complaint.status = status
        complaint.admin_response = admin_response

        complaint.save()

        messages.success(
            request,
            "Complaint updated successfully."
        )

        return redirect("admin_complaints")

    return render(
        request,
        "myapp/admin_complaints.html",
        {
            "complaints": complaints,
            "total_complaints": complaints.count(),
            "complaint_status_choices": Complaint.STATUS_CHOICES,
        }
    )


# CUSTOMER COMPLAINT HISTORY
@login_required
def complaint_history(request, booking_id):

    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user
    )

    complaints = booking.complaints.all().order_by(
        "-created_at"
    )

    return render(
        request,
        "services/complaint_history.html",
        {
            "booking": booking,
            "complaints": complaints,
        }
    )
