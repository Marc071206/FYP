from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import RegistrationForm, ProfileForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout

@login_required
def dashboard_view(request):
    return render(request, "accounts/dashboard.html")


def register_view(request):

    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            user = form.save()

            messages.success(
                request,
                "Your account has been created successfully!"
            )

            return redirect("login")

    else:
        form = RegistrationForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form}
    )


@login_required
def profile_view(request):
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user)

        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated successfully!")
            return redirect("profile")
    else:
        form = ProfileForm(instance=request.user)

    return render(request, "accounts/profile.html", {"form": form})



@login_required
def deactivate_account_view(request):

    user = request.user

    # Prevent admin accounts from being deactivated
    if user.is_staff or user.is_superuser or user.role == "admin":
        messages.error(
            request,
            "Admin accounts cannot be deactivated here."
        )
        return redirect("dashboard")

    if request.method == "POST":
        user.is_active = False
        user.save()

        logout(request)

        messages.success(
            request,
            "Your account has been deactivated successfully."
        )

        return redirect("login")

    return render(request, "accounts/deactivate_account.html")



# Create your views here.
