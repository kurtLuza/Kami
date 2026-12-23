from django.urls import path

from . import views

urlpatterns = [
    path("", views.attendance, name="attendance"),
    path("exceptions/", views.exceptions, name="exceptions"),
    path("payroll/", views.payroll, name="payroll"),
    path("payroll.csv", views.payroll_csv, name="payroll_csv"),
    path("punches/", views.punches, name="punches"),
    path("records/<int:pk>/decide/", views.decide, name="decide"),
    path("records/<int:pk>/adjust/", views.adjust, name="adjust"),
    path("records/<int:pk>/reopen/", views.reopen, name="reopen"),
    path("reset/", views.reset, name="reset"),
]
