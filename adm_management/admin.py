from django.contrib import admin
from .models import ADM, ADMDispute, Payment, ADMPayment


class ADMDisputeInline(admin.StackedInline):
    model = ADMDispute
    extra = 0


class ADMPaymentInline(admin.TabularInline):
    model = ADMPayment
    extra = 0


@admin.register(ADM)
class ADMAdmin(admin.ModelAdmin):
    list_display = (
        'airline_adm_ref', 'airline', 'ticket', 'status', 'currency',
        'amount_due_airline', 'amount_charged_client', 'responsibility',
        'is_overdue', 'days_overdue', 'issue_date'
    )
    list_filter = ('status', 'responsibility', 'airline', 'currency')
    search_fields = ('airline_adm_ref', 'adm_number', 'ticket__ticket_number', 'ticket__passenger_name')
    inlines = [ADMDisputeInline, ADMPaymentInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'direction', 'amount', 'currency', 'method', 'bank_name', 'payment_ref', 'payment_date', 'remaining_amount')
    list_filter = ('direction', 'currency', 'method', 'payment_date')
    search_fields = ('payment_ref', 'bank_name', 'notes')


@admin.register(ADMDispute)
class ADMDisputeAdmin(admin.ModelAdmin):
    list_display = ('adm', 'outcome', 'opened_date', 'deadline_date', 'closed_date', 'amount_accepted')
    list_filter = ('outcome', 'opened_date')


@admin.register(ADMPayment)
class ADMPaymentAdmin(admin.ModelAdmin):
    list_display = ('adm', 'payment', 'amount_allocated', 'amount_applied', 'created_at')
