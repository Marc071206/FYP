import re

from django import forms

from .models import DeliveryAddress


PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()-]{5,18}[0-9]$")
POSTCODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 -]{2,9}$")


class DeliveryAddressForm(forms.ModelForm):
    class Meta:
        model = DeliveryAddress
        fields = (
            "recipient_name",
            "phone",
            "address_line",
            "city",
            "state",
            "postcode",
            "country",
            "is_default",
        )

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = re.sub(r"\D", "", phone)
        if not PHONE_RE.fullmatch(phone) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError(
                "Enter a valid phone number with 7-15 digits."
            )
        return phone

    def clean_postcode(self):
        postcode = self.cleaned_data["postcode"].strip()
        if not POSTCODE_RE.fullmatch(postcode):
            raise forms.ValidationError(
                "Enter a valid postcode using 3-10 letters, numbers, spaces, or hyphens."
            )
        return postcode

    def clean_recipient_name(self):
        name = self.cleaned_data["recipient_name"].strip()
        if not re.search(r"[A-Za-z]", name):
            raise forms.ValidationError("Enter a recipient name containing letters.")
        return name
