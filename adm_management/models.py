from decimal import Decimal
from datetime import date
from django.db import models
from django.core.exceptions import ValidationError
from core.models import Airline, Client, Ticket


class ADM(models.Model):
    class ADMType(models.TextChoices):
        REFUND_ERROR = 'REFUND_ERROR', 'Refund Error'
        CHANGE_PENALTY = 'CHANGE_PENALTY', 'Change Penalty'
        BOOKING_ERROR = 'BOOKING_ERROR', 'Booking Error'
        OTHER = 'OTHER', 'Other'

    class Responsibility(models.TextChoices):
        UNDETERMINED = 'UNDETERMINED', 'Undetermined'
        CLIENT = 'CLIENT', 'Client'
        AGENCY = 'AGENCY', 'Agency (Absorbed)'
        AIRLINE = 'AIRLINE', 'Airline Error'

    class Status(models.TextChoices):
        RECEIVED = 'RECEIVED', 'Received'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        DISPUTED = 'DISPUTED', 'Disputed'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        PARTIALLY_PAID = 'PARTIALLY_PAID', 'Partially Paid'
        PAID = 'PAID', 'Paid'
        WAIVED = 'WAIVED', 'Waived'
        CANCELLED = 'CANCELLED', 'Cancelled'
        CLOSED = 'CLOSED', 'Closed'

    airline_adm_ref = models.CharField(
        max_length=30,
        help_text="Reference printed on the ADM by the airline"
    )
    adm_number = models.CharField(
        max_length=30,
        blank=True,
        null=True,
        unique=True,
        help_text="Agency reference used to invoice the client (NULL if not invoiced)"
    )
    airline = models.ForeignKey(Airline, on_delete=models.PROTECT, related_name='adms')
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name='adms')
    adm_type = models.CharField(max_length=20, choices=ADMType.choices)
    explanation = models.TextField(blank=True, null=True)
    currency = models.CharField(max_length=3, default='EUR')
    amount_declared = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Original amount claimed by the airline"
    )
    amount_final = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        help_text="Amount after dispute; NULL = same as declared"
    )
    amount_charged_client = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Total billed to the client (same currency as ADM)"
    )
    responsibility = models.CharField(
        max_length=20,
        choices=Responsibility.choices,
        default=Responsibility.UNDETERMINED
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RECEIVED
    )
    issue_date = models.DateField(help_text="Date the airline issued the ADM")
    received_date = models.DateField(help_text="Date the agency received it")
    payment_due_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('airline', 'airline_adm_ref')
        ordering = ['-issue_date', 'airline_adm_ref']
        verbose_name = 'ADM'
        verbose_name_plural = 'ADMs'

    def clean(self):
        # Guarantee ADM airline is the ticket airline
        if self.ticket_id and self.airline_id:
            if self.ticket.airline_id != self.airline_id:
                raise ValidationError({'airline': 'The ADM airline must match the ticket airline.'})

        if self.amount_declared is not None and self.amount_declared < 0:
            raise ValidationError({'amount_declared': 'Declared amount cannot be negative.'})
        if self.amount_final is not None and self.amount_final < 0:
            raise ValidationError({'amount_final': 'Final amount cannot be negative.'})
        if self.amount_charged_client is not None and self.amount_charged_client < 0:
            raise ValidationError({'amount_charged_client': 'Charged client amount cannot be negative.'})

        if self.received_date and self.issue_date and self.received_date < self.issue_date:
            raise ValidationError({'received_date': 'Received date cannot be earlier than issue date.'})
        if self.payment_due_date and self.received_date and self.payment_due_date < self.received_date:
            raise ValidationError({'payment_due_date': 'Payment due date cannot be earlier than received date.'})

        # Rule R12: Nothing can be billed to the client if absorbed or airline fault
        if self.responsibility in [self.Responsibility.AGENCY, self.Responsibility.AIRLINE]:
            if self.amount_charged_client and self.amount_charged_client > 0:
                raise ValidationError({
                    'amount_charged_client': 'Nothing can be billed to the client when agency absorbs or airline is at fault.'
                })

    @property
    def amount_due_airline(self):
        return self.amount_final if self.amount_final is not None else self.amount_declared

    @property
    def paid_to_airline(self):
        total = Decimal('0.00')
        for alloc in self.payment_allocations.select_related('payment'):
            if alloc.payment.direction == Payment.Direction.TO_AIRLINE:
                total += alloc.amount_allocated
        return total

    @property
    def remaining_to_airline(self):
        return max(self.amount_due_airline - self.paid_to_airline, Decimal('0.00'))

    @property
    def airline_payment_state(self):
        paid = self.paid_to_airline
        due = self.amount_due_airline
        if paid <= 0:
            return 'UNPAID'
        elif paid < due:
            return 'PARTIAL'
        return 'PAID'

    @property
    def collected_from_client(self):
        total = Decimal('0.00')
        for alloc in self.payment_allocations.select_related('payment'):
            if alloc.payment.direction == Payment.Direction.FROM_CLIENT:
                total += alloc.amount_allocated
        return total

    @property
    def remaining_from_client(self):
        return max(self.amount_charged_client - self.collected_from_client, Decimal('0.00'))

    @property
    def agency_absorbed(self):
        if self.responsibility in [self.Responsibility.CLIENT, self.Responsibility.AGENCY]:
            return max(self.amount_due_airline - self.amount_charged_client, Decimal('0.00'))
        return Decimal('0.00')

    @property
    def is_overdue(self):
        if self.payment_due_date and self.remaining_to_airline > 0:
            return self.payment_due_date < date.today() and self.status not in [
                self.Status.PAID, self.Status.WAIVED, self.Status.CANCELLED, self.Status.CLOSED
            ]
        return False

    @property
    def days_overdue(self):
        if self.is_overdue:
            return (date.today() - self.payment_due_date).days
        return 0

    def __str__(self):
        return f"{self.airline.iata_code} ADM: {self.airline_adm_ref} ({self.amount_due_airline} {self.currency})"


class ADMDispute(models.Model):
    class Outcome(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        REJECTED = 'REJECTED', 'Rejected'
        PARTIAL = 'PARTIAL', 'Partial'

    adm = models.ForeignKey(ADM, on_delete=models.CASCADE, related_name='disputes')
    opened_date = models.DateField()
    deadline_date = models.DateField(blank=True, null=True, help_text="Last day to contest")
    reason = models.TextField()
    outcome = models.CharField(max_length=20, choices=Outcome.choices, default=Outcome.PENDING)
    amount_accepted = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    closed_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-opened_date']

    def clean(self):
        if self.deadline_date and self.opened_date and self.deadline_date < self.opened_date:
            raise ValidationError({'deadline_date': 'Deadline cannot be earlier than opened date.'})
        if self.closed_date and self.opened_date and self.closed_date < self.opened_date:
            raise ValidationError({'closed_date': 'Closed date cannot be earlier than opened date.'})
        if self.outcome == self.Outcome.PENDING and self.closed_date is not None:
            raise ValidationError({'closed_date': 'Pending disputes must not have a closed date.'})
        if self.outcome != self.Outcome.PENDING and self.closed_date is None:
            raise ValidationError({'closed_date': 'Resolved disputes must have a closed date.'})
        if self.amount_accepted is not None and self.amount_accepted < 0:
            raise ValidationError({'amount_accepted': 'Accepted amount cannot be negative.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
        # If dispute sets accepted amount, auto-update ADM amount_final
        if self.outcome in [self.Outcome.ACCEPTED, self.Outcome.PARTIAL] and self.amount_accepted is not None:
            self.adm.amount_final = self.amount_accepted
            self.adm.status = ADM.Status.ACCEPTED
            self.adm.save(update_fields=['amount_final', 'status'])
        elif self.outcome == self.Outcome.PENDING:
            self.adm.status = ADM.Status.DISPUTED
            self.adm.save(update_fields=['status'])

    def __str__(self):
        return f"Dispute on {self.adm.airline_adm_ref} ({self.get_outcome_display()})"


class Payment(models.Model):
    class Direction(models.TextChoices):
        TO_AIRLINE = 'TO_AIRLINE', 'Agency to Airline'
        FROM_CLIENT = 'FROM_CLIENT', 'Client to Agency'

    class Method(models.TextChoices):
        TRANSFER = 'TRANSFER', 'Bank Transfer'
        CASH = 'CASH', 'Cash'
        CHEQUE = 'CHEQUE', 'Cheque'
        CARD = 'CARD', 'Credit/Debit Card'
        BSP = 'BSP', 'BSP Settlement'

    direction = models.CharField(max_length=20, choices=Direction.choices)
    airline = models.ForeignKey(Airline, on_delete=models.PROTECT, blank=True, null=True, related_name='payments')
    client = models.ForeignKey(Client, on_delete=models.PROTECT, blank=True, null=True, related_name='payments')
    bank_name = models.CharField(max_length=100, blank=True, null=True)
    payment_ref = models.CharField(max_length=60, blank=True, null=True)
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default='EUR')
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.TRANSFER)
    notes = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-payment_date']
        unique_together = ('direction', 'bank_name', 'payment_ref')

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({'amount': 'Payment amount must be strictly positive.'})
        if self.direction == self.Direction.TO_AIRLINE and not self.airline:
            raise ValidationError({'airline': 'Airline is required when payment is to airline.'})
        if self.direction == self.Direction.FROM_CLIENT and not self.client:
            raise ValidationError({'client': 'Client is required when payment is from client.'})

    @property
    def total_applied(self):
        total = Decimal('0.00')
        for alloc in self.adm_allocations.all():
            applied = alloc.amount_applied if alloc.amount_applied is not None else alloc.amount_allocated
            total += applied
        return total

    @property
    def remaining_amount(self):
        return max(self.amount - self.total_applied, Decimal('0.00'))

    def __str__(self):
        party = self.airline.iata_code if self.airline else (self.client.name if self.client else '')
        return f"{self.get_direction_display()} - {self.amount} {self.currency} ({party})"


class ADMPayment(models.Model):
    adm = models.ForeignKey(ADM, on_delete=models.CASCADE, related_name='payment_allocations')
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='adm_allocations')
    amount_allocated = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Settled amount in ADM currency"
    )
    amount_applied = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        help_text="Consumed from payment in payment currency (NULL if same currency)"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('adm', 'payment')
        verbose_name = 'ADM Payment Allocation'
        verbose_name_plural = 'ADM Payment Allocations'

    def clean(self):
        if self.amount_allocated is not None and self.amount_allocated <= 0:
            raise ValidationError({'amount_allocated': 'Allocated amount must be strictly positive.'})
        if self.amount_applied is not None and self.amount_applied <= 0:
            raise ValidationError({'amount_applied': 'Applied amount must be strictly positive.'})

        # Currency mismatch check
        if self.payment_id and self.adm_id:
            if self.payment.currency != self.adm.currency and self.amount_applied is None:
                raise ValidationError({
                    'amount_applied': 'amount_applied is required when payment and ADM currencies differ.'
                })

            applied = self.amount_applied if self.amount_applied is not None else self.amount_allocated

            # Check payment limit
            existing_pay_used = sum(
                (alloc.amount_applied if alloc.amount_applied is not None else alloc.amount_allocated)
                for alloc in self.payment.adm_allocations.exclude(pk=self.pk)
            )
            if existing_pay_used + applied > self.payment.amount:
                raise ValidationError(f'Allocations exceed the total payment amount ({self.payment.amount} {self.payment.currency}).')

            # Check ADM limit
            adm_due = self.adm.amount_due_airline if self.payment.direction == Payment.Direction.TO_AIRLINE else self.adm.amount_charged_client
            existing_adm_used = sum(
                alloc.amount_allocated
                for alloc in self.adm.payment_allocations.filter(payment__direction=self.payment.direction).exclude(pk=self.pk)
            )
            if existing_adm_used + self.amount_allocated > adm_due:
                raise ValidationError(f'Allocations exceed the amount due on this ADM ({adm_due} {self.adm.currency}).')

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
        # Update ADM status if fully paid to airline
        if self.adm.remaining_to_airline <= 0 and self.adm.status in [ADM.Status.RECEIVED, ADM.Status.ACCEPTED, ADM.Status.PARTIALLY_PAID]:
            self.adm.status = ADM.Status.PAID
            self.adm.save(update_fields=['status'])
        elif self.adm.paid_to_airline > 0 and self.adm.status == ADM.Status.RECEIVED:
            self.adm.status = ADM.Status.PARTIALLY_PAID
            self.adm.save(update_fields=['status'])

    def __str__(self):
        return f"{self.amount_allocated} {self.adm.currency} allocated from {self.payment.payment_ref or self.payment.id} to ADM {self.adm.airline_adm_ref}"
