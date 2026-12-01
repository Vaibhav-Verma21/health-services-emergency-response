from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import User, UserProfile, UserRole


class CampusAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(attrs={"class": "input-field", "placeholder": "Username or campus ID", "autofocus": True})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "input-field", "placeholder": "Password"})
    )


class ProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    phone = forms.CharField(max_length=20, required=False)

    class Meta:
        model = UserProfile
        fields = [
            "campus_id_number",
            "department_or_hostel",
            "emergency_contact_name",
            "emergency_contact_phone",
            "preferred_language",
        ]

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if self.user:
            self.fields["first_name"].initial = self.user.first_name
            self.fields["last_name"].initial = self.user.last_name
            self.fields["email"].initial = self.user.email
            self.fields["phone"].initial = self.user.phone

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.user:
            self.user.first_name = self.cleaned_data.get("first_name", "")
            self.user.last_name = self.cleaned_data.get("last_name", "")
            self.user.email = self.cleaned_data.get("email", "")
            self.user.phone = self.cleaned_data.get("phone", "")
            if commit:
                self.user.save(update_fields=["first_name", "last_name", "email", "phone", "updated_at"])
        if commit:
            profile.save()
        return profile


class AdminUserCreateForm(forms.Form):
    username = forms.CharField(max_length=150)
    email = forms.EmailField(required=False)
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    password = forms.CharField(widget=forms.PasswordInput, min_length=8)
    role = forms.ChoiceField(choices=UserRole.choices)
    phone = forms.CharField(max_length=20, required=False)
    campus_id_number = forms.CharField(max_length=40, required=False)
    department_or_hostel = forms.CharField(max_length=120, required=False)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("A user with this username already exists.")
        return username
