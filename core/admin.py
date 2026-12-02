from django.contrib import admin
from .models import Airline, Client, Airport, ACDList, Ticket, TicketSegment


class TicketSegmentInline(admin.TabularInline):
    model = TicketSegment
    extra = 1


@admin.register(Airline)
class AirlineAdmin(admin.ModelAdmin):
    list_display = ('iata_code', 'numeric_code', 'name', 'is_active', 'created_at')
    search_fields = ('iata_code', 'numeric_code', 'name')
    list_filter = ('is_active',)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('name', 'client_type', 'phone', 'email', 'created_at')
    search_fields = ('name', 'email', 'phone')
    list_filter = ('client_type',)


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ('iata_code', 'name', 'city', 'country_code')
    search_fields = ('iata_code', 'name', 'city', 'country_code')
    list_filter = ('country_code',)


@admin.register(ACDList)
class ACDListAdmin(admin.ModelAdmin):
    list_display = ('entry_type', 'code', 'is_active', 'updated_at')
    search_fields = ('code',)
    list_filter = ('entry_type', 'is_active')


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_number', 'airline', 'passenger_name', 'zone', 'ticket_amount_dzd', 'acd_state', 'issue_date')
    search_fields = ('ticket_number', 'passenger_name', 'pnr')
    list_filter = ('zone', 'airline', 'issue_date')
    inlines = [TicketSegmentInline]
