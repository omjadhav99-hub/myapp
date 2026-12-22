from django.urls import path
from . import views

urlpatterns = [

    # ==============================
    # MAIN PAGES
    # ==============================
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("services/", views.services_list, name="services_list"),

    # ==============================
    # ACCOUNT TYPE SELECTION
    # ==============================
    path("register/", views.choose_account_type, name="register"),

    # ==============================
    # CUSTOMER AUTHENTICATION
    # ==============================
    path(
        "customer/register/",
        views.register_view,
        name="customer_register",
    ),
    path(
        "login-choice/",
        views.login_choice,
        name="login_choice",
    ),
    path(
        "login/",
        views.login_view,
        name="login",
    ),
    path(
        "logout/",
        views.logout_view,
        name="logout",
    ),

    # ==============================
    # CUSTOMER BOOKING & PAYMENT
    # ==============================
    path(
        "book-service/",
        views.book_service,
        name="book_service",
    ),
    path(
        "dummy-payment/<int:booking_id>/",
        views.dummy_payment,
        name="dummy_payment",
    ),
    path(
        "dashboard/",
        views.dashboard,
        name="dashboard",
    ),
    path(
        "my-bookings/",
        views.my_bookings,
        name="my_bookings",
    ),


    # ==============================
    # CUSTOMER: UPDATE PROFILE
    # ==============================
    path(
        "customer/profile/",
        views.customer_profile,
        name="customer_profile",
    ),


    # ==============================
    # CUSTOMER: SUBMIT COMPLAINT
    # ==============================
    path(
        "submit-complaint/<int:booking_id>/",
        views.submit_complaint,
        name="submit_complaint",
    ),
    

    # ==============================
    # CUSTOMER: COMPLAINT HISTORY
    # ==============================
    path(
        "booking/<int:booking_id>/complaints/",
        views.complaint_history,
        name="complaint_history",
    ),

    
    
    # ==============================
    # CUSTOMER: SUBMIT REVIEW
    # ==============================
    path(
        "submit-review/<int:booking_id>/",
        views.submit_review,
        name="submit_review",
    ),

    # ==============================
    # ADMIN DASHBOARD
    # ==============================
    path(
        "admin-dashboard/",
        views.admin_dashboard,
        name="admin_dashboard",
    ),

    # ADMIN: COMPLAINT MANAGEMENT
    path(
        "admin-complaints/",
        views.admin_complaints,
        name="admin_complaints",
    ),

    # ADMIN: BLOCK / UNBLOCK USERS
    path(
        "admin/user-access/<int:user_id>/",
        views.toggle_user_access,
        name="toggle_user_access",
    ),

    # ADMIN: UPDATE BOOKING STATUS
    path(
        "update-booking-status/<int:booking_id>/",
        views.update_booking_status,
        name="update_booking_status",
    ),

    # ==============================
    # SERVICE PROVIDER AUTHENTICATION
    # ==============================
    path(
        "provider/register/",
        views.provider_register,
        name="provider_register",
    ),
    path(
        "provider/login/",
        views.provider_login,
        name="provider_login",
    ),

    # ==============================
    # SERVICE PROVIDER DASHBOARD
    # ==============================
    path(
        "provider/dashboard/",
        views.provider_dashboard,
        name="provider_dashboard",
    ),
    path(
        "provider/update-booking/<int:booking_id>/",
        views.provider_update_booking,
        name="provider_update_booking",
    ),

    # ==============================
    # ADMIN: PROVIDER APPROVAL
    # ==============================
    path(
        "admin/provider-approval/<int:provider_id>/",
        views.update_provider_approval,
        name="update_provider_approval",
    ),

    # ==============================
    # ADMIN: BOOKING ASSIGNMENT
    # ==============================
    path(
        "admin/assign-booking/<int:booking_id>/",
        views.assign_booking,
        name="assign_booking",
    ),
]