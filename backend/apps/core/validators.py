import os

from django.core.exceptions import ValidationError

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
PROOF_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def _check_size(f):
    if f.size > MAX_UPLOAD_BYTES:
        raise ValidationError("File is too large. Maximum size is 5 MB.")


def validate_image_file(f):
    """Accept only real images (checked with Pillow, not just the extension)."""
    _check_size(f)
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        raise ValidationError("Upload a JPG, PNG, WEBP or GIF image.")
    from PIL import Image

    try:
        pos = f.tell() if hasattr(f, "tell") else 0
        img = Image.open(f)
        img.verify()
        f.seek(pos)
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("This file is not a valid image.") from exc


def validate_proof_file(f):
    _check_size(f)
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in PROOF_EXTENSIONS:
        raise ValidationError("Upload an image (JPG/PNG/WEBP) or PDF as payment proof.")
    if ext == ".pdf":
        head = f.read(5)
        f.seek(0)
        if head != b"%PDF-":
            raise ValidationError("This file is not a valid PDF.")
    else:
        validate_image_file(f)


from django.utils.deconstruct import deconstructible  # noqa: E402


@deconstructible
class TenantUploadPath:
    """Store uploads under media/<prefix>/<cafe_id>/<random>.<ext> so names are not guessable."""

    def __init__(self, prefix):
        self.prefix = prefix

    def __call__(self, instance, filename):
        import uuid

        ext = os.path.splitext(filename)[1].lower()[:6]
        cafe_id = getattr(instance, "cafe_id", None) or "platform"
        return f"{self.prefix}/{cafe_id}/{uuid.uuid4().hex}{ext}"

    def __eq__(self, other):
        return isinstance(other, TenantUploadPath) and other.prefix == self.prefix


def upload_to_tenant(prefix):
    return TenantUploadPath(prefix)
