import hashlib

def compute_uploaded_file_hash(uploaded_resume):
    h = hashlib.sha256()
    with uploaded_resume.file.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()
