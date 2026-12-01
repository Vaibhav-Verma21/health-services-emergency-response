from django.urls import path

from . import api_views

urlpatterns = [
    path("", api_views.QueueListAPIView.as_view(), name="api_queue_list"),
    path("status/", api_views.QueueStatusPublicAPIView.as_view(), name="api_queue_status"),
    path("tokens/", api_views.QueueTokenIssueAPIView.as_view(), name="api_queue_tokens"),
]
