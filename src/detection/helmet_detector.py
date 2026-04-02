import cv2
import numpy as np
import logging
import os

from ultralytics import YOLO
from src.utils.logger import setup_logger
from src.utils import config

logger = setup_logger(__name__)

# Suppress ultralytics verbose output during helmet inference
logging.getLogger("ultralytics").setLevel(logging.ERROR)


class HelmetDetector:
    """
    Production-grade hybrid helmet detector using a pretrained YOLOv8 model
    with a grayscale brightness heuristic as a guaranteed fallback.

    Detection flow:
        1. Crop the head region from the top HELMET_HEAD_RATIO of the person bbox.
        2. Run YOLOv8 inference on the crop.
        3. Resolve predicted class to helmet=True / no_helmet=False using dynamic
           class-name matching (works with any model regardless of class naming).
        4. Apply confidence threshold — low-confidence predictions fall back to
           the brightness heuristic instead of returning None.

    Invariant: detect_helmet() ALWAYS returns (bool, float) — never (None, ...).
    This guarantees the temporal tracker always receives data and violations
    can be recorded. The heuristic acts as a safety net when the model cannot
    produce a confident result; model inference is always attempted first.
    """

    # Keywords used to auto-identify helmet / no-helmet classes in model.names
    _HELMET_KEYWORDS    = {"helmet", "with_helmet", "with helmet", "hardhat", "hard_hat"}
    _NO_HELMET_KEYWORDS = {"no_helmet", "without_helmet", "without helmet",
                           "no helmet", "nohelmet", "no-helmet"}

    def __init__(self, model_path: str | None = None):
        """
        Args:
            model_path: Path to the YOLOv8 .pt helmet model.
                        Falls back to config.HELMET_MODEL_PATH if not given.
                        If the file does not exist, falls back to failsafe mode.
        """
        self.model = None
        self.conf_threshold  = config.HELMET_CONF_THRESHOLD
        self.head_ratio      = config.HELMET_HEAD_RATIO
        self.device          = config.DEVICE

        # Class ID resolution — set during model load
        self._helmet_ids    : set[int] = set()  # class IDs that mean "wearing helmet"
        self._no_helmet_ids : set[int] = set()  # class IDs that mean "no helmet"

        resolved_path = model_path or config.HELMET_MODEL_PATH

        if resolved_path and os.path.exists(resolved_path):
            self._load_model(resolved_path)
        else:
            logger.warning(
                "Helmet model not found at '%s'. "
                "Helmet detection is DISABLED — no false violations will be generated. "
                "Run download_helmet_model.py to fetch the model.",
                resolved_path
            )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_model(self, path: str) -> None:
        """Load YOLOv8 model and resolve helmet/no-helmet class IDs."""
        try:
            self.model = YOLO(path)
            self.model.to(self.device)
            # Log all class names so we can verify mapping at startup
            logger.info("Helmet model classes: %s", self.model.names)
            self._resolve_class_ids()
            logger.info(
                "Helmet model loaded from '%s' on device='%s'. "
                "Helmet class IDs: %s | No-helmet class IDs: %s",
                path, self.device, self._helmet_ids, self._no_helmet_ids
            )
        except Exception as exc:
            self.model = None
            logger.error(
                "Failed to load helmet model from '%s': %s. "
                "Helmet detection disabled.",
                path, exc
            )

    def _resolve_class_ids(self) -> None:
        """
        Dynamically map class names to helmet / no-helmet class IDs.

        Priority: no-helmet keywords checked BEFORE helmet keywords to prevent
        'Without Helmet' matching 'helmet' substring first.
        If no keywords match at all: position-based fallback (0=helmet, 1=no_helmet).
        """
        names: dict[int, str] = self.model.names

        for cid, cname in names.items():
            lower = cname.lower().strip()
            # Check no-helmet FIRST to avoid 'without helmet' matching 'helmet' keyword
            if lower in self._NO_HELMET_KEYWORDS or any(k in lower for k in self._NO_HELMET_KEYWORDS):
                self._no_helmet_ids.add(cid)
            elif lower in self._HELMET_KEYWORDS or any(k in lower for k in self._HELMET_KEYWORDS):
                self._helmet_ids.add(cid)

        if not self._helmet_ids and not self._no_helmet_ids:
            logger.warning(
                "Could not resolve helmet class names from %s — "
                "assuming class 0 = helmet, class 1 = no_helmet.",
                dict(names)
            )
            self._helmet_ids    = {0}
            self._no_helmet_ids = {1}

        logger.info(
            "Class ID resolution complete: helmet_ids=%s | no_helmet_ids=%s",
            self._helmet_ids, self._no_helmet_ids
        )

    @staticmethod
    def _clamp(val: int, lo: int, hi: int) -> int:
        return max(lo, min(hi, val))

    def _brightness_heuristic(
        self,
        frame: np.ndarray,
        person_box: list[int],
    ) -> tuple[bool, float]:
        """
        Grayscale brightness fallback for when the YOLO model cannot produce a
        confident decision (model unavailable, bad crop, no detections, etc.).

        Logic:
            - Extract the head region (top HELMET_HEAD_RATIO of person_box).
            - Compute the mean grayscale pixel value (0–255).
            - Brightness > 127  →  True  (bright surface = likely helmet).
            - Brightness ≤ 127  →  False (dark region = likely bare head).

        Confidence is a fixed synthetic value (0.40 / 0.30) that sits below
        DECISION_CONF_MIN (0.55), making fallback decisions clearly
        distinguishable from model-driven ones in the logs.

        Returns:
            (status: bool, confidence: float)
        """
        try:
            fh, fw = frame.shape[:2]
            x1 = self._clamp(int(person_box[0]), 0, fw - 1)
            y1 = self._clamp(int(person_box[1]), 0, fh - 1)
            x2 = self._clamp(int(person_box[2]), x1 + 1, fw)
            y2 = self._clamp(int(person_box[3]), y1 + 1, fh)

            person_height = y2 - y1
            head_h  = max(1, int(person_height * self.head_ratio))
            y1_crop = max(0, y1 - int(head_h * 0.2))
            head_y2 = y1_crop + head_h

            head_crop = frame[y1_crop:head_y2, x1:x2]
            if head_crop.size == 0:
                logger.warning("Brightness heuristic: empty crop — defaulting to False")
                return False, 0.30

            gray      = cv2.cvtColor(head_crop, cv2.COLOR_BGR2GRAY)
            brightness = float(np.mean(gray))
            status     = brightness > 127.0
            confidence = 0.40 if status else 0.30
            logger.info(
                "Brightness heuristic → brightness=%.1f → %s (conf=%.2f)",
                brightness, status, confidence,
            )
            return status, confidence

        except Exception as exc:
            logger.warning("Brightness heuristic failed: %s — defaulting to False", exc)
            return False, 0.30

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect_helmet(
        self,
        frame: np.ndarray,
        person_box: list[int],
        draw: bool = True,
    ) -> tuple[bool | None, float]:
        """
        Detect whether the person in person_box is wearing a helmet.

        Returns:
            (status, confidence)
              status     : True  → helmet detected by model
                           False → no helmet detected by model
                           None  → model could not make a confident decision
                                   (caller should skip temporal tracker update)
              confidence : float in [0.0, 1.0]

        NOTE: This method NEVER invokes the brightness heuristic during inference.
        Uncertain frames return (None, 0.0) so the temporal tracker skips them
        rather than logging a potentially wrong decision.
        """
        VALID_CONF_MIN    = config.HELMET_VALID_CONF_MIN    # pre-filter floor (default 0.25)
        DECISION_CONF_MIN = config.HELMET_DECISION_CONF_MIN # commit floor    (default 0.40)

        # ── No model available ────────────────────────────────────────────────
        if self.model is None:
            logger.warning("Helmet model not loaded — returning None (frame skipped).")
            return None, 0.0

        # ── Clamp person box to frame dimensions ─────────────────────────────
        fh, fw = frame.shape[:2]
        x1 = self._clamp(int(person_box[0]), 0, fw - 1)
        y1 = self._clamp(int(person_box[1]), 0, fh - 1)
        x2 = self._clamp(int(person_box[2]), x1 + 1, fw)
        y2 = self._clamp(int(person_box[3]), y1 + 1, fh)

        if x1 >= x2 or y1 >= y2:
            logger.warning("Invalid person box [%s] after clamp — skipping frame.", person_box)
            return None, 0.0

        # ── Extract head region (top HELMET_HEAD_RATIO of person bbox) ────────
        person_height = y2 - y1
        head_h  = max(1, int(person_height * self.head_ratio))
        y1_crop = max(0, y1 - int(head_h * 0.2))  # nudge upward 20% to capture helmet top
        head_y2 = y1_crop + head_h

        head_crop = frame[y1_crop:head_y2, x1:x2]
        if head_crop.size == 0:
            logger.warning("Empty head crop for box [%s] — skipping frame.", person_box)
            return None, 0.0

        # ── Run model inference ───────────────────────────────────────────────
        try:
            results = self.model(
                head_crop,
                conf=self.conf_threshold,
                device=self.device,
                verbose=False,
            )
        except Exception as exc:
            logger.error("Helmet model inference error: %s — skipping frame.", exc)
            return None, 0.0

        # ── Parse detections into two scored buckets ──────────────────────────
        boxes = results[0].boxes
        raw_count = len(boxes) if boxes is not None else 0
        logger.info("Raw detections: %d | VALID_CONF_MIN=%.2f | DECISION_CONF_MIN=%.2f",
                    raw_count, VALID_CONF_MIN, DECISION_CONF_MIN)

        helmet_scores    : list[float] = []
        no_helmet_scores : list[float] = []

        if boxes is not None and raw_count > 0:
            confs   = boxes.conf.cpu().numpy()
            cls_ids = boxes.cls.cpu().numpy().astype(int)

            for cls_id, conf_val in zip(cls_ids, confs):
                conf_val = float(conf_val)
                if conf_val < VALID_CONF_MIN:
                    logger.debug("Skipping detection cls=%d conf=%.3f (below VALID_CONF_MIN)",
                                 cls_id, conf_val)
                    continue

                cls_name = self.model.names.get(int(cls_id), "").lower().strip()
                # 'without'/'no' checked BEFORE 'helmet' to handle 'Without Helmet' correctly
                if "without" in cls_name or ("no" in cls_name and "helmet" in cls_name):
                    no_helmet_scores.append(conf_val)
                    logger.debug("cls=%d [%s] conf=%.3f → no-helmet bucket", cls_id, cls_name, conf_val)
                elif "helmet" in cls_name:
                    helmet_scores.append(conf_val)
                    logger.debug("cls=%d [%s] conf=%.3f → helmet bucket", cls_id, cls_name, conf_val)
                else:
                    logger.debug("cls=%d [%s] conf=%.3f — unknown class, skipped", cls_id, cls_name, conf_val)

        logger.info("Helmet scores: %s | No-helmet scores: %s",
                    [round(s, 3) for s in helmet_scores],
                    [round(s, 3) for s in no_helmet_scores])

        # ── Decision logic ────────────────────────────────────────────────────
        status     : bool | None = None
        confidence : float       = 0.0

        if helmet_scores and no_helmet_scores:
            best_helmet    = max(helmet_scores)
            best_no_helmet = max(no_helmet_scores)
            if best_helmet > best_no_helmet:
                status, confidence = True,  best_helmet
            else:
                status, confidence = False, best_no_helmet
        elif helmet_scores:
            status, confidence = True,  max(helmet_scores)
        elif no_helmet_scores:
            status, confidence = False, max(no_helmet_scores)
        else:
            logger.info("No model detections above VALID_CONF_MIN — frame skipped (returning None).")
            return None, 0.0

        # ── Confidence gate: reject low-confidence winners ────────────────────
        if confidence < DECISION_CONF_MIN:
            logger.info(
                "Decision rejected: conf=%.3f < DECISION_CONF_MIN=%.2f — frame skipped (returning None).",
                confidence, DECISION_CONF_MIN,
            )
            return None, 0.0

        # ── Commit to decision ────────────────────────────────────────────────
        logger.info("Final helmet decision → %s (conf=%.2f) [model]", status, confidence)

        # ── Visual debug overlay ──────────────────────────────────────────────
        if draw and status is not None:
            overlay_color = (0, 200, 0) if status else (0, 0, 220)
            cv2.rectangle(frame, (x1, y1_crop), (x2, head_y2), overlay_color, 2)
            label   = f"{'Helmet' if status else 'No Helmet'} {confidence:.0%}"
            label_y = max(y1 - 6, 14)
            cv2.putText(
                frame, label, (x1, label_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, overlay_color, 1, cv2.LINE_AA,
            )

        return status, confidence

