from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class RegistrationForm(UserCreationForm):
    business_name = forms.CharField(max_length=200)
    email = forms.EmailField()

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class StaffCreationForm(UserCreationForm):
    email = forms.EmailField(required=False)
    role = forms.ChoiceField(
        choices=(("manager", "Manager"), ("cashier", "Cashier"))
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
