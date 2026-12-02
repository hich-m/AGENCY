from decimal import Decimal
from datetime import date
from django.test import TestCase
from django.core.exceptions import ValidationError
from core.models import Airline, Client, Ticket
from adm_management.models import ADM, ADMDispute, Payment, ADMPayment


class ADMModuleTests(TestCase):
    def setUp(self):
        self.af = Airline.objects.create(name="Air France", iata_code="AF", numeric_code="057")
        self.lh = Airline.objects.create(name="Lufthansa", iata_code="LH", numeric_code="220")
        self.client = Client.objects.create(name="Amine", client_type=Client.ClientType.INDIVIDUAL)
        self.ticket = Ticket.objects.create(
            ticket_number="0570000000001",
            airline=self.af,
            client=self.client,
            passenger_name="TEST/AMINE",
            issue_date=date.today()
        )

    def test_adm_airline_must_match_ticket_airline(self):
        """ADM must guarantee airline of ADM = airline of ticket"""
        with self.assertRaises(ValidationError):
            adm = ADM(
                airline=self.lh,  # Mismatch with AF ticket
                airline_adm_ref="LH-999",
                ticket=self.ticket,
                adm_type=ADM.ADMType.OTHER,
                amount_declared=Decimal("100.00"),
                issue_date=date.today(),
                received_date=date.today()
            )
            adm.full_clean()

    def test_rule_r12_recharge_restriction(self):
        """R12: Nothing can be billed to client if agency absorbs or airline is at fault"""
        adm = ADM(
            airline=self.af,
            airline_adm_ref="AF-101",
            ticket=self.ticket,
            adm_type=ADM.ADMType.BOOKING_ERROR,
            amount_declared=Decimal("100.00"),
            amount_charged_client=Decimal("50.00"),  # illegal when responsibility is AGENCY
            responsibility=ADM.Responsibility.AGENCY,
            issue_date=date.today(),
            received_date=date.today()
        )
        with self.assertRaises(ValidationError):
            adm.full_clean()

    def test_payment_over_allocation_prevented(self):
        """R11: A payment cannot be allocated beyond its amount"""
        adm = ADM.objects.create(
            airline=self.af,
            airline_adm_ref="AF-202",
            ticket=self.ticket,
            adm_type=ADM.ADMType.REFUND_ERROR,
            amount_declared=Decimal("500.00"),
            issue_date=date.today(),
            received_date=date.today()
        )
        payment = Payment.objects.create(
            direction=Payment.Direction.TO_AIRLINE,
            airline=self.af,
            amount=Decimal("200.00"),
            currency="EUR",
            payment_date=date.today()
        )
        # Attempting to allocate 300 EUR from a 200 EUR payment
        alloc = ADMPayment(adm=adm, payment=payment, amount_allocated=Decimal("300.00"))
        with self.assertRaises(ValidationError):
            alloc.full_clean()
