"""Small, shared operations for on-demand previews and human ratings."""
import hashlib
import shutil
import base64
import io
import os
import json
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from PIL import Image

_rating_lock = Lock()


def image_files(directory, formats):
    """Use directory-entry type information and sort only supported files."""
    try:
        with os.scandir(directory) as entries:
            names = [entry.name for entry in entries
                     if os.path.splitext(entry.name)[1].lower() in formats
                     and entry.is_file(follow_symlinks=False)]
        # Compare basenames only, preserving Windows case-insensitive ordering.
        root = Path(directory)
        return [root / name for name in sorted(names, key=os.path.normcase)]
    except FileNotFoundError:
        return []


def managed_image(directory, image_path, formats):
    path = Path(image_path).resolve()
    if path.parent != Path(directory).resolve() or path.suffix.lower() not in formats or not path.is_file():
        raise ValueError("Image is not in the current directory")
    return path


def thumbnail_bytes(path):
    with Image.open(path) as image:
        image.thumbnail((320, 320))
        output = io.BytesIO()
        image.convert("RGBA" if "A" in image.getbands() else "RGB").save(output, "WEBP", quality=75)
        return output.getvalue()


def image_data_url(path, thumbnail=False):
    if thumbnail:
        return "data:image/webp;base64," + base64.b64encode(thumbnail_bytes(path)).decode("ascii")
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    # Keep the encoded result, not an additional full original and prefixed string.
    with path.open("rb") as source, io.BytesIO() as output:
        output.write(f"data:{mime};base64,".encode("ascii"))
        while chunk := source.read(3 * 256 * 1024):  # Only the last chunk can need padding.
            output.write(base64.b64encode(chunk))
        return output.getvalue().decode("ascii")


RATINGS_FILE = "rview-ratings.jsonl"
# 0 is "ordinary": it resets an earlier judgment and counts with unrated images.
RATING_VALUES = (2, 1, 0, -1, -2)


def is_rating(value):
    return type(value) is int and value in RATING_VALUES


def record_rating(directory, path, rating):
    if not is_rating(rating):
        raise ValueError("Rating must be -2, -1, 0, 1 or 2")
    record = {"file": Path(path).name, "rating": rating,
              "at": datetime.now(timezone.utc).isoformat()}
    with _rating_lock:
        with (Path(directory) / RATINGS_FILE).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    return True


def current_ratings(directory):
    """Latest valid rating per filename. Broken or unknown lines are skipped."""
    ratings = {}
    with _rating_lock:
        try:
            with (Path(directory) / RATINGS_FILE).open(encoding="utf-8", errors="replace") as stream:
                lines = stream.readlines()
        except FileNotFoundError:
            return ratings
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("file"), str) and is_rating(row.get("rating")):
            ratings[row["file"]] = row["rating"]
    return ratings


def rating_summary(directory, image_files):
    """Counts only images that are in the directory now; unrated images count as 0."""
    counts = {str(value): 0 for value in RATING_VALUES}
    if not (Path(directory) / RATINGS_FILE).is_file():
        counts["0"] = len(image_files)
        return {"has_ratings": False, "counts": counts, "total": len(image_files)}
    ratings = current_ratings(directory)
    for path in image_files:
        counts[str(ratings.get(Path(path).name, 0))] += 1
    return {"has_ratings": (Path(directory) / RATINGS_FILE).is_file(),
            "counts": counts, "total": len(image_files)}


def images_with_rating(directory, image_files, rating):
    if not is_rating(rating):
        raise ValueError("Rating must be -2, -1, 0, 1 or 2")
    ratings = current_ratings(directory)
    return [path for path in image_files if ratings.get(Path(path).name, 0) == rating]


def directory_argument(path):
    """A ratings file opens the directory that holds it."""
    path = Path(path)
    return path.parent if path.name == RATINGS_FILE and path.is_file() else path


_move_lock = Lock()


def _same_contents(source, destination):
    """Compare size, then the first MiB, then stream the remaining content."""
    if not destination.is_file() or source.stat().st_size != destination.stat().st_size:
        return False
    with source.open("rb") as left, destination.open("rb") as right:
        if hashlib.sha256(left.read(1024 * 1024)).digest() != hashlib.sha256(right.read(1024 * 1024)).digest():
            return False
        while True:
            chunk = left.read(1024 * 1024)
            if chunk != right.read(1024 * 1024):
                return False
            if not chunk:
                return True


def move_to_favorites(source: Path, target_dir: Path) -> Path:
    """Move without overwriting a collision; discard only an identical source."""
    with _move_lock:
        if not source.is_file():
            raise FileNotFoundError(source)
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = target_dir / source.name
        number = 0
        while destination.exists():
            if source.resolve() == destination.resolve():
                raise ValueError("Source and destination must differ")
            if _same_contents(source, destination):
                source.unlink()
                return destination
            number += 1
            destination = target_dir / f"{source.stem}_{number}{source.suffix}"
        shutil.move(str(source), str(destination))
        return destination
