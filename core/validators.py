"""Secure upload validation: extension whitelist, size limit and file-signature check."""
import os

from django import forms
from django.core.exceptions import ValidationError

ALLOWED_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_FILES = 5


def validate_document(upload):
    ext = os.path.splitext(upload.name)[1].lower()
    if ext not in ALLOWED_SIGNATURES:
        raise ValidationError(f"“{upload.name}”: only PDF, JPG and PNG files are allowed.")
    if upload.size > MAX_FILE_SIZE:
        raise ValidationError(f"“{upload.name}” is larger than 5 MB.")
    head = upload.read(8)
    upload.seek(0)
    if not any(head.startswith(sig) for sig in ALLOWED_SIGNATURES[ext]):
        raise ValidationError(f"“{upload.name}” does not look like a real {ext[1:].upper()} file.")


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """File field that accepts several validated documents and returns a list."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = [f for f in (data if isinstance(data, (list, tuple)) else [data]) if f]
        if not files:
            if self.required:
                raise ValidationError(self.error_messages["required"], code="required")
            return []
        if len(files) > MAX_FILES:
            raise ValidationError(f"Upload at most {MAX_FILES} files at a time.")
        cleaned = []
        for f in files:
            f = super().clean(f, initial)
            validate_document(f)
            cleaned.append(f)
        return cleaned
