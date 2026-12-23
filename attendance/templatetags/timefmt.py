from django import template

from attendance import timeutil

register = template.Library()
register.filter("clock", timeutil.clock)
register.filter("hours", timeutil.hours)
register.filter("duration", timeutil.duration)
