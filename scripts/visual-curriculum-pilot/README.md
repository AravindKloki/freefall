# FRIDAY visual-first original curriculum
Eight original illustrated subjects, each with three actual PNG beat frames and an editable authored timeline. Each also has a paired intentional negative where a large central card obscures the subject. The comparison records relate to concrete, constructed defects, not human preferences or professional quality scores.

- `render_curriculum.py`: original programmatic source, editable scene drawing, timing, palettes and motion progress.
- `assets/*/timeline.json`: ordered scene times, transition decisions, editable palette and source.
- `training_pairs.jsonl`: artifact-bound conditional reviewer and cutter/animator examples. All are marked ineligible for production training without review.
- `verify_curriculum.py` and `verification.json`: technical integrity, real picture-region pixel changes, timing continuity, and defect location. 
- `contact-sheet.jpg`: internal visual index of the 8 middle beats.

Original procedural artwork; no third-party footage, music, voice, model outputs or brand marks. Requires Python, Pillow, NumPy, DejaVu Sans font installed; font files not redistributed. Only keyframes were rendered, not a video. The timeline frame rate is a target, not evidence of a native 60fps export. Frames are not professional human-approved positives. This is an author-created visual evidence pilot to review prior to preference or production specialist training.
