from decimal import Decimal
from datetime import date
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group, Permission
from core.models import Airline, Client, Airport, ACDList, Ticket, TicketSegment
from core.services import classify_ticket
from adm_management.models import ADM, ADMDispute, Payment, ADMPayment
from acd_management.models import ACD, ACDTicket


class Command(BaseCommand):
    help = "Populate database with default roles, users, and official spec test dataset"

    def handle(self, *args, **options):
        self.stdout.write("Setting up roles and users...")

        # Groups
        admin_group, _ = Group.objects.get_or_create(name="Admin")
        agent_group, _ = Group.objects.get_or_create(name="Agent")
        manager_group, _ = Group.objects.get_or_create(name="Manager")

        # Superuser / Admin
        if not User.objects.filter(username="admin").exists():
            admin_user = User.objects.create_superuser("admin", "admin@travelagency.dz", "admin123")
            admin_user.first_name = "Super"
            admin_user.last_name = "Admin"
            admin_user.save()
            admin_user.groups.add(admin_group)
            self.stdout.write("  Created superuser: admin / admin123")

        # Agent user
        if not User.objects.filter(username="agent_samira").exists():
            agent_user = User.objects.create_user("agent_samira", "samira@travelagency.dz", "agent123")
            agent_user.first_name = "Samira"
            agent_user.last_name = "Bouzid"
            agent_user.save()
            agent_user.groups.add(agent_group)
            self.stdout.write("  Created agent: agent_samira / agent123")

        # Manager user
        if not User.objects.filter(username="manager_karim").exists():
            mgr_user = User.objects.create_user("manager_karim", "karim@travelagency.dz", "manager123")
            mgr_user.first_name = "Karim"
            mgr_user.last_name = "Amrani"
            mgr_user.save()
            mgr_user.groups.add(manager_group)
            self.stdout.write("  Created manager: manager_karim / manager123")

        self.stdout.write("Seeding Reference Data...")

        # Airlines
        af, _ = Airline.objects.get_or_create(name="Air France", iata_code="AF", numeric_code="057")
        lh, _ = Airline.objects.get_or_create(name="Lufthansa", iata_code="LH", numeric_code="220")
        ah, _ = Airline.objects.get_or_create(name="Air Algerie", iata_code="AH", numeric_code="124")

        # Clients
        client1, _ = Client.objects.get_or_create(
            name="Ahmed Benali",
            defaults={"email": "ahmed.benali@example.com", "phone": "+213550000001", "client_type": Client.ClientType.INDIVIDUAL}
        )
        client2, _ = Client.objects.get_or_create(
            name="Kabylie Tours SARL",
            defaults={"email": "contact@kabylietours.example", "phone": "+213550000002", "client_type": Client.ClientType.CORPORATE}
        )

        # Airports
        airports_data = [
            ("ALG", "Houari Boumediene", "Alger", "DZ"),
            ("ADR", "Touat-Cheikh Sidi Mohamed Belkebir", "Adrar", "DZ"),
            ("ORN", "Ahmed Ben Bella", "Oran", "DZ"),
            ("CDG", "Charles de Gaulle", "Paris", "FR"),
            ("BCN", "Barcelona-El Prat", "Barcelone", "ES"),
            ("FRA", "Frankfurt am Main", "Francfort", "DE"),
            ("JFK", "John F. Kennedy", "New York", "US"),
        ]
        for code, name, city, cty in airports_data:
            Airport.objects.get_or_create(iata_code=code, defaults={"name": name, "city": city, "country_code": cty})

        # ACD Trigger List
        ACDList.objects.get_or_create(entry_type=ACDList.EntryType.COUNTRY, code="US")
        ACDList.objects.get_or_create(entry_type=ACDList.EntryType.AIRPORT, code="JFK")

        self.stdout.write("Seeding Tickets & Itineraries...")
        tickets_info = [
            ("0572100000001", af, client1, "BENALI/AHMED", "XK4T2P", date(2026, 8, 10), "agent_samira", Decimal("85000.00")),
            ("2201234500002", lh, client2, "KACI/LYES", "LM9Q7R", date(2026, 8, 15), "agent_karim", Decimal("70000.00")),
            ("1240000000003", ah, client1, "BENALI/AHMED", "AD3F1K", date(2026, 8, 12), "agent_samira", Decimal("12000.00")),
            ("0572100000004", af, client2, "KACI/LYES", "PR7C2B", date(2026, 8, 12), "agent_karim", Decimal("60000.00")),
            ("0572100000005", af, client1, "BENALI/AHMED", "NY9K4D", date(2026, 8, 13), "agent_samira", Decimal("120000.00")),
            ("0572100000006", af, client2, "KACI/LYES", "RT2M8Z", date(2026, 8, 14), "agent_karim", Decimal("10000.00")),
        ]

        ticket_objs = {}
        for num, airline, client, pax, pnr, dt, by, amt in tickets_info:
            t, _ = Ticket.objects.get_or_create(
                ticket_number=num,
                defaults={
                    "airline": airline,
                    "client": client,
                    "passenger_name": pax,
                    "pnr": pnr,
                    "issue_date": dt,
                    "issued_by": by,
                    "ticket_amount_dzd": amt,
                }
            )
            ticket_objs[num] = t

        # Segments
        segments_data = [
            ("0572100000001", 1, "ALG", "CDG"),
            ("0572100000001", 2, "CDG", "ALG"),
            ("2201234500002", 1, "FRA", "ALG"),
            ("1240000000003", 1, "ALG", "ADR"),
            ("0572100000004", 1, "ALG", "CDG"),
            ("0572100000005", 1, "ALG", "CDG"),
            ("0572100000005", 2, "CDG", "JFK"),
            ("0572100000006", 1, "CDG", "ALG"),
        ]
        for tnum, seq, dep, arr in segments_data:
            TicketSegment.objects.get_or_create(
                ticket=ticket_objs[tnum],
                seq=seq,
                defaults={"from_airport_id": dep, "to_airport_id": arr}
            )

        # Classify tickets
        for t in ticket_objs.values():
            classify_ticket(t, force=True)

        # Admin enters required ACD amount for ticket 5 (Zone A_ACD)
        t5 = ticket_objs["0572100000005"]
        t5.acd_required_amount = Decimal("95000.00")
        t5.save()

        self.stdout.write("Seeding ADMs and Disputes...")
        # ADM 1
        adm1, _ = ADM.objects.get_or_create(
            airline=af,
            airline_adm_ref="AF-ADM-884512",
            defaults={
                "adm_number": "INV-2026-0042",
                "ticket": ticket_objs["0572100000001"],
                "adm_type": ADM.ADMType.REFUND_ERROR,
                "explanation": "Refund processed without applying the fare-rule penalty",
                "currency": "EUR",
                "amount_declared": Decimal("250.00"),
                "amount_final": None,
                "amount_charged_client": Decimal("250.00"),
                "responsibility": ADM.Responsibility.CLIENT,
                "status": ADM.Status.ACCEPTED,
                "issue_date": date(2026, 9, 20),
                "received_date": date(2026, 9, 22),
                "payment_due_date": date(2026, 10, 22),
            }
        )

        # ADM 2
        adm2, _ = ADM.objects.get_or_create(
            airline=lh,
            airline_adm_ref="LH-ADM-10077",
            defaults={
                "ticket": ticket_objs["2201234500002"],
                "adm_type": ADM.ADMType.BOOKING_ERROR,
                "explanation": "Wrong fare basis used at booking",
                "currency": "EUR",
                "amount_declared": Decimal("180.00"),
                "amount_final": Decimal("120.00"),
                "amount_charged_client": Decimal("0.00"),
                "responsibility": ADM.Responsibility.AGENCY,
                "status": ADM.Status.ACCEPTED,
                "issue_date": date(2026, 9, 25),
                "received_date": date(2026, 9, 26),
                "payment_due_date": date(2026, 10, 26),
            }
        )
        ADMDispute.objects.get_or_create(
            adm=adm2,
            opened_date=date(2026, 9, 27),
            defaults={
                "deadline_date": date(2026, 10, 10),
                "reason": "Fare basis was valid at the time of issue",
                "outcome": ADMDispute.Outcome.PARTIAL,
                "amount_accepted": Decimal("120.00"),
                "closed_date": date(2026, 10, 5),
            }
        )

        self.stdout.write("Seeding Payments and Allocations...")
        pay1, _ = Payment.objects.get_or_create(
            direction=Payment.Direction.TO_AIRLINE,
            bank_name="BNA",
            payment_ref="TRF-77821",
            defaults={
                "airline": af,
                "payment_date": date(2026, 10, 1),
                "amount": Decimal("250.00"),
                "currency": "EUR",
                "method": Payment.Method.TRANSFER,
            }
        )
        pay2, _ = Payment.objects.get_or_create(
            direction=Payment.Direction.FROM_CLIENT,
            bank_name="CPA",
            payment_ref="CHQ-10492",
            defaults={
                "client": client1,
                "payment_date": date(2026, 10, 3),
                "amount": Decimal("30000.00"),
                "currency": "DZD",
                "method": Payment.Method.CHEQUE,
            }
        )

        ADMPayment.objects.get_or_create(
            adm=adm1,
            payment=pay1,
            defaults={"amount_allocated": Decimal("250.00"), "amount_applied": None}
        )
        ADMPayment.objects.get_or_create(
            adm=adm1,
            payment=pay2,
            defaults={"amount_allocated": Decimal("150.00"), "amount_applied": Decimal("30000.00")}
        )

        self.stdout.write("Seeding Bank ACD Documents and Allocations...")
        acd1, _ = ACD.objects.get_or_create(
            bank_name="BNA",
            acd_ref="ACD-0101",
            acd_date=date(2026, 8, 16),
            defaults={
                "currency": ACD.Currency.EUR,
                "amount_devis": Decimal("500.00"),
                "taux_de_change": Decimal("150.250000"),
                "equiv_dinar": Decimal("75125.00"),
            }
        )
        acd2, _ = ACD.objects.get_or_create(
            bank_name="CPA",
            acd_ref="ACD-0101",
            acd_date=date(2026, 8, 20),
            defaults={
                "currency": ACD.Currency.USD,
                "amount_devis": Decimal("50.00"),
                "taux_de_change": Decimal("135.000000"),
                "equiv_dinar": Decimal("6750.00"),
            }
        )

        ACDTicket.objects.get_or_create(
            acd=acd1,
            ticket=ticket_objs["2201234500002"],
            defaults={"amount_allocated": Decimal("70000.00")}
        )
        ACDTicket.objects.get_or_create(
            acd=acd1,
            ticket=ticket_objs["0572100000006"],
            defaults={"amount_allocated": Decimal("5125.00")}
        )
        ACDTicket.objects.get_or_create(
            acd=acd2,
            ticket=ticket_objs["0572100000006"],
            defaults={"amount_allocated": Decimal("2000.00")}
        )

        self.stdout.write(self.style.SUCCESS("Database seeded successfully with all sample data!"))
