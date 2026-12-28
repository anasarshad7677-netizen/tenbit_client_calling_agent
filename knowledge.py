from pathlib import Path
from pypdf import PdfReader

KB_DIR = Path(__file__).resolve().parent / "kb"
KB_DIR.mkdir(exist_ok=True)


def extract_text(file_path: Path) -> str:
    if file_path.suffix.lower() == ".pdf":
        reader = PdfReader(str(file_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return file_path.read_text(encoding="utf-8", errors="ignore")


def search_shop_info(query: str) -> dict:
    """Search uploaded PDF and Markdown shop files for address, hours, policies, and services."""
    words = [w.lower() for w in query.split() if len(w) > 2]
    if not words:
        return {"found": False, "answer": "No search keywords provided."}

    matches = []
    for path in KB_DIR.glob("*"):
        if path.suffix.lower() not in {".md", ".txt", ".pdf"}:
            continue
        text = extract_text(path)
        for chunk in text.split("\n\n"):
            clean = chunk.strip()
            if not clean:
                continue
            low = clean.lower()
            score = sum(1 for w in words if w in low)
            if score > 0:
                matches.append((score, path.name, clean))

    matches.sort(key=lambda x: x[0], reverse=True)
    if not matches:
        return {
            "found": False,
            "answer": "Not found in shop documents. Politely say you will confirm with the shop owner and avoid guessing.",
        }

    top = [{"source": src, "text": txt[:600]} for _, src, txt in matches[:3]]
    return {"found": True, "matches": top}