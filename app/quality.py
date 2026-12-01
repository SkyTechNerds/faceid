"""Face crop quality signals for Proposed trash review.

det_score / bbox come from InsightFace; blur_var is Laplacian variance on the
grayscale crop (higher = sharper). These are review aids — never auto-delete.
"""
from __future__ import annotations

import cv2
import numpy as np


def blur_var(bgr: np.ndarray) -> float:
    """Laplacian variance of a BGR crop — low means mushy / motion-blur junk."""
    if bgr is None or bgr.size == 0:
        return 0.0
    if bgr.ndim == 2:
        gray = bgr
    else:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def quality_meta(crop_bgr: np.ndarray, *, det_score: float | None = None,
                 face_w: int | None = None, face_h: int | None = None,
                 face=None) -> dict:
    """Build JSON-safe quality fields for unknown meta.

    Prefer an InsightFace ``face`` object when present (bbox + det_score).
    """
    out: dict = {"blur_var": round(blur_var(crop_bgr), 1)}
    if face is not None:
        out["det_score"] = round(float(face.det_score), 3)
        out["face_w"] = int(face.bbox[2] - face.bbox[0])
        out["face_h"] = int(face.bbox[3] - face.bbox[1])
        return out
    if det_score is not None:
        out["det_score"] = round(float(det_score), 3)
    if face_w is not None:
        out["face_w"] = int(face_w)
    if face_h is not None:
        out["face_h"] = int(face_h)
    return out


def is_proposed_trash(meta: dict, *, det_thr: float, blur_thr: float,
                      min_face_px: int) -> bool:
    """Normative membership (Python mirror of the Sort-board helper)."""
    has = any(k in meta and meta[k] is not None
              for k in ("det_score", "blur_var", "face_w", "face_h"))
    if not has:
        return False
    if meta.get("det_score") is not None and float(meta["det_score"]) < float(det_thr):
        return True
    if meta.get("blur_var") is not None and float(meta["blur_var"]) < float(blur_thr):
        return True
    w = meta.get("face_w")
    h = meta.get("face_h")
    if w is not None or h is not None:
        px = min(float(w if w is not None else float("inf")),
                 float(h if h is not None else float("inf")))
        if px < float(min_face_px):
            return True
    return False
