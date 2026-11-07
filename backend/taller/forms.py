from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm


class RegistroForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        max_length=254,
        label="Correo",
    )

    class Meta:
        model = get_user_model()
        fields = ["username", "email"]