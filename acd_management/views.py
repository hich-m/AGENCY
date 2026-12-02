from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError

from .models import ACD, ACDTicket
from core.models import Ticket


@login_required
def acd_list_view(request):
    acds = ACD.objects.prefetch_related('ticket_allocations__ticket').all()
    return render(request, 'acd_management/acd_list.html', {'acds': acds})


@login_required
def acd_detail(request, acd_id):
    acd = get_object_or_404(ACD.objects.prefetch_related('ticket_allocations__ticket'), pk=acd_id)

    # Tickets eligible for allocation: Zone B or Zone A_ACD with remaining required amount
    all_tickets = Ticket.objects.filter(zone__in=[Ticket.Zone.B, Ticket.Zone.A_ACD]).prefetch_related('acd_allocations')
    eligible_tickets = [t for t in all_tickets if (t.remaining_acd_dzd or 0) > 0]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'allocate':
            ticket_number = request.POST.get('ticket_number')
            amount_allocated = request.POST.get('amount_allocated')

            try:
                ticket = Ticket.objects.get(ticket_number=ticket_number)
                alloc = ACDTicket(
                    acd=acd,
                    ticket=ticket,
                    amount_allocated=Decimal(amount_allocated)
                )
                alloc.full_clean()
                alloc.save()
                messages.success(request, f"Allocated {alloc.amount_allocated} DZD to ticket {ticket.ticket_number}.")
                return redirect('acd_detail', acd_id=acd.id)
            except Exception as e:
                messages.error(request, f"Allocation error: {e}")

    context = {
        'acd': acd,
        'eligible_tickets': eligible_tickets,
    }
    return render(request, 'acd_management/acd_detail.html', context)


@login_required
def acd_create(request):
    if request.method == 'POST':
        bank_name = request.POST.get('bank_name', '').strip()
        acd_ref = request.POST.get('acd_ref', '').strip()
        acd_date = request.POST.get('acd_date')
        currency = request.POST.get('currency', ACD.Currency.EUR)
        amount_devis = request.POST.get('amount_devis')
        taux_de_change = request.POST.get('taux_de_change')
        equiv_dinar = request.POST.get('equiv_dinar')
        notes = request.POST.get('notes', '').strip()

        try:
            devis = Decimal(amount_devis)
            rate = Decimal(taux_de_change)
            dinar = Decimal(equiv_dinar) if equiv_dinar else round(devis * rate, 2)

            acd = ACD(
                bank_name=bank_name,
                acd_ref=acd_ref,
                acd_date=acd_date,
                currency=currency,
                amount_devis=devis,
                taux_de_change=rate,
                equiv_dinar=dinar,
                notes=notes
            )
            acd.full_clean()
            acd.save()
            messages.success(request, f"Bank ACD {acd.acd_ref} ({acd.bank_name}) registered successfully!")
            return redirect('acd_detail', acd_id=acd.id)
        except Exception as e:
            messages.error(request, f"Error registering ACD: {e}")

    return render(request, 'acd_management/acd_create.html', {'currencies': ACD.Currency.choices})


@login_required
def acd_pending_tickets(request):
    """
    Corresponds directly to SQL view `v_ticket_acd_pending`:
    Lists all tickets in states AMOUNT_PENDING, MISSING, or PARTIAL.
    """
    tickets = Ticket.objects.select_related('airline', 'client').prefetch_related('segments', 'acd_allocations__acd').all()
    pending = [t for t in tickets if t.acd_state in ['AMOUNT_PENDING', 'MISSING', 'PARTIAL']]

    context = {
        'pending_tickets': pending,
    }
    return render(request, 'acd_management/acd_pending_tickets.html', context)
