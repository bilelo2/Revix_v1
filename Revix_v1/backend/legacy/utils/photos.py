import hashlib
import io
import uuid
from pathlib import Path
from PIL import Image
from config import IMG_DIR
from security.access import authorize


def save_photos(uploads, cache):
    authorize('os.write')
    if len(uploads) > 20:
        raise ValueError('Envie no máximo 20 fotos por vez.')
    validated = []
    for upload in uploads:
        blob = upload.getvalue()
        if len(blob) > 8*1024*1024:
            raise ValueError('Cada foto pode ter até 8 MB.')
        try:
            with Image.open(io.BytesIO(blob)) as im:
                if im.format not in {'PNG','JPEG'} or im.width*im.height > 25000000:
                    raise ValueError('Imagem fora dos limites aceitos.')
                extension = '.png' if im.format == 'PNG' else '.jpg'
                im.verify()
        except Exception:
            raise ValueError('Envie uma foto PNG ou JPG válida, de até 25 milhões de pixels.') from None
        validated.append((hashlib.sha256(blob).hexdigest(), blob, extension))
    paths = []
    for digest, blob, extension in validated:
        if digest not in cache:
            path = Path(IMG_DIR)/(uuid.uuid4().hex + extension)
            path.write_bytes(blob)
            cache[digest] = str(path)
        paths.append(cache[digest])
    return paths
