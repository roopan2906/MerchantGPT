"""Cautious document integrity screening (tamper indicators).

Performs only *screening-level* heuristics and always returns a disclaimer.
It never declares a document genuine, and never makes fraud accusations.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageStat

DISCLAIMER = (
    "These are automated screening indicators only — not forensic verification, "
    "not KYC approval, and not proof that a document is genuine or forged."
)


@dataclass
class AnomalyResult:
    status: str  # no_issue | potential_anomaly | manual_review
    indicators: list[dict]

    def as_dict(self) -> dict:
        return {"status": self.status, "indicators": self.indicators, "disclaimer": DISCLAIMER}


def screen_document(content: bytes, *, raw_text: str | None = None, expected_fields: dict | None = None) -> AnomalyResult:
    indicators: list[dict] = []

    # --- Image-level heuristics ---
    try:
        img = Image.open(io.BytesIO(content))
        img.load()
        gray = img.convert("L")
        stat = ImageStat.Stat(gray)

        # Extremely uniform images (possible screenshot/synthetic render)
        stddev = float(stat.stddev[0])
        if stddev < 18:
            indicators.append({
                "code": "uniform_image",
                "severity": "low",
                "detail": "Image has unusually uniform tone; may be a re-rendered or edited capture.",
            })

        # Check for JPEG double-compression style banding (very rough): large
        # flat regions with sharp block edges is not measurable cheaply with
        # PIL, so we only flag suspiciously small file sizes for large images.
        w, h = img.size
        size_kb = len(content) / 1024
        if w * h > 500_000 and size_kb < 25:
            indicators.append({
                "code": "suspicious_compression",
                "severity": "low",
                "detail": "File size is very small for this image dimension (possible heavy re-compression).",
            })
    except Exception:  # noqa: BLE001
        indicators.append({
            "code": "unreadable_image",
            "severity": "medium",
            "detail": "Image could not be parsed for integrity checks.",
        })

    # --- Text-level heuristics ---
    if raw_text:
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        # Duplicate repeated lines (copy-paste artefacts)
        if len(lines) >= 4:
            seen: dict[str, int] = {}
            for ln in lines:
                seen[ln] = seen.get(ln, 0) + 1
            duplicates = [ln for ln, c in seen.items() if c >= 3 and len(ln) > 12]
            if duplicates:
                indicators.append({
                    "code": "repeated_text",
                    "severity": "medium",
                    "detail": "The same text line repeats multiple times, which can indicate manipulated content.",
                })

        # Missing expected fields
        if expected_fields:
            text_upper = raw_text.upper()
            missing = [
                label for label, needles in expected_fields.items()
                if not any(n.upper() in text_upper for n in needles)
            ]
            if missing:
                indicators.append({
                    "code": "missing_expected_fields",
                    "severity": "low",
                    "detail": "Expected content was not found in the extracted text: " + ", ".join(missing) + ".",
                })

        # Inconsistent alignment proxy: very short lines mixed with normal ones
        if len(lines) >= 6:
            avg_len = sum(len(l) for l in lines) / len(lines)
            short_lines = sum(1 for l in lines if len(l) < max(4, avg_len * 0.25))
            if short_lines >= max(3, len(lines) // 3):
                indicators.append({
                    "code": "fragmented_text",
                    "severity": "low",
                    "detail": "Text layout looks fragmented; may indicate crops or overlapping edits.",
                })

    if not indicators:
        return AnomalyResult("no_issue", [])

    worst = max(i["severity"] for i in indicators)
    status = "manual_review" if worst in {"high", "medium"} else "potential_anomaly"
    return AnomalyResult(status, indicators)
