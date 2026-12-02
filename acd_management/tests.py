from decimal import Decimal
from datetime import date
from django.test import TestCase
from django.core.exceptions import ValidationError
from core.models import Airline, Client, Airport, Ticket, TicketSegment
from core.services import classify_ticket
from acd_management.models import ACD, ACDTicket


class ACDModuleTests(TestCase):
    def setUp(self):
        self.airline = Airline.objects.create(name="Air France", iata_code="AF", numeric_code="057")
        self.client = Client.objects.create(name="Farid", client_type=Client.ClientType.INDIVIDUAL)
        self.cdg = Airport.objects.create(iata_code="CDG", name="Paris", country_code="FR")
        self.alg = Airport.objects.create(iata_code="ALG", name="Algiers", country_code="DZ")

        # Ticket Zone B (CDG -> ALG)
        self.ticket = Ticket.objects.create(
            ticket_number="0570000000002",
            airline=self.airline,
            client=self.client,
            passenger_name="TEST/FARID",
            issue_date=date.today(),
            ticket_amount_dzd=Decimal("50000.00")
        )
        TicketSegment.objects.create(ticket=self.ticket, seq=1, from_airport=self.cdg, to_airport=self.alg)
        classify_ticket(self.ticket)

    def test_acd_tolerance_check(self):
        """ACD dinar equivalent must match amount_devis * rate within 0.01 DZD"""
        # Valid: 100 EUR * 150.00 = 15000.00 DZD
        acd = ACD(
            bank_name="BNA",
            acd_ref="REF1",
            acd_date=date.today(),
            amount_devis=Decimal("100.00"),
            taux_de_change=Decimal("150.000000"),
            equiv_dinar=Decimal("15000.00")
        )
        acd.full_clean()  # should pass

        # Invalid math: off by 500 DZD
        bad_acd = ACD(
            bank_name="BNA",
            acd_ref="REF2",
            acd_date=date.today(),
            amount_devis=Decimal("100.00"),
            taux_de_change=Decimal("150.000000"),
            equiv_dinar=Decimal("15500.00")
        )
        with self.assertRaises(ValidationError):
            bad_acd.full_clean()

    def test_acd_ticket_allocation_limits(self):
        """ACD allocation cannot exceed required amount or ACD total"""
        acd = ACD.objects.create(
            bank_name="BNA",
            acd_ref="REF10",
            acd_date=date.today(),
            amount_devis=Decimal("500.00"),
            taux_de_change=Decimal("150.000000"),
            equiv_dinar=Decimal("75000.00")
        )
        # Ticket requires 50,000 DZD. Allocating 60,000 DZD should fail.
        bad_alloc = ACDTicket(acd=acd, ticket=self.ticket, amount_allocated=Decimal("60000.00"))
        with self.assertRaises(ValidationError):
            bad_alloc.full_clean()

        # Valid allocation of 50,000 DZD
        valid_alloc = ACDTicket.objects.create(acd=acd, ticket=self.ticket, amount_allocated=Decimal("50000.00"))
        self.assertEqual(self.ticket.acd_state, "COVERED")
        self.assertEqual(acd.remaining_dzd, Decimal("25000.00"))
