"""Small first-frame previews. Originals remain unchanged and authorization stays upstream."""
import base64
import io
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError


def thumbnail(data):
    if not data.startswith('data:image/'):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1], validate=True))) as original:
                original.seek(0)
                original.thumbnail((320, 320))
                picture = ImageOps.exif_transpose(original).convert('RGBA')
                background = Image.new('RGB', picture.size, 'white')
                background.paste(picture, mask=picture.getchannel('A'))
                output = io.BytesIO()
                background.save(output, 'JPEG', quality=72, optimize=True)
                return 'data:image/jpeg;base64,' + base64.b64encode(output.getvalue()).decode('ascii')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        # Unpreviewable formats remain downloadable; never fall back to transferring the original.
        return None
