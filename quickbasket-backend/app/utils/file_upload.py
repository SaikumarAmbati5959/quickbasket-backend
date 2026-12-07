import os
from uuid import uuid4

def save_upload(upload_dir: str, filename: str, content: bytes) -> str:
    os.makedirs(upload_dir, exist_ok=True)
    safe = f"{uuid4().hex}_{os.path.basename(filename)}"
    path = os.path.join(upload_dir, safe)
    with open(path, "wb") as f:
        f.write(content)
    return path
