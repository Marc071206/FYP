from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

from .models import User


# ==========================================
# Registration Form
# ==========================================

class RegistrationForm(UserCreationForm):
    """Sign-up form. Email must be unique; phone is optional (7-15 digits)."""

    email = forms.EmailField(
        required=True,
        error_messages={
            "invalid": "Please enter a valid email address."
        }
    )

    phone = forms.CharField(
        required=False,
        label="Phone Number (Optional)"
    )

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "phone",
            "password1",
            "password2",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["username"].help_text = (
            "Maximum 150 characters. Letters, digits and @/./+/-/_ only."
        )

        self.fields["phone"].help_text = (
            "Optional. Enter 7-15 digits, with an optional + country code."
        )
        self.fields["phone"].widget.attrs.update({
            "type": "tel",
            "inputmode": "tel",
            "pattern": r"\+?[0-9 \(\)\-]{7,20}",
        })

        # A blank placeholder lets the CSS floating labels work.
        for field in self.fields.values():
            field.widget.attrs["placeholder"] = " "

    # Reject an email that another account already uses (case-insensitive).
    def clean_email(self):
        email = self.cleaned_data.get("email")

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "This email address is already registered."
            )

        return email

    # Strip spaces, dashes and brackets, then check 7-15 digits
    # (an optional leading + is allowed).
    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "")

        phone = (
            phone.replace(" ", "")
            .replace("-", "")
            .replace("(", "")
            .replace(")", "")
        )

        if phone:
            digits = phone.lstrip("+")

            if not digits.isdigit() or not (7 <= len(digits) <= 15):
                raise forms.ValidationError(
                    "Please enter a valid phone number with 7-15 digits."
                )

        return phone


# ==========================================
# Login Form
# ==========================================

class LoginForm(AuthenticationForm):
    """
    Login form with "Remember me".

    The checkbox value is read in views.RememberMeLoginView to decide how
    long the session lasts.
    """

    remember_me = forms.BooleanField(
        required=False,
        label="Remember me",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.order_fields(["username", "password", "remember_me"])

        self.fields["username"].widget.attrs.update({
            "autocomplete": "off"
        })

        self.fields["password"].widget.attrs.update({
            "autocomplete": "new-password"
        })


# ==========================================
# Profile Form
# ==========================================

class ProfileForm(forms.ModelForm):
    """Edit the logged-in user's username, email and phone."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "phone",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["username"].help_text = (
            "Letters, digits and @/./+/-/_ only."
        )
        self.fields["email"].label = "Email Address"
        self.fields["phone"].label = "Phone Number (Optional)"
        self.fields["phone"].help_text = (
            "7-15 digits, with an optional + country code."
        )
        self.fields["phone"].widget.attrs.update({
            "type": "tel",
            "inputmode": "tel",
            "pattern": r"\+?[0-9 \(\)\-]{7,20}",
        })

    # Email must be unique, but the user may keep their own email.
    def clean_email(self):
        email = self.cleaned_data.get("email")

        if User.objects.filter(
            email__iexact=email
        ).exclude(pk=self.instance.pk).exists():

            raise forms.ValidationError(
                "This email address is already registered."
            )

        return email

    # Same phone rule as RegistrationForm; saves the cleaned-up number.
    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "")
        normalized = phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")

        if normalized:
            digits = normalized.lstrip("+")
            if not digits.isdigit() or not (7 <= len(digits) <= 15):
                raise forms.ValidationError(
                    "Please enter a valid phone number with 7-15 digits."
                )

        return normalized
