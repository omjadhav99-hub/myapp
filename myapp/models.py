
from django.db import models
from django.contrib.auth.models import User


class Booking(models.Model):

    SERVICE_CHOICES = [
        ("Plumbing", "Plumbing"),
        ("Electrical", "Electrical"),
        ("Home Cleaning", "Home Cleaning"),
        ("AC Repair", "AC Repair"),
        ("Painting", "Painting"),
        ("Carpentry", "Carpentry"),
        ("Appliance Repair", "Appliance Repair"),
        ("Pest Control", "Pest Control"),
        ("Gardening", "Gardening"),
        ("CCTV & Security", "CCTV & Security"),
        ("Water Purifier Service", "Water Purifier Service"),
        ("Home Drainage", "Home Drainage"),
    ]

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("pending", "Payment Pending"),
        ("paid", "Paid"),
        ("failed", "Failed"),
        ("refunded", "Refunded"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("UPI", "UPI"),
    ]

    WORK_SCOPE_CHOICES = [
        ("less", "Less Work"),
        ("standard", "Standard Work"),
        ("heavy", "More / Heavy Work"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="bookings"
    )

    assigned_provider = models.ForeignKey(
        "ProviderProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_bookings"
    )

    service = models.CharField(
        max_length=500,
    )

    work_scope = models.CharField(
        max_length=20,
        choices=WORK_SCOPE_CHOICES,
        default="standard",
    )

    price = models.PositiveIntegerField(default=0)


    # Customer measurements and initial estimate
    measurements = models.JSONField(default=dict, blank=True)

    estimate_visit_fee = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    estimate_labour_charge = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    estimate_material_charge = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    estimate_total = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )

    # Provider's final quotation
    provider_visit_fee = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    provider_labour_quote = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    provider_material_quote = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    provider_total_quote = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )
    provider_quote_note = models.TextField(blank=True)

    QUOTATION_STATUS = [
        ("none", "Not Submitted"),
        ("pending", "Waiting for Customer Approval"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    quotation_status = models.CharField(
        max_length=20,
        choices=QUOTATION_STATUS,
        default="none"
    )

    customer_approved_at = models.DateTimeField(
        null=True, blank=True
    )


    customer_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=10)
    email = models.EmailField(blank=True)

    booking_date = models.DateField()
    booking_time = models.TimeField()

    address = models.TextField()
    description = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    # Dummy Payment Details

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default="UPI"
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default="pending"
    )

    transaction_id = models.CharField(
        max_length=100,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def get_services_list(self):
        if not self.service:
            return []
        return [item.strip() for item in self.service.split(",") if item.strip()]

    def get_service_display(self):
        service_labels = dict(self.SERVICE_CHOICES)
        services = self.get_services_list()
        if not services:
            return ""
        return ", ".join(service_labels.get(item, item) for item in services)

    def __str__(self):
        return (
            f"Booking #{self.id} - {self.get_service_display()} - "
            f"{self.customer_name}"
        )


class CustomerProfile(models.Model):

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="customer_profile"
    )

    phone = models.CharField(max_length=10, blank=True)
    
    address = models.TextField(blank=True)

    requirement = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - Customer"


class ProviderProfile(models.Model):

    APPROVAL_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="provider_profile"
    )

    phone = models.CharField(max_length=10)

    service = models.CharField(
        max_length=300,
    )

    address = models.TextField()

    requirement = models.TextField(blank=True)

    approval_status = models.CharField(
        max_length=20,
        choices=APPROVAL_CHOICES,
        default="pending"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def get_services_list(self):
        if not self.service:
            return []
        return [item.strip() for item in self.service.split(",") if item.strip()]

    def get_service_display(self):
        service_labels = dict(Booking.SERVICE_CHOICES)
        services = self.get_services_list()
        if not services:
            return ""
        return ", ".join(service_labels.get(item, item) for item in services)

    def offers_service(self, service_name):
        return service_name in self.get_services_list()

    def __str__(self):
        return f"{self.user.username} - {self.get_service_display()}"


class ContactMessage(models.Model):

    name = models.CharField(max_length=100)

    email = models.EmailField()

    subject = models.CharField(max_length=200)

    message = models.TextField()

    created_at = models.DateTimeField(auto_now_add=True)

    is_resolved = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} - {self.name}"
class Complaint(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("under_review", "Under Review"),
        ("resolved", "Resolved"),
    ]

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="complaints"
    )

    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="customer_complaints"
    )

    provider = models.ForeignKey(
        ProviderProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="complaints"
    )

    subject = models.CharField(max_length=200)

    description = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    admin_response = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Complaint #{self.id} - {self.subject}"
    
class Review(models.Model):

    RATING_CHOICES = [
        (1, "1 Star"),
        (2, "2 Stars"),
        (3, "3 Stars"),
        (4, "4 Stars"),
        (5, "5 Stars"),
    ]

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name="review"
    )

    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="reviews"
    )

    rating = models.PositiveSmallIntegerField(
        choices=RATING_CHOICES
    )

    comment = models.TextField(
        blank=True,
        max_length=1000
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.customer.username} - {self.rating}/5"

class ServicePricing(models.Model):

    service = models.CharField(
        max_length=100,
        unique=True,
        choices=Booking.SERVICE_CHOICES
    )

    visit_fee = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )

    minimum_labour_charge = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )

    rate_per_unit = models.DecimalField(
        max_digits=10, decimal_places=2, default=0
    )

    measurement_unit = models.CharField(
        max_length=50,
        default="per service"
    )

    is_active = models.BooleanField(default=True)

    pricing_notes = models.TextField(blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["service"]

    def __str__(self):
        return self.service
