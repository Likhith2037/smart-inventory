from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError


def normalize_product_image(upload):
    if upload.size > 2 * 1024 * 1024:
        raise ValidationError({"image": "The file must be 2 MB or smaller."})

    try:
        with Image.open(upload, formats=("JPEG", "PNG")) as picture:
            if max(picture.size) > 2048:
                raise ValidationError({"image": "Width and height must each be 2048 pixels or less."})

            picture = ImageOps.exif_transpose(picture)
            picture.thumbnail((1200, 1200))
            rgba = picture.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
            output = BytesIO()
            image.save(output, format="JPEG", quality=85)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValidationError({"image": "Choose a valid JPEG or PNG image."}) from exc

    return ContentFile(output.getvalue(), name=f"{uuid4().hex}.jpg")
