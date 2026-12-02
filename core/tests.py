from decimal import Decimal
from datetime import date
from django.test import TestCase
from django.core.exceptions import ValidationError
from core.models import Airline, Client, Airport, ACDList, Ticket, TicketSegment
from core.services import classify_ticket


class TicketClassificationRulesTest(TestCase):
    def setUp(self):
        self.airline = Airline.objects.create(name="Air France", iata_code="AF", numeric_code="057")
        self.client = Client.objects.create(name="Test Client", client_type=Client.ClientType.INDIVIDUAL)
        self.alg = Airport.objects.create(iata_code="ALG", name="Algiers", country_code="DZ")
        self.adr = Airport.objects.create(iata_code="ADR", name="Adrar", country_code="DZ")
        self.cdg = Airport.objects.create(iata_code="CDG", name="Paris", country_code="FR")
        self.jfk = Airport.objects.create(iata_code="JFK", name="New York", country_code="US")

    def test_rule_r2_first_departure_outside_algeria_is_zone_b(self):
        """R2: First departure outside Algeria -> Zone B, ACD for full ticket price"""
        t = Ticket.objects.create(
            ticket_number="0571000000001",
            airline=self.airline,
            client=self.client,
            passenger_name="TEST/PAX",
            issue_date=date.today(),
            ticket_amount_dzd=Decimal("50000.00")
        )
        TicketSegment.objects.create(ticket=t, seq=1, from_airport=self.cdg, to_airport=self.alg)
        zone = classify_ticket(t)
        self.assertEqual(zone, Ticket.Zone.B)
        self.assertTrue(t.is_acd_required)
        self.assertEqual(t.required_amount_dzd, Decimal("50000.00"))

    def test_rule_r3_domestic_all_segments_is_zone_c(self):
        """R3: First departure in Algeria and all segments domestic -> Zone C, No ACD"""
        t = Ticket.objects.create(
            ticket_number="0571000000002",
            airline=self.airline,
            client=self.client,
            passenger_name="TEST/PAX",
            issue_date=date.today(),
            ticket_amount_dzd=Decimal("15000.00")
        )
        TicketSegment.objects.create(ticket=t, seq=1, from_airport=self.alg, to_airport=self.adr)
        zone = classify_ticket(t)
        self.assertEqual(zone, Ticket.Zone.C)
        self.assertFalse(t.is_acd_required)
        self.assertEqual(t.acd_state, "NOT_REQUIRED")

    def test_rule_r4_international_from_algeria_zone_a_vs_a_acd(self):
        """R4 & R5: Outbound international without match is Zone A; with match is Zone A_ACD"""
        # Ticket without trigger match -> Zone A
        t_a = Ticket.objects.create(
            ticket_number="0571000000003",
            airline=self.airline,
            client=self.client,
            passenger_name="TEST/PAX",
            issue_date=date.today(),
            ticket_amount_dzd=Decimal("60000.00")
        )
        TicketSegment.objects.create(ticket=t_a, seq=1, from_airport=self.alg, to_airport=self.cdg)
        zone_a = classify_ticket(t_a)
        self.assertEqual(zone_a, Ticket.Zone.A)
        self.assertFalse(t_a.is_acd_required)
        self.assertEqual(t_a.acd_state, "NOT_REQUIRED")

        # Now add ACDList trigger for JFK
        ACDList.objects.create(entry_type=ACDList.EntryType.AIRPORT, code="JFK")

        # Ticket touching JFK -> Zone A_ACD
        t_acd = Ticket.objects.create(
            ticket_number="0571000000004",
            airline=self.airline,
            client=self.client,
            passenger_name="TEST/PAX",
            issue_date=date.today(),
            ticket_amount_dzd=Decimal("120000.00")
        )
        TicketSegment.objects.create(ticket=t_acd, seq=1, from_airport=self.alg, to_airport=self.cdg)
        TicketSegment.objects.create(ticket=t_acd, seq=2, from_airport=self.cdg, to_airport=self.jfk)
        zone_acd = classify_ticket(t_acd)
        self.assertEqual(zone_acd, Ticket.Zone.A_ACD)
        self.assertTrue(t_acd.is_acd_required)
        # Without admin entering amount -> AMOUNT_PENDING
        self.assertEqual(t_acd.acd_state, "AMOUNT_PENDING")

        # Once admin enters amount
        t_acd.acd_required_amount = Decimal("80000.00")
        t_acd.save()
        self.assertEqual(t_acd.acd_state, "MISSING")


class ViewIntegrationTest(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User, Group
        self.admin_user = User.objects.create_superuser("admin_test", "admin@test.dz", "pass123")
        admin_group, _ = Group.objects.get_or_create(name="Admin")
        self.admin_user.groups.add(admin_group)

    def test_all_views_status_200(self):
        self.client.login(username="admin_test", password="pass123")
        endpoints = [
            '/',
            '/tickets/',
            '/tickets/new/',
            '/acd-list/',
            '/adms/',
            '/adms/new/',
            '/payments/',
            '/payments/new/',
            '/acds/',
            '/acds/new/',
            '/acds/pending-tickets/',
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Endpoint {url} failed with status {response.status_code}")

