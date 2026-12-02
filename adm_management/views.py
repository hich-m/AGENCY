from decimal import Decimal
from datetime import date
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import ADM, ADMDispute, Payment, ADMPayment
from core.models import Airline, Ticket, Client


@login_required
def adm_list(request):
    status_filter = request.GET.get('status', '')
    resp_filter = request.GET.get('responsibility', '')
    overdue_only = request.GET.get('overdue') == '1'

    adms = ADM.objects.select_related('airline', 'ticket', 'ticket__client').prefetch_related('payment_allocations__payment').all()

    if status_filter:
        adms = adms.filter(status=status_filter)
    if resp_filter:
        adms = adms.filter(responsibility=resp_filter)

    adms_list = list(adms)
    if overdue_only:
        adms_list = [a for a in adms_list if a.is_overdue]

    context = {
        'adms': adms_list,
        'status_filter': status_filter,
        'resp_filter': resp_filter,
        'overdue_only': overdue_only,
        'statuses': ADM.Status.choices,
        'responsibilities': ADM.Responsibility.choices,
    }
    return render(request, 'adm_management/adm_list.html', context)


@login_required
def adm_detail(request, adm_id):
    adm = get_object_or_404(
        ADM.objects.select_related('airline', 'ticket', 'ticket__client').prefetch_related(
            'disputes', 'payment_allocations__payment'
        ),
        pk=adm_id
    )

    # Payments eligible for allocation
    eligible_airline_payments = Payment.objects.filter(
        direction=Payment.Direction.TO_AIRLINE,
        airline=adm.airline
    ).order_by('-payment_date')
    eligible_airline_payments = [p for p in eligible_airline_payments if p.remaining_amount > 0]

    eligible_client_payments = Payment.objects.filter(
        direction=Payment.Direction.FROM_CLIENT,
        client=adm.ticket.client
    ).order_by('-payment_date')
    eligible_client_payments = [p for p in eligible_client_payments if p.remaining_amount > 0]

    context = {
        'adm': adm,
        'eligible_airline_payments': eligible_airline_payments,
        'eligible_client_payments': eligible_client_payments,
    }
    return render(request, 'adm_management/adm_detail.html', context)


@login_required
def adm_create(request):
    tickets = Ticket.objects.select_related('airline', 'client').all()

    if request.method == 'POST':
        ticket_number = request.POST.get('ticket_number')
        airline_adm_ref = request.POST.get('airline_adm_ref', '').strip()
        adm_number = request.POST.get('adm_number', '').strip() or None
        adm_type = request.POST.get('adm_type')
        currency = request.POST.get('currency', 'EUR')
        amount_declared = request.POST.get('amount_declared')
        responsibility = request.POST.get('responsibility', ADM.Responsibility.UNDETERMINED)
        amount_charged_client = request.POST.get('amount_charged_client') or '0.00'
        issue_date = request.POST.get('issue_date')
        received_date = request.POST.get('received_date')
        payment_due_date = request.POST.get('payment_due_date') or None
        explanation = request.POST.get('explanation', '').strip()

        try:
            ticket = Ticket.objects.get(ticket_number=ticket_number)
            adm = ADM(
                ticket=ticket,
                airline=ticket.airline,
                airline_adm_ref=airline_adm_ref,
                adm_number=adm_number,
                adm_type=adm_type,
                currency=currency,
                amount_declared=Decimal(amount_declared),
                responsibility=responsibility,
                amount_charged_client=Decimal(amount_charged_client),
                issue_date=issue_date,
                received_date=received_date,
                payment_due_date=payment_due_date,
                explanation=explanation,
                status=ADM.Status.RECEIVED
            )
            adm.full_clean()
            adm.save()
            messages.success(request, f"ADM {adm.airline_adm_ref} registered successfully!")
            return redirect('adm_detail', adm_id=adm.id)
        except Exception as e:
            messages.error(request, f"Error registering ADM: {e}")

    context = {
        'tickets': tickets,
        'adm_types': ADM.ADMType.choices,
        'responsibilities': ADM.Responsibility.choices,
    }
    return render(request, 'adm_management/adm_create.html', context)


@login_required
def adm_dispute_create(request, adm_id):
    adm = get_object_or_404(ADM, pk=adm_id)

    if request.method == 'POST':
        opened_date = request.POST.get('opened_date') or date.today().isoformat()
        deadline_date = request.POST.get('deadline_date') or None
        reason = request.POST.get('reason', '').strip()
        outcome = request.POST.get('outcome', ADMDispute.Outcome.PENDING)
        amount_accepted = request.POST.get('amount_accepted') or None
        closed_date = request.POST.get('closed_date') or None

        try:
            dispute = ADMDispute(
                adm=adm,
                opened_date=opened_date,
                deadline_date=deadline_date,
                reason=reason,
                outcome=outcome,
                amount_accepted=Decimal(amount_accepted) if amount_accepted else None,
                closed_date=closed_date
            )
            dispute.full_clean()
            dispute.save()
            messages.success(request, f"Dispute logged successfully. ADM status updated.")
        except Exception as e:
            messages.error(request, f"Error filing dispute: {e}")

    return redirect('adm_detail', adm_id=adm.id)


@login_required
def adm_payment_allocate(request, adm_id):
    adm = get_object_or_404(ADM, pk=adm_id)

    if request.method == 'POST':
        payment_id = request.POST.get('payment_id')
        amount_allocated = request.POST.get('amount_allocated')
        amount_applied = request.POST.get('amount_applied') or None

        try:
            payment = Payment.objects.get(pk=payment_id)
            alloc = ADMPayment(
                adm=adm,
                payment=payment,
                amount_allocated=Decimal(amount_allocated),
                amount_applied=Decimal(amount_applied) if amount_applied else None
            )
            alloc.full_clean()
            alloc.save()
            messages.success(request, f"Allocated {alloc.amount_allocated} {adm.currency} from payment {payment.payment_ref or payment.id}.")
        except Exception as e:
            messages.error(request, f"Allocation rejected: {e}")

    return redirect('adm_detail', adm_id=adm.id)


@login_required
def payment_list(request):
    payments = Payment.objects.select_related('airline', 'client').prefetch_related('adm_allocations__adm').all()
    return render(request, 'adm_management/payment_list.html', {'payments': payments})


@login_required
def payment_create(request):
    airlines = Airline.objects.filter(is_active=True)
    clients = Client.objects.all()

    if request.method == 'POST':
        direction = request.POST.get('direction')
        airline_id = request.POST.get('airline_id') or None
        client_id = request.POST.get('client_id') or None
        bank_name = request.POST.get('bank_name', '').strip()
        payment_ref = request.POST.get('payment_ref', '').strip()
        payment_date = request.POST.get('payment_date')
        amount = request.POST.get('amount')
        currency = request.POST.get('currency', 'EUR')
        method = request.POST.get('method', Payment.Method.TRANSFER)
        notes = request.POST.get('notes', '').strip()

        try:
            payment = Payment(
                direction=direction,
                airline_id=airline_id,
                client_id=client_id,
                bank_name=bank_name,
                payment_ref=payment_ref,
                payment_date=payment_date,
                amount=Decimal(amount),
                currency=currency,
                method=method,
                notes=notes
            )
            payment.full_clean()
            payment.save()
            messages.success(request, f"Payment registered successfully!")
            return redirect('payment_list')
        except Exception as e:
            messages.error(request, f"Error recording payment: {e}")

    context = {
        'airlines': airlines,
        'clients': clients,
        'directions': Payment.Direction.choices,
        'methods': Payment.Method.choices,
    }
    return render(request, 'adm_management/payment_create.html', context)
