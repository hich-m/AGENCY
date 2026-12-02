from django.contrib import admin
from .models import ACD, ACDTicket


class ACDTicketInline(admin.TabularInline):
    model = ACDTicket
    extra = 0


@admin.register(ACD)
class ACDAdmin(admin.ModelAdmin):
    list_display = (
        'bank_name', 'acd_ref', 'acd_date', 'currency', 'amount_devis',
        'taux_de_change', 'equiv_dinar', 'allocated_dzd', 'remaining_dzd', 'nb_tickets'
    )
    list_filter = ('currency', 'bank_name', 'acd_date')
    search_fields = ('bank_name', 'acd_ref', 'notes')
    inlines = [ACDTicketInline]


@admin.register(ACDTicket)
class ACDTicketAdmin(admin.ModelAdmin):
    list_display = ('acd', 'ticket', 'amount_allocated', 'created_at')
    search_fields = ('ticket__ticket_number', 'acd__acd_ref')
