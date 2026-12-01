from django import forms
from django.utils import timezone

from .models import VisitRecord


class VisitRecordCreateForm(forms.ModelForm):
    class Meta:
        model = VisitRecord
        fields = [
            "chief_complaint",
            "history_of_present_illness",
            "examination_findings",
            "diagnosis",
            "treatment_plan",
            "medications_prescribed",
            "follow_up_instructions",
            "doctor_notes",
            "is_confidential",
        ]
        widgets = {
            "chief_complaint": forms.Textarea(attrs={"rows": 2}),
            "history_of_present_illness": forms.Textarea(attrs={"rows": 3}),
            "examination_findings": forms.Textarea(attrs={"rows": 3}),
            "diagnosis": forms.Textarea(attrs={"rows": 2}),
            "treatment_plan": forms.Textarea(attrs={"rows": 3}),
            "medications_prescribed": forms.Textarea(attrs={"rows": 3}),
            "follow_up_instructions": forms.Textarea(attrs={"rows": 2}),
            "doctor_notes": forms.Textarea(attrs={"rows": 2}),
        }
