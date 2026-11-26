"""
Smart Cropping & Subject Framing Service for Clippora (Phase 5, Task 5.4).

Provides CPU-friendly frame sampling via PyAV, pluggable lightweight subject
detection (OpenCV Haar Cascade when installed), primary subject selection,
clamped crop window calculation, EMA + max-step smoothing, piecewise-linear
FFmpeg crop expression generation, and explicit fallback to center_crop when
detection is unavailable or yields insufficient detections.
"""

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

import av
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data Contracts & Detector Protocol
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubjectBox:
    """Detected subject bounding box in source frame pixel coordinates."""

    x: float
    y: float
    width: float
    height: float
    confidence: float = 1.0

    @property
    def center_x(self) -> float:
        return self.x + (self.width / 2.0)

    @property
    def center_y(self) -> float:
        return self.y + (self.height / 2.0)

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)


@dataclass(frozen=True)
class CropKeyframe:
    """Smoothed crop window origin (x, y) at timestamp `t` in source pixels."""

    timestamp: float
    x: float
    y: float


@dataclass
class SmartCropPlan:
    """Complete analysis and crop trajectory for a source clip."""

    requested_mode: str
    actual_mode: str
    detection_method: str
    sampled_frames: int
    successful_detections: int
    fallback_occurred: bool
    fallback_reason: Optional[str]
    source_width: int
    source_height: int
    crop_width: int
    crop_height: int
    keyframes: List[CropKeyframe]

    def to_metadata_dict(self) -> Dict[str, Any]:
        """Serialize tracking metadata for SQLite / API persistence."""
        return {
            "requested_mode": self.requested_mode,
            "actual_mode": self.actual_mode,
            "detection_method": self.detection_method,
            "sampled_frames": self.sampled_frames,
            "successful_detections": self.successful_detections,
            "fallback_occurred": self.fallback_occurred,
            "fallback_reason": self.fallback_reason,
            "source_dimensions": {"width": self.source_width, "height": self.source_height},
            "crop_dimensions": {"width": self.crop_width, "height": self.crop_height},
            "keyframe_count": len(self.keyframes),
            "keyframes": [
                {"t": round(kf.timestamp, 3), "x": round(kf.x, 2), "y": round(kf.y, 2)}
                for kf in self.keyframes
            ],
        }


class SubjectDetector(Protocol):
    """Protocol for pluggable lightweight CPU subject detectors."""

    @property
    def name(self) -> str: ...

    def is_available(self) -> bool: ...

    def detect_subjects(self, frame_rgb: np.ndarray) -> List[SubjectBox]: ...


class OpenCVHaarSubjectDetector:
    """
    Lightweight CPU frontal-face detector backed by OpenCV's built-in
    Haar cascade when `opencv-python` / `opencv-python-headless` is installed.
    """

    name = "opencv_haar_frontalface"

    def __init__(self) -> None:
        self._cv2: Any = None
        self._cascade: Any = None
        self._checked = False

    def _ensure_loaded(self) -> bool:
        if self._checked:
            return self._cascade is not None
        self._checked = True
        try:
            import cv2  # type: ignore

            cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if not cascade_path.is_file():
                logger.warning("OpenCV Haar cascade XML not found at %s", cascade_path)
                return False
            cascade = cv2.CascadeClassifier(str(cascade_path))
            if cascade.empty():
                logger.warning("OpenCV Haar cascade failed to initialize.")
                return False
            self._cv2 = cv2
            self._cascade = cascade
            return True
        except ImportError:
            return False
        except Exception as exc:
            logger.warning("Unexpected error initializing OpenCV detector: %s", exc)
            return False

    def is_available(self) -> bool:
        return self._ensure_loaded()

    def detect_subjects(self, frame_rgb: np.ndarray) -> List[SubjectBox]:
        if not self._ensure_loaded() or frame_rgb is None or frame_rgb.size == 0:
            return []

        gray = self._cv2.cvtColor(frame_rgb, self._cv2.COLOR_RGB2GRAY)
        faces = self._cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30),
        )
        if faces is None or len(faces) == 0:
            return []

        return [
            SubjectBox(x=float(x), y=float(y), width=float(w), height=float(h), confidence=1.0)
            for (x, y, w, h) in faces
        ]


# ---------------------------------------------------------------------------
# Crop Geometry, Clamping, Subject Selection & Smoothing
# ---------------------------------------------------------------------------

def compute_crop_dimensions(
    source_width: int,
    source_height: int,
    target_width: int,
    target_height: int,
) -> Tuple[int, int]:
    """
    Compute the largest even crop window `(crop_w, crop_h)` inside
    `(source_width, source_height)` matching `target_width : target_height`.
    """
    if source_width <= 0 or source_height <= 0:
        raise ValueError(f"Invalid source dimensions: {source_width}x{source_height}")

    target_ratio = target_width / target_height
    source_ratio = source_width / source_height

    if source_ratio >= target_ratio:
        crop_h = source_height - (source_height % 2)
        crop_w = int(round(crop_h * target_ratio))
        crop_w -= crop_w % 2
    else:
        crop_w = source_width - (source_width % 2)
        crop_h = int(round(crop_w / target_ratio))
        crop_h -= crop_h % 2

    crop_w = max(2, min(crop_w, source_width))
    crop_h = max(2, min(crop_h, source_height))
    return crop_w, crop_h


def clamp_crop_origin(
    raw_x: float,
    raw_y: float,
    source_width: int,
    source_height: int,
    crop_width: int,
    crop_height: int,
) -> Tuple[float, float]:
    """Clamp crop window origin `(x, y)` strictly within valid source boundaries."""
    max_x = max(0.0, float(source_width - crop_width))
    max_y = max(0.0, float(source_height - crop_height))
    clamped_x = max(0.0, min(float(raw_x), max_x))
    clamped_y = max(0.0, min(float(raw_y), max_y))
    return clamped_x, clamped_y


def select_primary_subject(
    candidates: Sequence[SubjectBox],
    prev_center: Optional[Tuple[float, float]],
    source_width: int,
    source_height: int,
) -> Optional[SubjectBox]:
    """
    Select one primary subject consistently across frames.
    Balances bounding-box area with proximity to the previous tracked subject
    (or frame center on the first detection) to prevent erratic jumping.
    """
    valid = [c for c in candidates if c.width > 0 and c.height > 0]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]

    ref_x, ref_y = prev_center if prev_center is not None else (source_width / 2.0, source_height / 2.0)
    diag = math.hypot(source_width, source_height) or 1.0
    max_area = max(c.area for c in valid) or 1.0

    best_box = valid[0]
    best_score = -1.0
    for box in valid:
        area_score = box.area / max_area
        dist_norm = math.hypot(box.center_x - ref_x, box.center_y - ref_y) / diag
        proximity_score = max(0.0, 1.0 - dist_norm)
        score = (0.55 * area_score) + (0.45 * proximity_score)
        if score > best_score:
            best_score = score
            best_box = box
    return best_box


def smooth_and_interpolate_keyframes(
    samples: Sequence[Tuple[float, Optional[Tuple[float, float]]]],
    source_width: int,
    source_height: int,
    crop_width: int,
    crop_height: int,
    *,
    smoothing_alpha: float,
    max_step_pixels: float,
) -> List[CropKeyframe]:
    """
    Fill missing samples via linear interpolation, apply EMA + max-step clamping
    to prevent sudden jumps, and clamp all coordinates within source bounds.
    """
    if not samples:
        cx = max(0.0, (source_width - crop_width) / 2.0)
        cy = max(0.0, (source_height - crop_height) / 2.0)
        return [CropKeyframe(timestamp=0.0, x=cx, y=cy)]

    # 1. Convert subject centers to clamped raw crop origins
    raw_origins: List[Optional[Tuple[float, float]]] = []
    timestamps: List[float] = []
    for t, center in samples:
        timestamps.append(float(t))
        if center is None:
            raw_origins.append(None)
        else:
            rx = center[0] - (crop_width / 2.0)
            ry = center[1] - (crop_height / 2.0)
            raw_origins.append(
                clamp_crop_origin(rx, ry, source_width, source_height, crop_width, crop_height)
            )

    # 2. Interpolate / hold across gaps where detection was None
    valid_indices = [i for i, val in enumerate(raw_origins) if val is not None]
    if not valid_indices:
        cx = max(0.0, (source_width - crop_width) / 2.0)
        cy = max(0.0, (source_height - crop_height) / 2.0)
        return [CropKeyframe(timestamp=timestamps[0], x=cx, y=cy)]

    filled: List[Tuple[float, float]] = [
        (0.0, 0.0) for _ in range(len(raw_origins))
    ]
    first_idx = valid_indices[0]
    for i in range(first_idx):
        filled[i] = raw_origins[first_idx]  # type: ignore

    for pos, idx in enumerate(valid_indices):
        filled[idx] = raw_origins[idx]  # type: ignore
        if pos + 1 < len(valid_indices):
            next_idx = valid_indices[pos + 1]
            span = next_idx - idx
            if span > 1:
                x0, y0 = raw_origins[idx]  # type: ignore
                x1, y1 = raw_origins[next_idx]  # type: ignore
                for k in range(1, span):
                    frac = k / span
                    filled[idx + k] = (x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac)

    last_idx = valid_indices[-1]
    for i in range(last_idx + 1, len(raw_origins)):
        filled[i] = raw_origins[last_idx]  # type: ignore

    # 3. Apply EMA smoothing and per-step maximum jump clamping
    smoothed: List[CropKeyframe] = []
    curr_x, curr_y = filled[0]
    smoothed.append(CropKeyframe(timestamp=timestamps[0], x=curr_x, y=curr_y))

    for i in range(1, len(filled)):
        target_x, target_y = filled[i]
        ema_x = curr_x + smoothing_alpha * (target_x - curr_x)
        ema_y = curr_y + smoothing_alpha * (target_y - curr_y)

        if max_step_pixels > 0:
            dx = ema_x - curr_x
            dy = ema_y - curr_y
            step_dist = math.hypot(dx, dy)
            if step_dist > max_step_pixels:
                scale = max_step_pixels / step_dist
                ema_x = curr_x + dx * scale
                ema_y = curr_y + dy * scale

        curr_x, curr_y = clamp_crop_origin(
            ema_x, ema_y, source_width, source_height, crop_width, crop_height
        )
        smoothed.append(CropKeyframe(timestamp=timestamps[i], x=curr_x, y=curr_y))

    return smoothed


# ---------------------------------------------------------------------------
# FFmpeg Dynamic Crop Expression Builder
# ---------------------------------------------------------------------------

def _build_piecewise_linear_expr(
    points: Sequence[Tuple[float, float]],
    max_val: float,
) -> str:
    """
    Build a clamped FFmpeg piecewise-linear expression over timestamp `t`.
    """
    if not points:
        return "0"
    if len(points) == 1:
        return f"{max(0.0, min(points[0][1], max_val)):.2f}"

    # Downsample if needed so expression stays compact for FFmpeg parser
    reduced = list(points)
    if len(reduced) > 35:
        step = len(reduced) / 34.0
        idxs = sorted({min(len(reduced) - 1, int(round(i * step))) for i in range(35)})
        reduced = [reduced[i] for i in idxs]

    expr = f"{reduced[-1][1]:.2f}"
    for i in range(len(reduced) - 2, -1, -1):
        t0, v0 = reduced[i]
        t1, v1 = reduced[i + 1]
        dt = max(1e-3, t1 - t0)
        if abs(v1 - v0) < 0.05:
            seg = f"{v0:.2f}"
        else:
            slope = (v1 - v0) / dt
            seg = f"({v0:.2f}+({slope:.4f})*(t-{t0:.3f}))"
        expr = f"if(lt(t,{t1:.3f}),{seg},{expr})"

    return f"clip({expr},0,{max_val:.2f})"


def build_smart_crop_filter_graph(
    plan: SmartCropPlan,
    target_width: int,
    target_height: int,
    pixel_format: str = "yuv420p",
) -> str:
    """
    Build the FFmpeg `-vf` filter graph applying smooth dynamic crop coordinates
    followed by high-quality scaling to exact 9:16 output dimensions.
    """
    max_x = max(0.0, float(plan.source_width - plan.crop_width))
    max_y = max(0.0, float(plan.source_height - plan.crop_height))

    x_points = [(kf.timestamp, kf.x) for kf in plan.keyframes]
    y_points = [(kf.timestamp, kf.y) for kf in plan.keyframes]

    x_expr = _build_piecewise_linear_expr(x_points, max_x)
    y_expr = _build_piecewise_linear_expr(y_points, max_y)

    return (
        f"crop=w={plan.crop_width}:h={plan.crop_height}:x='{x_expr}':y='{y_expr}',"
        f"scale=w={target_width}:h={target_height}:flags=lanczos,"
        f"setsar=1,format={pixel_format}"
    )


# ---------------------------------------------------------------------------
# Sequential Frame Sampling & Analysis Pipeline
# ---------------------------------------------------------------------------

def analyze_clip_for_smart_crop(
    source_path: Path,
    target_width: int,
    target_height: int,
    *,
    detector: Optional[SubjectDetector] = None,
    sample_interval_seconds: Optional[float] = None,
    max_sampled_frames: Optional[int] = None,
    smoothing_alpha: Optional[float] = None,
    max_step_pixels: Optional[float] = None,
    min_detection_ratio: Optional[float] = None,
) -> SmartCropPlan:
    """
    Sample frames sequentially from `source_path` using PyAV, detect subjects,
    smooth the crop trajectory, and return a `SmartCropPlan` (with explicit
    fallback to `center_crop` if detection is unavailable or fails).
    """
    active_detector: SubjectDetector = detector or OpenCVHaarSubjectDetector()
    interval = (
        sample_interval_seconds
        if sample_interval_seconds is not None
        else settings.smart_crop_sample_interval_seconds
    )
    max_frames = (
        max_sampled_frames
        if max_sampled_frames is not None
        else settings.smart_crop_max_sampled_frames
    )
    alpha = (
        smoothing_alpha
        if smoothing_alpha is not None
        else settings.smart_crop_smoothing_alpha
    )
    max_step = (
        max_step_pixels
        if max_step_pixels is not None
        else settings.smart_crop_max_step_pixels
    )
    min_ratio = (
        min_detection_ratio
        if min_detection_ratio is not None
        else settings.smart_crop_min_detection_ratio
    )

    if not active_detector.is_available():
        logger.info(
            "Smart crop detector '%s' unavailable; falling back to center_crop.",
            active_detector.name,
        )
        return SmartCropPlan(
            requested_mode="smart_crop",
            actual_mode="center_crop",
            detection_method="none",
            sampled_frames=0,
            successful_detections=0,
            fallback_occurred=True,
            fallback_reason="Subject detection dependency is unavailable; fell back to center_crop.",
            source_width=0,
            source_height=0,
            crop_width=0,
            crop_height=0,
            keyframes=[],
        )

    samples: List[Tuple[float, Optional[Tuple[float, float]]]] = []
    sampled_count = 0
    detected_count = 0
    src_w = 0
    src_h = 0
    prev_center: Optional[Tuple[float, float]] = None

    container = None
    try:
        container = av.open(str(source_path))
        video_streams = [s for s in container.streams if s.type == "video"]
        if not video_streams:
            raise ValueError("No video stream found during frame sampling.")

        stream = video_streams[0]
        next_sample_time = 0.0

        for frame in container.decode(stream):
            if sampled_count >= max_frames:
                break

            pts_sec = float(frame.pts * stream.time_base) if frame.pts is not None and stream.time_base else (
                sampled_count * interval
            )
            if pts_sec + 1e-4 < next_sample_time:
                continue

            frame_rgb = frame.to_ndarray(format="rgb24")
            try:
                if src_w == 0 or src_h == 0:
                    src_h, src_w = int(frame_rgb.shape[0]), int(frame_rgb.shape[1])

                boxes = active_detector.detect_subjects(frame_rgb)
                primary = select_primary_subject(boxes, prev_center, src_w, src_h)
                if primary is not None:
                    center = (primary.center_x, primary.center_y)
                    prev_center = center
                    detected_count += 1
                    samples.append((pts_sec, center))
                else:
                    samples.append((pts_sec, None))
            finally:
                del frame_rgb

            sampled_count += 1
            next_sample_time = pts_sec + interval
    except Exception as exc:
        logger.warning("Smart crop frame sampling failed: %s; falling back to center_crop.", exc)
        return SmartCropPlan(
            requested_mode="smart_crop",
            actual_mode="center_crop",
            detection_method=active_detector.name,
            sampled_frames=sampled_count,
            successful_detections=detected_count,
            fallback_occurred=True,
            fallback_reason=f"Frame analysis failed ({type(exc).__name__}); fell back to center_crop.",
            source_width=src_w,
            source_height=src_h,
            crop_width=0,
            crop_height=0,
            keyframes=[],
        )
    finally:
        if container is not None:
            container.close()

    detection_ratio = (detected_count / sampled_count) if sampled_count > 0 else 0.0
    if sampled_count == 0 or detected_count == 0 or detection_ratio < min_ratio or src_w <= 0 or src_h <= 0:
        reason = (
            "No subjects detected in sampled frames; fell back to center_crop."
            if detected_count == 0
            else f"Insufficient subject detections ({detected_count}/{sampled_count}); fell back to center_crop."
        )
        logger.info(reason)
        return SmartCropPlan(
            requested_mode="smart_crop",
            actual_mode="center_crop",
            detection_method=active_detector.name,
            sampled_frames=sampled_count,
            successful_detections=detected_count,
            fallback_occurred=True,
            fallback_reason=reason,
            source_width=src_w,
            source_height=src_h,
            crop_width=0,
            crop_height=0,
            keyframes=[],
        )

    crop_w, crop_h = compute_crop_dimensions(src_w, src_h, target_width, target_height)
    keyframes = smooth_and_interpolate_keyframes(
        samples,
        src_w,
        src_h,
        crop_w,
        crop_h,
        smoothing_alpha=alpha,
        max_step_pixels=max_step,
    )

    return SmartCropPlan(
        requested_mode="smart_crop",
        actual_mode="smart_crop",
        detection_method=active_detector.name,
        sampled_frames=sampled_count,
        successful_detections=detected_count,
        fallback_occurred=False,
        fallback_reason=None,
        source_width=src_w,
        source_height=src_h,
        crop_width=crop_w,
        crop_height=crop_h,
        keyframes=keyframes,
    )
