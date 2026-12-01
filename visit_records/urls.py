from django.urls import path
from . import views

app_name = "visit_records"

urlpatterns = [
    path("", views.VisitRecordListView.as_view(), name="list"),
    path("create/", views.CreateVisitRecordView.as_view(), name="create"),
    path("<uuid:pk>/", views.VisitRecordDetailView.as_view(), name="detail"),
]
