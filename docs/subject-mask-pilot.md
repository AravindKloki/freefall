# U75: First-frame subject isolation draft

Option 22 or `python -m freefall.subject_masks` produces a native source-size
transparent PNG, binary mask PNG and hash-bound review receipt without altering
the input video or timeline. Use an explicitly reviewed source-pixel box or a
unique validated local YOLOX detection. Optionally mark up to four background
points, which are passed to the promptable model and checked independently
against the selected mask. A missing/ambiguous detection, failed worker, invalid
mask dimensions, excessive mask area, score/geometry failure or nontransparent
background point refuses the cutout. The score is an unconstrained model
regressor, not measured intersection-over-union or a calibrated probability.

```bash
python -m freefall.subject_masks timeline.json --shot 0 --box 106 201 200 89 \
  --model /selected/image_segmentation_efficientsam_ti_2025april.onnx \
  --output /new/cutout --ffmpeg /trusted/ffmpeg --ffprobe /trusted/ffprobe
# Or replace --box with --category car --detector-model /selected/yolox.onnx
# Optional: --exclude X Y (repeat up to four times)
```

Optional OpenCV contrib and NumPy are needed. The model is the OpenCV Zoo
[EfficientSAM-Ti export](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/image_segmentation_efficientsam)
(Apache-2.0; see also [EfficientSAM](https://github.com/yformer/EfficientSAM)).
Select the publisher's local `image_segmentation_efficientsam_ti_2025april.onnx`,
48,312,857 bytes, SHA256
`4eb496e0a7259d435b49b66faf1754aa45a5c382a34558ddda9a8c6fe5915d77`.
Nothing downloads automatically. Model weights are not in this repository.
Inference is bounded in a separate local worker using OpenCV DNN on CPU.

Actual moving fixture: the translated CC0 car photo from U73 at source frame
5 yielded a detected box [106,201,200,89], raw score 0.933993, 14,756 opaque
pixels and exact RGBA alpha readback. The manual same-box run produced
bit-identical alpha and subject PNGs before exclusion prompts were added; the
final implementation repeats the automatic fixture. Two cars refuse automatic
selection. A separate full natural car still from [OwlCacone on Wikimedia
Commons](https://commons.wikimedia.org/wiki/File:Car_(54781011162).jpg)
passed binary readback but retained a tire stack and a fragment of an adjacent
vehicle; the two requested background exclusions correctly refused a cutout
when no candidate satisfied the gate. This is not a claim of perfect
segmentation; inspect every boundary. Fine hair, semitransparency, depth,
moving alpha sequences and temporal consistency remain unimplemented.
Seven focused tests include actual pinned model inference, ambiguity refusal,
geometry, exclusion validation, no-overwrite, hash mismatch and menu cancel.
