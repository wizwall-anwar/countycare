import re

from django import forms
from django.utils import timezone

from .models import Case, CaseNote, Client


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = ['body']
        widgets = {'body': forms.Textarea(attrs={'rows': 4, 'class': 'usa-textarea'})}


class StatusForm(forms.Form):
    status = forms.ChoiceField(
        choices=Case.Status.choices, widget=forms.Select(attrs={'class': 'usa-select'})
    )


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = [
            'name', 'dob', 'address', 'phone', 'ssn_last4', 'primary_language', 'household_size',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'usa-input'}),
            'dob': forms.DateInput(attrs={'type': 'date', 'class': 'usa-input'}, format='%Y-%m-%d'),
            'address': forms.TextInput(attrs={'class': 'usa-input'}),
            'phone': forms.TextInput(attrs={'class': 'usa-input'}),
            'ssn_last4': forms.TextInput(attrs={'class': 'usa-input'}),
            'primary_language': forms.TextInput(attrs={'class': 'usa-input'}),
            'household_size': forms.NumberInput(attrs={'class': 'usa-input'}),
        }

    def clean_dob(self):
        dob = self.cleaned_data['dob']
        if dob and dob >= timezone.localdate():
            raise forms.ValidationError('Date of birth must be in the past.')
        return dob

    def clean_ssn_last4(self):
        value = self.cleaned_data['ssn_last4']
        # [0-9], not \d: \d also matches non-ASCII digits.
        if value and not re.fullmatch(r'[0-9]{4}', value):
            raise forms.ValidationError('Enter exactly 4 digits.')
        return value

    def clean_household_size(self):
        value = self.cleaned_data['household_size']
        if value is not None and value < 1:
            raise forms.ValidationError('Household size must be at least 1.')
        return value
