"""Document image-quality checker.

Computes a quality score (0–100) from measurable signals: resolution,
sharpness (variance of Laplacian), brightness, contrast and glare. Produces
merchant-friendly improvement instructions.

NOTE: quality score is about *legibility only* — it is never evidence of
document authenticity.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageStat


@dataclass
class QualityResult:
    score: float
    problems: list[str]
    instructions: list[str]
    metrics: dict

    def as_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "problems": self.problems,
            "instructions": self.instructions,
            "metrics": self.metrics,
            "disclaimer": "This score reflects image legibility only, not document authenticity.",
        }


def _laplacian_variance(gray: Image.Image) -> float:
    """Approximate variance-of-Laplacian using PIL edge enhancement.

    Pure-PIL approximation (no OpenCV dependency): blur the image slightly and
    measure the mean absolute difference with the original — sharp images have
    stronger high-frequency content.
    """
    edges = gray.filter(ImageFilter.FIND_EDGES)
    stat = ImageStat.Stat(edges)
    return float(stat.var[0])


def analyze_image(content: bytes, document_key: str = "") -> QualityResult:
    problems: list[str] = []
    instructions: list[str] = []
    metrics: dict = {}

    try:
        img = Image.open(io.BytesIO(content))
        img.load()
    except Exception:  # noqa: BLE001 — unreadable image is itself a quality problem
        return QualityResult(
            score=0.0,
            problems=["Image could not be opened."],
            instructions=["Re-capture the document as a clear PNG or JPG photo and upload again."],
            metrics={"readable": False},
        )

    width, height = img.size
    megapixels = (width * height) / 1_000_000
    metrics.update({"width": width, "height": height, "megapixels": round(megapixels, 2)})

    score = 100.0

    # --- Resolution ---
    min_side = min(width, height)
    if min_side < 500:
        score -= 40
        problems.append("Low resolution — the image is too small to read reliably.")
        instructions.append("Take a fresh photo from closer, or scan at 300 DPI or higher.")
    elif min_side < 800:
        score -= 15
        problems.append("Borderline resolution.")
        instructions.append("A slightly higher-resolution photo would help.")

    # --- Work on grayscale ---
    gray = img.convert("L")
    stat = ImageStat.Stat(gray)
    mean_brightness = float(stat.mean[0])
    stddev = float(stat.stddev[0])
    metrics["brightness"] = round(mean_brightness, 1)
    metrics["contrast"] = round(stddev, 1)

    # --- Brightness / lighting ---
    if mean_brightness < 70:
        score -= 20
        problems.append("Too dark / poor lighting.")
        instructions.append("Retake the photo in brighter, even light without shadows.")
    elif mean_brightness > 210:
        score -= 15
        problems.append("Overexposed (too bright).")
        instructions.append("Reduce flash or move away from direct light when retaking the photo.")

    # --- Contrast ---
    if stddev < 35:
        score -= 15
        problems.append("Low contrast — text does not stand out from the background.")
        instructions.append("Place the document on a dark, plain surface and retake the photo.")

    # --- Glare: bright specular spots ---
    histogram = gray.histogram()
    total = sum(histogram) or 1
    bright_ratio = sum(histogram[240:]) / total
    metrics["glare_ratio"] = round(bright_ratio, 4)
    if bright_ratio > 0.18:
        score -= 15
        problems.append("Possible glare or reflections covering part of the document.")
        instructions.append("Tilt the document slightly to remove glare; avoid flash on laminated cards.")

    # --- Sharpness (variance of Laplacian approximation) ---
    lap_var = _laplacian_variance(gray)
    metrics["sharpness"] = round(lap_var, 1)
    if lap_var < 80:
        score -= 30
        problems.append("Blurry image.")
        instructions.append("Hold the camera steady and refocus; upload a clearer image with all four corners visible.")
    elif lap_var < 200:
        score -= 12
        problems.append("Slightly soft focus.")
        instructions.append("Tap to focus on the text before capturing.")

    # --- Edge completeness: check border rows/cols are not blank-heavy (cropping hint) ---
    border = _border_fill_ratio(gray)
    metrics["border_fill_ratio"] = round(border, 3)
    if border < 0.04:
        score -= 15
        problems.append("Document may be cropped — edges/corners are not visible.")
        instructions.append("Ensure all four corners of the document are inside the frame.")

    score = max(0.0, min(100.0, score))
    if not problems:
        instructions.append("Image looks good — no quality issues detected.")

    return QualityResult(score=score, problems=problems, instructions=instructions, metrics=metrics)


def _border_fill_ratio(gray: Image.Image) -> float:
    """Fraction of non-white pixels along the image border (cropping hint)."""
    small = gray.copy()
    small.thumbnail((400, 400))
    w, h = small.size
    pixels = small.load()
    samples = []
    for x in range(w):
        samples.append(pixels[x, 0])
        samples.append(pixels[x, h - 1])
    for y in range(h):
        samples.append(pixels[0, y])
        samples.append(pixels[w - 1, y])
    if not samples:
        return 0.0
    non_white = sum(1 for v in samples if v < 235)
    return non_white / len(samples)
