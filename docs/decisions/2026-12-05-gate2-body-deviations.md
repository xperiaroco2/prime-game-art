# Gate 2: named deviations for one body (art #199)

Date: 2026-12-05. Status: accepted.
Decided by the engineer (xperiaroco2), relayed by the director: "Так, приймаємо" ("Yes, we accept").
The question: do we accept that the M8 dungarees' side silhouette is limited by the body itself (the shoulders the
Idle raises, the thicker and longer arm, the stoop)? He saw the side overlay in the concept's stride at IoU 0.547.

## Context
Gate 2 (`docs/decisions/2026-10-31-asset-pipeline-gates.md`) passes a garment only when every check is within its
tolerance. On the M8 dungarees two side checks stay off after the garment follows the concept (PR #435):
- the side IoU in the concept's stride: 0.547 against 0.7;
- the station "bib front at the bust": 17.2 mm against 15.

Both come from the body and its Idle, not from the garment:
- the IoU is 0.62 with the arms masked out of both pictures, and 0.65 under the shoulder line;
- the straps stand higher because the Idle raises the shoulders;
- her arm is thicker and her forearm longer;
- the bib's front follows the Idle's stoop (at rest it is on the concept's line at the bust).

## Decision
- The spec keeps its thresholds (`overlap_min.side` 0.7, the station's 1.5 cm).
- A spec may carry `[[gate2.deviations]]`: a named, approved exception to one check for one body. Each entry has:
  - `check`, with its bound (`min_iou` or `max_mm`);
  - the body's fingerprint in that view's pose (`body_print`);
  - the approval, quoted;
  - the reason, with its numbers.
- Gate 2 counts a covered check apart and passes it only on that body and pose, and only when it is no worse than
  the bound.

## Consequences
- The M8 dungarees record `D2-m8-idle-side` (floor 0.547295) and `D2-m8-idle-bib-front` (ceiling 17.241379 mm):
  the unrounded values of the build he approved (ab10d, shown to him as 0.547 and 17.2 mm), compared with each
  build's unrounded values (the director, 2026-12-05). A rerun of ab10d cannot fail on rounding; a build worse by a
  pixel fails (ab11i's 0.544929 would). The entries quote him ("Так, приймаємо") with ab10d's blend_sha256.
- A new body or a changed Idle changes the print, and the checks are gated in full again.
- The next garment's spec has no deviation, so it is gated in full.
- A deviation is a decision. Only the engineer approves one, and the entry quotes him.
