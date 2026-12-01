from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from .models import Notification
from .services import mark_all_read


class NotificationListView(LoginRequiredMixin, View):
    template_name = "notifications/list.html"

    def get(self, request):
        notifications = Notification.objects.filter(recipient=request.user)[:60]
        return render(request, self.template_name, {"notifications": notifications})

    def post(self, request):
        if request.POST.get("action") == "mark_all_read":
            mark_all_read(user=request.user)
        return redirect("notifications:list")
