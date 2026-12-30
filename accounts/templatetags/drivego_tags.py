from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def inr(value) -> str:
    """Format a number using Indian numbering grouping (e.g., 125000 -> ₹1,25,000)."""
    if value is None or value == '':
        return '₹0'
    try:
        amount = int(round(Decimal(str(value))))
    except (InvalidOperation, ValueError, TypeError):
        return f'₹{value}'

    sign = '-' if amount < 0 else ''
    s = str(abs(amount))
    if len(s) <= 3:
        return f'{sign}₹{s}'
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"{sign}₹{','.join(groups)},{last3}"


@register.filter
def status_badge_class(status: str) -> str:
    mapping = {
        'Confirmed': 'badge-success',
        'Completed': 'badge-info',
        'Pending': 'badge-warning',
        'Cancelled': 'badge-danger',
        'Open': 'badge-warning',
        'In Progress': 'badge-info',
        'Resolved': 'badge-success',
    }
    return mapping.get(status, 'badge-neutral')


@register.simple_tag(takes_context=True)
def query_replace(context, **kwargs) -> str:
    query = context['request'].GET.copy()
    for key, value in kwargs.items():
        if value is None or value == '':
            query.pop(key, None)
        else:
            query[key] = value
    return query.urlencode()
