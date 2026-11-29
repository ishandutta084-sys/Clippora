# Subtitle Style Correction

Updated the shared subtitle styling used by generated clips to a professional short-form caption treatment:

- Bold `#FFE600` text with a subtle black outline and no opaque background box.
- Bottom-center placement with compact safe-area margins.
- All built-in presets use the same visual style.
- The single-pass renderer now uses the same subtitle-filter builder as the other rendering path.

Subtitle generation, transcript text, cue timestamps, clip start offsets, crop, and aspect ratio were not changed.

## Verification

Rendered a 2-second 720x1280 sample clip with a two-line SRT cue (`00:00:00.400-00:00:01.600`). Inspected extracted frames at 0.2s, 1.0s, and 1.8s: the caption appeared only during its cue, in yellow near the bottom, without a rectangular background.

Tests passed:

- `test_subtitle_burning.py`: 5/5 test groups
- `test_subtitles.py`: 8/8 test groups
- `test_batch_rendering.py`: 5/5 test groups
- `test_e2e_rendering_pipeline.py`: 1/1 test
