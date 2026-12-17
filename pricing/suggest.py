"""Owner-facing monthly starting-price suggestions for homes."""
from decimal import Decimal, ROUND_HALF_UP

CITY_BASELINES = {
    'default': {'pg': 6000, 'room': 5000, '1': 9000, '2': 14000, '3': 20000},
    'indore': {'pg': 6000, 'room': 5000, '1': 9000, '2': 14000, '3': 20000},
    'bhopal': {'pg': 5500, 'room': 4500, '1': 8000, '2': 12500, '3': 18000},
}
TYPICAL_AREA = {1: 600, 2: 900, 3: 1300}
AMENITY_PREMIUMS = {'pool': 12, 'gym': 6, 'lift': 4, 'ac': 5, 'security': 3, 'power backup': 3}

def suggest_base_price(city, property_type, bedrooms=0, bathrooms=0, area_sqft=0, furnishing='unfurnished', amenities=None):
    key = str(property_type or '').lower()
    count = max(1, int(bedrooms or 1))
    base_key = 'pg' if key == 'pg' else ('room' if key == 'room' else str(min(count, 3)))
    baseline = Decimal(str(CITY_BASELINES.get(str(city or '').strip().lower(), CITY_BASELINES['default'])[base_key]))
    lines = [f'{city or "Default"} monthly baseline: ₹{baseline:,.0f} for {base_key.upper() if base_key in ("pg", "room") else base_key + "BHK"}.']
    amount = baseline
    furnishing_factor = {'semi': Decimal('1.10'), 'furnished': Decimal('1.25')}.get(furnishing, Decimal('1.00'))
    if furnishing_factor != 1:
        amount *= furnishing_factor
        lines.append(f'{furnishing.title()} furnishing: ×{furnishing_factor:.2f}.')
    if area_sqft and key == 'flat':
        typical = Decimal(TYPICAL_AREA[min(count, 3)])
        delta = max(Decimal('-.15'), min(Decimal('.15'), (Decimal(str(area_sqft)) - typical) / typical * Decimal('.15')))
        amount *= 1 + delta
        if delta:
            lines.append(f'Area ({int(area_sqft)} sq ft vs {typical:.0f} typical): {delta:+.0%}.')
    premium = Decimal('0')
    selected = {str(x).strip().lower().replace('_', ' ') for x in (amenities or [])}
    for name, pct in AMENITY_PREMIUMS.items():
        if name in selected:
            premium += Decimal(pct) / 100
    premium = min(premium, Decimal('.30'))
    if premium:
        amount *= 1 + premium
        lines.append(f'Amenities: +{premium:.0%} total (capped at 30%).')
    lines.append(f'Suggested monthly base: ₹{amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP):,.0f}.')
    return amount.quantize(Decimal('1'), rounding=ROUND_HALF_UP), lines
