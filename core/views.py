from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Ticket, TicketSegment, Airline, Client, Airport, ACDList
from .services import classify_ticket
from adm_management.models import ADM, Payment
from acd_management.models import ACD


@login_required
def dashboard(request):
    adms = ADM.objects.select_related('airline', 'ticket').all()
    tickets = Ticket.objects.select_related('airline', 'client').prefetch_related('segments', 'acd_allocations').all()

    # KPI 1: Overdue ADMs
    overdue_adms = [adm for adm in adms if adm.is_overdue]

    # KPI 2: Total Agency Absorbed Losses
    total_absorbed = sum((adm.agency_absorbed for adm in adms), Decimal('0.00'))

    # KPI 3: Client Outstanding ADM Debt
    client_debt = sum((adm.remaining_from_client for adm in adms), Decimal('0.00'))

    # KPI 4: Pending ACDs (Missing, Partial, Amount Pending)
    pending_tickets = [t for t in tickets if t.acd_state in ['AMOUNT_PENDING', 'MISSING', 'PARTIAL']]

    # Recent ADMs
    recent_adms = adms[:5]

    context = {
        'total_adms_count': adms.count(),
        'overdue_count': len(overdue_adms),
        'overdue_adms': overdue_adms,
        'total_absorbed': total_absorbed,
        'client_debt': client_debt,
        'pending_tickets_count': len(pending_tickets),
        'pending_tickets': pending_tickets[:6],
        'recent_adms': recent_adms,
    }
    return render(request, 'core/dashboard.html', context)


@login_required
def ticket_list(request):
    zone_filter = request.GET.get('zone', '')
    acd_filter = request.GET.get('acd_state', '')

    tickets = Ticket.objects.select_related('airline', 'client').prefetch_related('segments', 'acd_allocations').all()

    if zone_filter:
        tickets = tickets.filter(zone=zone_filter)

    tickets_list = list(tickets)
    if acd_filter:
        tickets_list = [t for t in tickets_list if t.acd_state == acd_filter]

    context = {
        'tickets': tickets_list,
        'zone_filter': zone_filter,
        'acd_filter': acd_filter,
        'zones': Ticket.Zone.choices,
    }
    return render(request, 'core/ticket_list.html', context)


@login_required
def ticket_detail(request, ticket_number):
    ticket = get_object_or_404(Ticket.objects.select_related('airline', 'client').prefetch_related('segments__from_airport', 'segments__to_airport', 'adms', 'acd_allocations__acd'), ticket_number=ticket_number)
    airports = Airport.objects.all().order_by('iata_code')

    # Post actions: Add segment, classify, set Zone A_ACD amount
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_segment':
            from_code = request.POST.get('from_airport')
            to_code = request.POST.get('to_airport')
            next_seq = ticket.segments.count() + 1
            try:
                from_ap = Airport.objects.get(iata_code=from_code)
                to_ap = Airport.objects.get(iata_code=to_code)
                seg = TicketSegment(ticket=ticket, seq=next_seq, from_airport=from_ap, to_airport=to_ap)
                seg.full_clean()
                seg.save()
                messages.success(request, f"Segment {from_code} -> {to_code} added successfully.")
            except Exception as e:
                messages.error(request, f"Failed to add segment: {e}")
            return redirect('ticket_detail', ticket_number=ticket.ticket_number)

        elif action == 'classify':
            force = request.POST.get('force') == '1'
            try:
                zone = classify_ticket(ticket, force=force)
                messages.success(request, f"Ticket successfully classified into {ticket.get_zone_display()}!")
            except Exception as e:
                messages.error(request, f"Classification error: {e}")
            return redirect('ticket_detail', ticket_number=ticket.ticket_number)

        elif action == 'set_acd_amount':
            # Admin only
            if not request.user.is_superuser and not request.user.groups.filter(name='Admin').exists():
                messages.error(request, "Permission denied: Only Admin can enter Zone A ACD amounts.")
                return redirect('ticket_detail', ticket_number=ticket.ticket_number)

            amount_str = request.POST.get('acd_required_amount')
            try:
                ticket.acd_required_amount = Decimal(amount_str)
                ticket.full_clean()
                ticket.save(update_fields=['acd_required_amount'])
                messages.success(request, f"Zone A ACD amount set to {ticket.acd_required_amount} DZD.")
            except Exception as e:
                messages.error(request, f"Invalid amount: {e}")
            return redirect('ticket_detail', ticket_number=ticket.ticket_number)

    context = {
        'ticket': ticket,
        'airports': airports,
        'is_admin': request.user.is_superuser or request.user.groups.filter(name='Admin').exists(),
    }
    return render(request, 'core/ticket_detail.html', context)


@login_required
def ticket_create(request):
    airlines = Airline.objects.filter(is_active=True)
    clients = Client.objects.all()
    airports = Airport.objects.all().order_by('iata_code')

    if request.method == 'POST':
        ticket_number = request.POST.get('ticket_number', '').strip()
        airline_id = request.POST.get('airline_id')
        client_id = request.POST.get('client_id')
        passenger_name = request.POST.get('passenger_name', '').strip()
        pnr = request.POST.get('pnr', '').strip()
        issue_date = request.POST.get('issue_date')
        ticket_amount_dzd = request.POST.get('ticket_amount_dzd') or None
        issued_by = request.user.username

        from_airport_code = request.POST.get('from_airport')
        to_airport_code = request.POST.get('to_airport')

        try:
            with transaction.atomic():
                ticket = Ticket.objects.create(
                    ticket_number=ticket_number,
                    airline_id=airline_id,
                    client_id=client_id,
                    passenger_name=passenger_name,
                    pnr=pnr,
                    issue_date=issue_date,
                    ticket_amount_dzd=Decimal(ticket_amount_dzd) if ticket_amount_dzd else None,
                    issued_by=issued_by,
                )

                if from_airport_code and to_airport_code:
                    TicketSegment.objects.create(
                        ticket=ticket,
                        seq=1,
                        from_airport_id=from_airport_code,
                        to_airport_id=to_airport_code,
                    )
                    classify_ticket(ticket, force=True)

            messages.success(request, f"Ticket {ticket.ticket_number} created successfully!")
            return redirect('ticket_detail', ticket_number=ticket.ticket_number)
        except Exception as e:
            messages.error(request, f"Error creating ticket: {e}")

    context = {
        'airlines': airlines,
        'clients': clients,
        'airports': airports,
    }
    return render(request, 'core/ticket_create.html', context)


@login_required
def acd_list_manage(request):
    is_admin = request.user.is_superuser or request.user.groups.filter(name='Admin').exists()
    if not is_admin:
        messages.error(request, "Permission denied: Only Admin can access and manage the ACD Trigger List.")
        return redirect('dashboard')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'toggle':
            entry_id = request.POST.get('entry_id')
            entry = get_object_or_404(ACDList, pk=entry_id)
            entry.is_active = not entry.is_active
            entry.save(update_fields=['is_active'])
            messages.success(request, f"Entry {entry.code} status updated to {'Active' if entry.is_active else 'Inactive'}.")
        elif action == 'add':
            entry_type = request.POST.get('entry_type')
            code = request.POST.get('code', '').strip().upper()
            try:
                entry = ACDList(entry_type=entry_type, code=code, is_active=True)
                entry.full_clean()
                entry.save()
                messages.success(request, f"Added {entry_type} {code} to ACD Trigger List.")
            except Exception as e:
                messages.error(request, f"Error adding trigger entry: {e}")
        return redirect('acd_list_manage')

    entries = ACDList.objects.all().order_by('entry_type', 'code')
    return render(request, 'core/acd_list_manage.html', {'entries': entries})
