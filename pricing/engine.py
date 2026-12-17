"""Deterministic dynamic pricing helpers. All money arithmetic uses Decimal."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from math import ceil
from django.conf import settings
from django.utils import timezone
from .models import EventFlag, PriceHistory, PricingRule

ONE = Decimal('1.00')
CENT = Decimal('0.01')

def clamp(value, low, high):
    return min(max(Decimal(value), Decimal(low)), Decimal(high))

def _matches(rule, *, at, demand_ratio, utilization_pct, lead_hours):
    c = rule.condition or {}
    if rule.factor == 'time':
        local = timezone.localtime(at)
        if c.get('months') and local.month not in [int(m) for m in c['months']]:
            return False
        if c.get('days') and local.weekday() not in [((int(d) + 6) % 7) for d in c['days']]:
            return False
        if c.get('hours'):
            hour = local.hour + local.minute / 60
            start, end = c['hours']
            if not (float(start) <= hour < float(end)):
                return False
        return True
    if rule.factor == 'demand':
        if demand_ratio is None: return False
        return (c.get('min') is None or demand_ratio >= float(c['min'])) and (c.get('max') is None or demand_ratio < float(c['max']))
    if rule.factor == 'utilization':
        if utilization_pct is None: return False
        return (c.get('min_pct') is None or utilization_pct >= float(c['min_pct'])) and (c.get('max_pct') is None or utilization_pct < float(c['max_pct']))
    if rule.factor == 'urgency':
        if c.get('hours_before_max') is not None and lead_hours <= float(c['hours_before_max']): return True
        if c.get('days_before_min') is not None and lead_hours >= float(c['days_before_min']) * 24: return True
        return not any(k in c for k in ('hours_before_max', 'days_before_min'))
    return False

def select_multipliers(listing, *, at=None, demand_ratio=None, utilization_pct=None, lead_hours=48):
    at = at or timezone.now()
    rules = PricingRule.objects.filter(active=True).filter(category__isnull=True) | PricingRule.objects.filter(active=True, category=listing.category)
    if listing.category == 'rooms':
        rules = rules.exclude(factor='time').union(rules.filter(factor='time', condition__has_key='months'))
    chosen = {}
    for rule in rules:
        if not _matches(rule, at=at, demand_ratio=demand_ratio, utilization_pct=utilization_pct, lead_hours=lead_hours):
            continue
        rank = (rule.category == listing.category, abs(rule.multiplier - ONE))
        if rule.factor not in chosen or rank > chosen[rule.factor][0]:
            chosen[rule.factor] = (rank, rule.multiplier, rule.name)
    result = {factor: (chosen[factor][1] if factor in chosen else ONE) for factor in ('time','demand','utilization','urgency')}
    return result, {factor: chosen[factor][2] for factor in chosen}

def demand_ratio_for(listing):
    from datetime import timedelta
    from django.db.models import Count
    from listings.models import SearchLog
    since = timezone.now() - timedelta(hours=24)
    n = SearchLog.objects.filter(city__iexact=listing.city, category=listing.category, searched_at__gte=since).count()
    if n < 5: return None
    active = max(1, listing.__class__.objects.filter(city__iexact=listing.city, category=listing.category, is_active=True).count())
    return n / active

def utilization_for(listing):
    from bookings.models import Booking
    now = timezone.now()
    if listing.created_at and listing.created_at > now - timedelta(days=7): return None
    start, end = now - timedelta(days=30), now
    duration = 0.0
    for b in Booking.objects.filter(listing=listing, status__in=['confirmed','completed'], start_at__lt=end, end_at__gt=start):
        duration += max(0.0, (min(b.end_at, end) - max(b.start_at, start)).total_seconds())
    return min(100.0, duration / (30 * 86400) * 100)

def event_multiplier(listing, at):
    events = EventFlag.objects.filter(city__iexact=listing.city, start_date__lte=timezone.localdate(at), end_date__gte=timezone.localdate(at)).order_by('-multiplier')
    return events.first().multiplier if events.exists() else ONE

def get_current_price(listing):
    now = timezone.now()
    if listing.price_locked:
        return listing.current_price
    if listing.price_updated_at and now - listing.price_updated_at < timedelta(minutes=settings.PRICE_REFRESH_MINUTES):
        return listing.current_price
    demand, utilization = demand_ratio_for(listing), utilization_for(listing)
    multipliers, names = select_multipliers(listing, at=now, demand_ratio=demand, utilization_pct=utilization)
    event = event_multiplier(listing, now)
    value = Decimal(listing.base_price)
    for m in multipliers.values(): value *= Decimal(m)
    value *= Decimal(event)
    value = clamp(value, listing.min_price, listing.max_price).quantize(CENT, rounding=ROUND_HALF_UP)
    old = listing.current_price
    if abs(value - old) >= CENT:
        listing.current_price = value
        listing.price_updated_at = now
        listing.save(update_fields=['current_price','price_updated_at','updated_at'])
        PriceHistory.objects.create(listing=listing, old_price=old, new_price=value, multipliers={**{k: str(v) for k,v in multipliers.items()}, 'event': str(event)}, reason=', '.join(names.values()))
    else:
        listing.price_updated_at = now
        listing.save(update_fields=['price_updated_at','updated_at'])
    return value

def quote(listing, start, end):
    if end <= start: raise ValueError('End time must be after start time.')
    duration_hours = Decimal(str((end - start).total_seconds())) / Decimal(3600)
    unit_hours = {'hour': Decimal(1), 'day': Decimal(24), 'month': Decimal(24 * 30)}[listing.price_unit]
    if listing.category == 'rooms' and listing.price_unit == 'month':
        units = max(1, (end.year - start.year) * 12 + end.month - start.month)
    else:
        units = max(1, int(ceil(duration_hours / unit_hours)))
    demand, utilization = demand_ratio_for(listing), utilization_for(listing)
    lead = max(0, (start - timezone.now()).total_seconds() / 3600)
    mults, names = select_multipliers(listing, at=start, demand_ratio=demand, utilization_pct=utilization, lead_hours=lead)
    event = event_multiplier(listing, start)
    if listing.price_locked:
        mults = {factor: ONE for factor in mults}
        event = ONE
        unit_price = Decimal(listing.current_price)
    else:
        unit_price = Decimal(listing.base_price)
        for m in mults.values(): unit_price *= Decimal(m)
        unit_price = clamp(unit_price * Decimal(event), listing.min_price, listing.max_price)
    unit_price = unit_price.quantize(CENT, rounding=ROUND_HALF_UP)
    return {'unit_price': unit_price, 'units': units, 'total': (unit_price * units).quantize(CENT), 'multipliers': {**{k: str(v) for k,v in mults.items()}, 'event': str(event)}, 'reason': ', '.join(names.values()) or 'Base price'}
