from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator


class Airline(models.Model):
    name = models.CharField(max_length=100)
    iata_code = models.CharField(
        max_length=2,
        unique=True,
        validators=[RegexValidator(r'^[A-Za-z0-9]{2}$', '2-character IATA designator, e.g. AF')]
    )
    numeric_code = models.CharField(
        max_length=3,
        unique=True,
        validators=[RegexValidator(r'^[0-9]{3}$', '3-digit airline accounting code, e.g. 057')]
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.iata_code} / {self.numeric_code})"


class Client(models.Model):
    class ClientType(models.TextChoices):
        INDIVIDUAL = 'INDIVIDUAL', 'Individual'
        CORPORATE = 'CORPORATE', 'Corporate'

    name = models.CharField(max_length=150)
    email = models.EmailField(max_length=150, blank=True, null=True)
    phone = models.CharField(max_length=30, blank=True, null=True)
    client_type = models.CharField(
        max_length=20,
        choices=ClientType.choices,
        default=ClientType.INDIVIDUAL
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.get_client_type_display()})"


class Airport(models.Model):
    iata_code = models.CharField(
        max_length=3,
        primary_key=True,
        validators=[RegexValidator(r'^[A-Za-z]{3}$', '3-letter IATA airport code, e.g. ALG')]
    )
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=100, blank=True, null=True)
    country_code = models.CharField(
        max_length=2,
        validators=[RegexValidator(r'^[A-Za-z]{2}$', '2-letter ISO country code, e.g. DZ, FR, US')]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['iata_code']

    def save(self, *args, **kwargs):
        self.iata_code = self.iata_code.upper()
        self.country_code = self.country_code.upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.iata_code} - {self.name} ({self.country_code})"


class ACDList(models.Model):
    class EntryType(models.TextChoices):
        AIRPORT = 'AIRPORT', 'Airport'
        COUNTRY = 'COUNTRY', 'Country'

    entry_type = models.CharField(max_length=10, choices=EntryType.choices)
    code = models.CharField(max_length=3)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('entry_type', 'code')
        verbose_name = 'ACD Trigger List Entry'
        verbose_name_plural = 'ACD Trigger List'
        ordering = ['entry_type', 'code']

    def clean(self):
        if self.entry_type == self.EntryType.AIRPORT and len(self.code) != 3:
            raise ValidationError({'code': 'Airport code must be 3 letters (e.g. JFK).'})
        if self.entry_type == self.EntryType.COUNTRY and len(self.code) != 2:
            raise ValidationError({'code': 'Country code must be 2 letters (e.g. US).'})

    def save(self, *args, **kwargs):
        self.code = self.code.upper()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.get_entry_type_display()}] {self.code} ({'Active' if self.is_active else 'Inactive'})"


class Ticket(models.Model):
    class Zone(models.TextChoices):
        A = 'A', 'Zone A (Outbound Intl - No ACD)'
        B = 'B', 'Zone B (Originating Abroad - ACD Full Price)'
        C = 'C', 'Zone C (Domestic - No ACD)'
        A_ACD = 'A_ACD', 'Zone A ACD (Specified Dest - Admin ACD Amount)'

    ticket_number = models.CharField(
        max_length=13,
        primary_key=True,
        validators=[RegexValidator(r'^[0-9]{13}$', 'Ticket number must be exactly 13 digits.')]
    )
    airline = models.ForeignKey(Airline, on_delete=models.PROTECT, related_name='tickets')
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name='tickets')
    passenger_name = models.CharField(max_length=150)
    pnr = models.CharField(max_length=10, blank=True, null=True)
    issue_date = models.DateField()
    issued_by = models.CharField(max_length=100, blank=True, null=True)
    ticket_amount_dzd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    zone = models.CharField(max_length=10, choices=Zone.choices, null=True, blank=True)
    acd_required_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-issue_date', 'ticket_number']

    def clean(self):
        if self.ticket_amount_dzd is not None and self.ticket_amount_dzd <= 0:
            raise ValidationError({'ticket_amount_dzd': 'Ticket price must be strictly positive.'})
        if self.acd_required_amount is not None:
            if self.zone != self.Zone.A_ACD:
                raise ValidationError({'acd_required_amount': 'ACD required amount can only be set for Zone A_ACD tickets.'})
            if self.acd_required_amount <= 0:
                raise ValidationError({'acd_required_amount': 'ACD required amount must be strictly positive.'})

    @property
    def is_acd_required(self):
        return self.zone in [self.Zone.B, self.Zone.A_ACD]

    @property
    def required_amount_dzd(self):
        if self.zone == self.Zone.B:
            return self.ticket_amount_dzd
        elif self.zone == self.Zone.A_ACD:
            return self.acd_required_amount
        return None

    @property
    def allocated_acd_dzd(self):
        # Calculated via reverse relation to acd_allocations
        allocs = getattr(self, 'acd_allocations', None)
        if allocs:
            return sum((item.amount_allocated for item in allocs.all()), 0)
        return 0

    @property
    def remaining_acd_dzd(self):
        req = self.required_amount_dzd
        if req is None or not self.is_acd_required:
            return None
        return max(req - self.allocated_acd_dzd, 0)

    @property
    def acd_state(self):
        if not self.zone:
            return 'NOT_CLASSIFIED'
        if self.zone in [self.Zone.A, self.Zone.C]:
            return 'NOT_REQUIRED'
        if self.required_amount_dzd is None:
            return 'AMOUNT_PENDING'
        allocated = self.allocated_acd_dzd
        if allocated <= 0:
            return 'MISSING'
        if allocated < self.required_amount_dzd:
            return 'PARTIAL'
        return 'COVERED'

    def __str__(self):
        return f"{self.ticket_number} - {self.passenger_name} ({self.airline.iata_code})"


class TicketSegment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='segments')
    seq = models.PositiveSmallIntegerField(help_text='1 = first departure segment')
    from_airport = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name='departing_segments')
    to_airport = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name='arriving_segments')

    class Meta:
        unique_together = ('ticket', 'seq')
        ordering = ['ticket', 'seq']

    def clean(self):
        if self.from_airport == self.to_airport:
            raise ValidationError('Departure and arrival airports cannot be identical.')

    def __str__(self):
        return f"{self.ticket.ticket_number} [Leg {self.seq}: {self.from_airport.iata_code} -> {self.to_airport.iata_code}]"
