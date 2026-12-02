from decimal import Decimal
from django.db import models
from django.core.exceptions import ValidationError
from core.models import Ticket


class ACD(models.Model):
    class Currency(models.TextChoices):
        EUR = 'EUR', 'EUR'
        USD = 'USD', 'USD'

    bank_name = models.CharField(max_length=100)
    acd_ref = models.CharField(max_length=60)
    acd_date = models.DateField()
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.EUR)
    amount_devis = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Amount paid to the bank in foreign currency"
    )
    taux_de_change = models.DecimalField(
        max_digits=12,
        decimal_places=6,
        help_text="Exchange rate (DZD per 1 foreign currency unit)"
    )
    equiv_dinar = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Dinar equivalent = amount_devis x taux_de_change"
    )
    notes = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('bank_name', 'acd_ref', 'acd_date')
        ordering = ['-acd_date', 'acd_ref']
        verbose_name = 'ACD Document'
        verbose_name_plural = 'ACD Documents'

    def clean(self):
        if self.amount_devis is not None and self.amount_devis <= 0:
            raise ValidationError({'amount_devis': 'Foreign amount must be strictly positive.'})
        if self.taux_de_change is not None and self.taux_de_change <= 0:
            raise ValidationError({'taux_de_change': 'Exchange rate must be strictly positive.'})
        if self.equiv_dinar is not None and self.equiv_dinar <= 0:
            raise ValidationError({'equiv_dinar': 'Dinar equivalent must be strictly positive.'})

        # Check tolerance <= 0.01 DZD
        if self.amount_devis and self.taux_de_change and self.equiv_dinar:
            expected = round(self.amount_devis * self.taux_de_change, 2)
            if abs(self.equiv_dinar - expected) > Decimal('0.01'):
                raise ValidationError({
                    'equiv_dinar': f'Dinar equivalent ({self.equiv_dinar}) does not match amount x rate ({expected}) within 0.01 DZD tolerance.'
                })

    @property
    def allocated_dzd(self):
        return sum((item.amount_allocated for item in self.ticket_allocations.all()), Decimal('0.00'))

    @property
    def remaining_dzd(self):
        return max(self.equiv_dinar - self.allocated_dzd, Decimal('0.00'))

    @property
    def nb_tickets(self):
        return self.ticket_allocations.count()

    def __str__(self):
        return f"{self.bank_name} - {self.acd_ref} ({self.amount_devis} {self.currency} = {self.equiv_dinar} DZD)"


class ACDTicket(models.Model):
    acd = models.ForeignKey(ACD, on_delete=models.CASCADE, related_name='ticket_allocations')
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='acd_allocations')
    amount_allocated = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Part of the ACD (in DZD) used for this ticket"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('acd', 'ticket')
        verbose_name = 'ACD Ticket Allocation'
        verbose_name_plural = 'ACD Ticket Allocations'

    def clean(self):
        if self.amount_allocated is not None and self.amount_allocated <= 0:
            raise ValidationError({'amount_allocated': 'Allocated amount must be strictly positive.'})

        if self.ticket_id and self.acd_id:
            ticket = self.ticket
            if not ticket.zone:
                raise ValidationError('Ticket is not classified yet. Please classify the ticket itinerary first.')
            if ticket.zone not in [Ticket.Zone.B, Ticket.Zone.A_ACD]:
                raise ValidationError(f'This ticket is {ticket.get_zone_display()} and does not require an ACD.')

            required = ticket.required_amount_dzd
            if required is None:
                raise ValidationError('The ACD amount required by this ticket is not set yet.')

            # Check ACD total limit
            existing_acd_used = sum(
                alloc.amount_allocated for alloc in self.acd.ticket_allocations.exclude(pk=self.pk)
            )
            if existing_acd_used + self.amount_allocated > self.acd.equiv_dinar:
                raise ValidationError(f'Allocations exceed the amount of this ACD ({self.acd.equiv_dinar} DZD).')

            # Check Ticket required limit
            existing_ticket_used = sum(
                alloc.amount_allocated for alloc in ticket.acd_allocations.exclude(pk=self.pk)
            )
            if existing_ticket_used + self.amount_allocated > required:
                raise ValidationError(f'Allocations exceed the ACD amount required by this ticket ({required} DZD).')

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.amount_allocated} DZD from ACD {self.acd.acd_ref} to Ticket {self.ticket.ticket_number}"
