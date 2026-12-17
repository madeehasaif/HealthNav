from django import forms

from core.forms import StyledFormMixin


class ReviewForm(StyledFormMixin, forms.Form):
    rating = forms.TypedChoiceField(choices=[(i, str(i)) for i in range(5, 0, -1)], coerce=int, widget=forms.RadioSelect)
    comment = forms.CharField(required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Share your experience (optional)"}))


class ReportForm(StyledFormMixin, forms.Form):
    reason = forms.CharField(min_length=5, max_length=255)
