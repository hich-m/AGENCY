from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Ticket, TicketSegment, ACDList


def classify_ticket(ticket: Ticket, force: bool = False) -> str:
    """
    Implements rules R1-R5 and matches the MySQL stored procedure sp_classify_ticket:
    - R1: A ticket is classified as a whole by its first departure, never segment by segment.
    - R2: First departure outside Algeria (country_code != 'DZ'): Zone B.
    - R3: First departure in Algeria and every segment domestic: Zone C.
    - R4: First departure in Algeria, international:
          Zone A_ACD if any airport or country of the itinerary matches the active ACD list,
          otherwise Zone A.
    - R5: The ACD list holds airports and countries. A match on either triggers the requirement.
    """
    segments = list(ticket.segments.select_related('from_airport', 'to_airport').order_by('seq'))
    if not segments:
        raise ValidationError('Ticket has no segments: add its itinerary first.')

    if ticket.zone and not force:
        raise ValidationError(
            'Ticket is already classified (a ticket keeps its zone from issuance). Use force=True to override.'
        )

    first_segment = segments[0]
    first_departure_country = first_segment.from_airport.country_code

    if first_departure_country != 'DZ':
        zone = Ticket.Zone.B
    else:
        # Check if all segments are inside Algeria
        is_all_domestic = all(
            seg.from_airport.country_code == 'DZ' and seg.to_airport.country_code == 'DZ'
            for seg in segments
        )
        if is_all_domestic:
            zone = Ticket.Zone.C
        else:
            # International flight departing Algeria: check against active ACD list
            active_airport_triggers = set(
                ACDList.objects.filter(is_active=True, entry_type=ACDList.EntryType.AIRPORT).values_list('code', flat=True)
            )
            active_country_triggers = set(
                ACDList.objects.filter(is_active=True, entry_type=ACDList.EntryType.COUNTRY).values_list('code', flat=True)
            )

            has_match = False
            for seg in segments:
                from_code = seg.from_airport.iata_code
                to_code = seg.to_airport.iata_code
                from_cty = seg.from_airport.country_code
                to_cty = seg.to_airport.country_code

                if (from_code in active_airport_triggers or to_code in active_airport_triggers or
                        from_cty in active_country_triggers or to_cty in active_country_triggers):
                    has_match = True
                    break

            zone = Ticket.Zone.A_ACD if has_match else Ticket.Zone.A

    ticket.zone = zone
    # If not Zone A_ACD, the admin required amount is reset to None
    if zone != Ticket.Zone.A_ACD:
        ticket.acd_required_amount = None

    ticket.save(update_fields=['zone', 'acd_required_amount', 'updated_at'])
    return zone
