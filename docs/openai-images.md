# OpenAI image client

`tools/run.py openai-images` (`tools\run.cmd openai-images` on Windows) runs approved image batches against the
OpenAI Images API: generations from text and edits from our own reference images (renders painted over, crops of
earlier sheets). Each image is saved as a PNG in the raw folder with a `generation.json` and a `log.csv` row, like a
Meshy run. Code: `tools/runner/commands/openai_images.py` (the command), `_openai_api.py` (HTTP, the key, multipart
by hand, retries), `_openai_batch.py` (batch files, prices, the estimate), `_openai_run.py` (the run); tests:
`tools/tests/test_openai_images.py` (a fake transport, no network).

## The decision (2026-10-20)

The engineer, 2026-10-20 (#196, comment 6291187194; xperiaroco2/prime-game#1095, comments 6290907395 and 6291051168):
the art track generates images through the OpenAI API instead of Meshy, **medium** quality for exploration and many
variants, **high** for focused work on one piece. Meshy stays for 3D, rigging, retexture and motion
(`docs/meshy.md`). It is a standing permission (`CLAUDE.md`, "Paid services and downloads"): a batch needs no
separate yes when it stays within its `cost_cap_usd`; its spend goes into the plan issue's reports. OpenAI image
generation beyond the prepaid balance he funds, on another model, or above a batch's `cost_cap_usd` needs his own yes
linked in `approval_ref` (and, for another model, a change to `MODELS` in `_openai_batch.py`).

## One image per concept (the engineer, 2026-10-22, #276)

The default way of working, for every batch run through this client (this repo's `batches/`, the UI track's batches
in it included, and the design repo's `ideas/batches/`):

1. **Explore with one image per concept**: `n = 1`. A new idea is a new item with its own prompt, never a second or
   third output of the same prompt. A concept that missed gets one revised item (a changed prompt), not more draws.
2. **Iterate only inside a concept he picked**: once the engineer picks an image, variants of it are `edit` items
   with the picked image as the reference (`{ from = "<item>", pick = n }`, or the saved file pinned by its sha256),
   each asking for the one change it explores. Only there may `n` be above 1, and even there one item per change
   usually says more.

Why: several outputs of one prompt come out as the same concept with small differences, so when he dislikes the
concept all of them are wasted. Roster rounds r3 to r6 on #196 ran at `n = 3` and paid about three times for what one
image per prompt would have shown; round r7 at `n = 1` made 15 images, ten concepts and five revisions, for $0.35.
Whether one image at high quality is worth more than one at medium: batch 2026-10-22-openai-quality-compare below
(medium for exploring concepts, high for the picked one).

`estimate` (every item) and `run` (every item it will send: not done, not failed without `--retry-failed`) print a
`WARNING <item>: n = <n> ...` line naming this rule for every item whose `n`, set on the item, its variant or the
defaults, is above 1 (the batch cannot tell a picked concept's variants from blind draws, so each such item is named);
they never refuse it: the rule asks for smarter work, not a cap.

## Commands

| Command | Network | What it does |
|---|---|---|
| `openai-images estimate <batch>` | none | Per item the kind, quality, size, `n`, inputs and the estimated tokens (text in, image in, image out) and $; the total against the cap; whether the approval is complete; each input file's size and sha256 (or why it is not ready); a warning per item with `n` above 1 ("One image per concept") |
| `openai-images run <batch> [item ...] [--retry-failed]` | spends money | Refuses a batch without approval or over its cap; checks every input file; then one request per item, in file order, the dollar cap checked before each; the same warning per item with `n` above 1 |
| `openai-images status <batch>` | none | Each item's state and $ from its `generation.json`; flags saved images that went missing |

OpenAI offers no balance endpoint for a project key (the costs API needs an admin key), so there is no `balance`:
the engineer sees the prepaid balance on the platform's billing page. `raw-backup` takes Meshy batches only so far.

## The key

`OPENAI_API_KEY`, read with `common.env` (the process environment, else the Windows user environment; no restart
after setting it), exactly as `MESHY_API_KEY` is. The key goes only into the `Authorization: Bearer` header of
api.openai.com calls: never into a request body, `generation.json`, `log.csv`, a log line or an error message
(every message passes through `redact`, the command redacts a failure once more and lets no traceback out). `redact`
also scrubs anything shaped like an OpenAI key, `sk-` and 4 or more of `A-Za-z0-9_*-` after a word boundary, so the
masked form OpenAI's own 401 message shows (`sk-proj-****...abcd`) never reaches a log either. A
missing key fails with the engineer's steps (top up, create a key, `[Environment]::SetEnvironmentVariable(
"OPENAI_API_KEY", "<the key>", "User")`). The batch files never name the variable.

## Batch files

`batches/<id>.toml`, committed, the schema of a Meshy batch (`docs/meshy.md`) with dollars instead of credits.
`service = "openai-images"` marks it: `meshy` refuses such a batch and this client every other.

| Key | Meaning |
|---|---|
| `id` | Equals the file name; lower-case letters, digits, `.`, `_`, `-` |
| `service` | `"openai-images"` (required) |
| `purpose` | One sentence on why the batch exists |
| `plan`, `terms_url`, `licence` | The account (prepaid API balance), the terms (`https://openai.com/policies/services-agreement/`) and the outputs' licence: OpenAI assigns the customer all its rights in the Output (Services Agreement 4.1, read 2026-10-20); copied into every `generation.json` |
| `cost_cap_usd` | The most dollars the approval covers (a positive number) |
| `approved_by`, `approved_at`, `approval_ref` | Who, the date, and a `https://github.com/` link (the decision's comment for the standing permission) |
| `model` | `gpt-image-2.5-sunburst`, the model the standing permission names (`gpt-image-2.5-flare`, speed first at the same rates, is refused: another model needs the engineer's yes and a code change) |
| `quality` | **Required, no default**: `"medium"` (exploration and many variants) or `"high"` (focused work on one piece); an item may set its own |
| `[defaults]` | `size` (required somewhere), `n` (1 to 10, default 1; keep 1 for exploration, "One image per concept"), `background` (`auto`, `opaque`, `transparent`), `moderation` (`auto`, `low`; generations only) |
| `[variants.<name>]` | A shared `prompt` and any of the `[defaults]` keys |
| `[[items]]` | `id`, `kind`, `variant`, `prompt`, `images` and any of the `[defaults]` keys or `quality`; any other key is an error |

Merged: `[defaults]`, then the variant, then the item. An item's `prompt` **replaces** its variant's, it is not appended
(a variant's prompt is for items that set none; batch 2026-10-22-alien-t2-partsbuilt sent six short prompts without the
shared style this way). Kinds:

- `generate`: `POST /v1/images/generations`, JSON `{model, prompt, size, quality, n, output_format = "png"}`. No
  `images`.
- `edit`: `POST /v1/images/edits`, multipart/form-data: the text fields `model`, `prompt`, `size`, `quality`, `n`,
  `output_format`, then each reference as an `image[]` file part (1 to 16 images, each PNG or JPEG under 50 MB).
  `images` takes the Meshy forms: `{ file = "raw:...", provenance = "...", sha256 = "..." }` (sha256 pinned: the run
  refuses a file that changed) or `{ from = "<earlier item>", pick = n }` (that item's saved `image-<n>.png`, checked
  against its `generation.json`; without `pick` all of its images).

`size` is `WIDTHxHEIGHT`: both edges multiples of 16, the long edge at most 3 times the short one and at most 3840,
655,360 to 8,294,400 pixels (`1024x1024`, `1536x1024`, `1024x1536` are the usual ones; above `2560x1440` is
experimental). `auto` is refused, since the estimate needs the size. `mask` and `input_fidelity` (to be omitted for
the gpt-image-2 family) are not supported; the prompt is at most 32,000 characters; never name a game, a film or a
character in a prompt.

## Prices and the estimate

$ per 1M tokens (the model page, read 2026-10-20): text input 5, image input 8, image output 30. Text
output is not billed; the client prices every output token at the image rate, an upper bound. The cost of a request
is computed from its answer's `usage` (`input_tokens_details.text_tokens` and `image_tokens`, `output_tokens`).

The docs give no token table for GPT Image 2.5 (only a calculator), so the estimate rests on measurements:

| What | Measured | Source |
|---|---|---|
| Output, medium, 1536x1024 | 343 image tokens (about $0.010) | design manager's test, prime-game#1095 |
| Output, high, 1536x1024 | 1,372 image tokens (about $0.041) | the same |
| Input, one 380x960 PNG reference | 416 image tokens | the edit test below |
| Input, a 1,104-character prompt | 278 text tokens | the edit test below |

The estimate per request: output tokens scaled by the pixel count from 1536x1024, times `n`; per reference image
the measured 416 tokens scaled by its pixel count from 380x960 (364,800 pixels), at least 416; the prompt's
characters / 3; all of it **times 2** (`ESTIMATE_MARGIN`). A local reference's size is read from its PNG header
(`IHDR`) or JPEG header (the first start-of-frame segment), locally, without decoding it; a file whose header cannot
be read counts 1,500 tokens (`UNREAD_INPUT_TOKENS`; the run refuses such a file anyway). A `from` input counts the
source item's size, once with `pick` and `n` times without it (all its images are sent). A 1536x1024 reference so
estimates at 1,794 tokens before the margin; whether OpenAI scales large references down first is not measured, so a
large one may be over-estimated, the safe side. The medium 1536x1024 edit with the one 380x960 reference estimates at
$0.031 and cost $0.015. Change the table in `_openai_batch.py` when a run measures something new.

## A run

`openai-images run` checks the approval and the estimate against `cost_cap_usd` before reading the key, takes the
batch's lock (`<raw>/<batch id>/run.lock`, made exclusively: a second run of the same batch is refused, since both
would check the cap against the same spend; a run that was killed leaves it behind, to be deleted by hand once no run
of the batch is going), then checks every local input file of the items it may send. Then, one item at a time:

1. A `done` item is skipped; a `failed` one unless `--retry-failed`; an item whose `from` items are not done waits.
2. **The dollar cap before every request, and again before each of its HTTP attempts**: what the batch has spent
   plus this request's estimate must stay within `cost_cap_usd`; else the run stops before sending (`CapReached`).
   The spend is summed over every `*/generation.json` in the batch folder, an item since renamed or dropped from the
   batch file included: each priced request's cost, plus the estimate of each request without a price that was not
   surely refused (lost, unreadable, still out when a run was killed), which may have been billed.
3. `generation.json` gets the request (fields, a note per image part, never the key) with `outcome: sent` **before**
   the call, so a run killed mid-request leaves it counted as maybe billed (`unsure`).
4. The call: a 160 s socket timeout per HTTP attempt (under the 170 s a tool call may block; with retries a request
   can take longer, which is why runs go to the background). Resent only when OpenAI surely refused it, as the Meshy
   client does: a 429 that is not `insufficient_quota` (no balance), or a 503 carrying `Retry-After`; up to 4 times,
   2, 4, 8, 16 s apart (`Retry-After` when sent, at most 60 s). Everything else that may have been served and billed
   is **unsure** and never resent: a lost connection, a timeout, any other 5xx (a 502, 504 or 524 from a proxy can
   come after the image was made) and a 2xx that cannot be read (not JSON, no `data`, no or bad base64). The item
   fails "request unsure", its estimate stays counted, and the run stops; check the usage page, then
   `--retry-failed`.
5. HTTP 400, 404, 409, 413, 415 or 422 (a bad field, `moderation_blocked`) fail that item alone at $0 and the run goes
   on; 401, 403 and the rest stop the run.
6. Each `data[i].b64_json` is decoded, checked to be a PNG and saved as `image-<i>.png` through a `.part` file,
   before the answer is priced; then `generation.json` gets the usage, the billed tokens, `cost_usd`, the seconds,
   `x-request-id`, the answer's fields (without the image data) and the files' sizes, sha256 and pixel sizes; a row
   goes to `log.csv`. An answer without a `usage` block keeps its images and is counted at its estimate
   (`priced_from: "estimate"`, else `"usage"`). Whatever fails after the request went out, the item never stays
   `running`: it is marked failed with the request counted as maybe billed.

A medium request takes 20 to 30 s, high about 50 s (the docs: complex prompts up to 2 minutes). A batch of more than
a few items runs in the background (`> tools/out/<log> 2>&1; echo "exit=$?" >> <log>`, checked with
`tools/run.sh wait <log>`); the runner prints one progress line per item (`[n/N] <item>`, the request with its
estimate, each saved image, the item's tokens, $ and seconds, the batch's spend against the cap).

## The raw folder

```
<raw>/<batch id>/log.csv
<raw>/<batch id>/<item id>/generation.json
<raw>/<batch id>/<item id>/image-<n>.png
```

`generation.json`: `batch`, `batch_file`, `service`, `item`, `variant`, `kind`, `prompt`, `model`, `quality`,
`size`, `n`, `estimated_usd`, `prices_per_million`, `plan`, `terms_url`, `licence`, `ai_generated` (true), `approval`
(by, at, ref, cost_cap_usd), `status` (`running`, `done`, `failed`), `error`, `started_at`, `finished_at`, `cost_usd`,
`inputs` (each reference's `file` or `from`/`pick`, `path`, `media_type`, `bytes`, `sha256`, `provenance`),
`requests` (per attempt: `sent_at`, `endpoint`, `request`, `estimated_usd`, `estimated_tokens`, `outcome` (`sent`,
`answered`, `error`, `unsure`), `status`, `finished_at`, `seconds`, `attempts`, `request_id`, `usage`,
`priced_from`, `billed_tokens`, `cost_usd`, `answer`) and `files` (`name`, `bytes`, `sha256`, `width`, `height`).

`log.csv` columns: `time, item, variant, kind, status, model, quality, size, images, input_tokens, output_tokens,
cost_usd, seconds, request_id, files`; `images` is the number of reference images the request sends (a `from`
without `pick` counts all its source's images), `files` the number it saved.

`<raw>/<batch id>/run.lock` exists only while a run holds the batch.

An asset made from these images records (`docs/manifest.md`) `ai_generated = true`, the model as
`source.model_version` and the requests' `request_id`s as `source.task_ids`, with the batch file as its record.

## The API as read on 2026-10-20

From developers.openai.com (the image generation guide, the Python reference of `images.edit`, the model page of
`gpt-image-2.5-sunburst`): models `gpt-image-2.5-sunburst` and `gpt-image-2.5-flare` (snapshots `-2026-09-08`), on
`/v1/images/generations`, `/v1/images/edits` and `/v1/batch`; quality `low`, `medium`, `high`, `xhigh`, `max`, `auto`
(this client sends only medium and high); `output_format` `png` (default), `jpeg`, `webp`; `background`; `n` 1 to
10; an edit takes up to 16 images (`image[]` parts in multipart), each under 50 MB, and an optional PNG `mask`
applied to the first; GPT image models always answer with base64. Default rate limits (Build tier): 250,000 tokens
and 20 images a minute. The Batch API halves the output price ($15/M) for jobs that may wait up to a day; not used
yet.

## The first edit test, batch 2026-10-20-openai-edits-test (art #196)

One edit at medium, 1536x1024, of `raw:research/2026-10-19-parts-kit/face-crops/m2_pout.png` (380x960, our own Meshy
generation, sha256 `cfa6b635...38ee47`) with the prompt of batch `2026-10-20-alien-face-sheets-2` item mp1 (the pout
mouth's six talk shapes on one 3x2 sheet). Measured: 278 text and 416 image input tokens, 343 output tokens,
**$0.0150**, **19.5 s**, one attempt (`req_ac89184bc5054d279760942c2ccf376c`). Meshy's mp1 of the same prompt and
reference cost 12 credits.

The output keeps the reference's look: the same teal head with its curled crest, the half-closed bored eyes under
the coral lid rims, the two nostril slits, the pale muzzle and the glossy red lips, in the same soft vinyl-toy
rendering, all six heads consistent. The six shapes read in order (rest, M, small, A with teeth and tongue, E, a
round O kiss). Unlike Meshy's sheet it frames the heads larger and cuts them at the neck (Meshy kept the reference's
whole bust), and its rest panel shows a slight gap between the lips. Saved in
`<raw>/2026-10-20-openai-edits-test/mp1/image-0.png`.

## Batch 2026-10-21-alien-mouth-views (art #196 M19)

Edits of mp1's rest and A panels (a 720 px mouth crop and the 512 px head panel as references) into an isolated lip
sculpture, three views stacked in rows on one 1024x1536 sheet (rows keep the views consistent; they are cut apart for
Meshy). Measured: medium, n = 3, two references: 894 to 945 text and 6,144 image input tokens, 1,029 output tokens
(343 per image, the same as one medium 1536x1024), **$0.085** a request, 23 to 30 s; high, n = 1, the picked image and
one crop as references: 298 to 315 text and 2,560 image input tokens, 1,372 output tokens, **$0.063**, about 33 s. The
batch: **$0.2956** of its $3 cap (`req_85f6e47a...`, `req_bfbca41c...`, `req_e5cc1b93...`, `req_26ad9708...`). All
six medium sheets were clean and close to mp1's lips; the high redraws kept the picks almost exactly, a little
crisper. The images: `<raw>/2026-10-21-alien-mouth-views/`.

## Batch 2026-10-21-alien-mouth-views-2 (art #196 M20)

The hybrid pout's other closed shapes, M (pressed) and small (slightly parted), as the same isolated lip sculpture as
M19's `rest-h`: edits with that sheet first ("keep everything, change only the shape") and mp1's M or small panel (a
720 px mouth crop) second, so the three closed pieces share the lips, the light and the scale. Medium, n = 3:
$0.0969 and $0.0972 (921 to 969 text, 7,680 image input and 1,029 output tokens; the estimate's 2x margin said $0.104);
high redraws of the picks (m-m 0, small-m 0), n = 1: $0.0632 and $0.0633. **$0.3205** of the $2 cap. All six medium
sheets kept the rest sheet's layout and look; M came out slimmer than mp1's M (the prompt asked for "a little
flatter"), so the fit stretches it (`docs/godot.md`, M20).


## Batch 2026-10-22-alien-roster-r1 (art #196, roster round 1)

Direction D's roster as 2D concepts (the engineer's yes, comment 6326683249): edits at medium, 2560x1440, n = 4 each,
with our own approved images as style references (u1's front, rf2, el2): **l1** ten heads (five men, five women) on
the one body, front; **l2** the same ten heads in 3/4, an edit of the picked l1 image; **o1** rf2's head on the body in
ten present-day outfits; **c1** the strongest head (a crop of l2) in eight skin colours. Measured: three references
and a 3,000-character prompt, 3,088 text and 12,416 image input tokens; 1,911 output tokens for four 2560x1440 images
(about 478 each, 1.4 times a medium 1536x1024); $0.086 to $0.172 a request, 26 to 33 s. **$0.4884** of the $6 cap.
The styles held from the first request (smooth toy look, one body); an edit of one picked image (l2) gives four near
copies, so variety comes from the generation before it. Images: `<raw>/2026-10-22-alien-roster-r1/`;
sheets and handoff: `<raw>/research/2026-10-22-roster/`.

## Batch 2026-10-22-alien-roster-r2 (art #196, roster round 2)

The ten head concepts of the design research (`<raw>/research/2026-10-22-roster/design/`), one edit per
head at medium, 1024x1280, n = 3, under the standing permission: heads 1 and 3 from their round-1 crops plus rf2, the
eight new heads with rf2 as a style reference only (the prompt says what the reference is for). Measured: one
reference and a 1,900-character prompt, 1,400 to 1,590 text and 3,072 image input tokens, 1,133 output tokens for
three 1024x1280 images (about 378 each); $0.066 a request, $0.085 with two references, 21 to 24 s. **$0.6999** of the
$5 cap. A style reference used only for finish and light held the look without copying its face; framing (one bust
edge) did not follow the prompt reliably. Images: `<raw>/2026-10-22-alien-roster-r2/`; JPEGs, overview and
handoff: `<raw>/research/2026-10-22-roster/design/`.

## Batch 2026-10-22-alien-roster-r3 (art #196, roster round 3)

Two new candidates for each of round 2's four rejected heads and redraws of h06 (wrap-around eyes) and h08 (the real
axolotl's feathery gills and bead eyes), medium, 1024x1280, n = 3, under the standing permission; the batch file is
generated from `<raw>/research/2026-10-22-roster/design/r3/concepts_r3.src.json`. 12 requests (two revised
prompts after the first look): $0.066 to $0.068 with one reference, $0.097 to $0.098 with two; **$0.8645** of the $5 cap. Unless
the prompt says "solid dark, no whites" and describes a non-human mouth, the model gives every head the same human
eye and small lips. Images: `<raw>/2026-10-22-alien-roster-r3/`; JPEGs, overview and handoff: `.../design/r3/`.

## Batch 2026-10-22-alien-roster-r3b (art #196, roster round 3b)

Four new alien women for the slots W7 and W10, each prompt writing the eye (solid glossy dark, no white) and the
mouth (beak, lipless slit, crease, seam) as non-human, two revised after a look, and h08b (round 2's h08-2 with only its
gills made feathery), medium, 1024x1280, n = 3, under the standing permission; the batch file is generated from
`<raw>/research/2026-10-22-roster/design/r3b/concepts_r3b.src.json`. 7 requests: $0.067 to $0.068 with one
reference, $0.097 with two; **$0.5044** of the $3 cap. No head came out the stock alien-woman face; "no lips" alone
still gave a small round mouth pouting human lips, while "flat, flush with the face, nothing pushed forward, no pout"
held. Images: `<raw>/2026-10-22-alien-roster-r3b/`; JPEGs, overview and handoff: `.../design/r3b/`.

## Batch 2026-10-22-alien-roster-r4 (art #196, roster round 4)

A new ten heads (five men, five women), each built from one real animal read up first (shoebill, humphead wrasse, stag
beetle, triceratops, gharial; moth, eyelash viper, seahorse, cassowary, lionfish), medium, 1024x1280, n = 3, rf2 as
the style reference, round 3's lead, framing sentence and style tail; the batch file is generated from
`<raw>/research/2026-10-22-roster/design/r4/concepts_r4.src.json`. 13 requests (three revised prompts after
the first look), $0.067 to $0.069 each; **$0.8782** of the $5 cap. Writing the animal's own eye and mouth into the prompt held for most heads, but
the model still slides back to a human face where the animal's feature can sit on one: a forehead hump becomes a quiff
over pouting lips, a beetle's shell a visor over a human chin, a moth the classic big black alien eyes. Images:
`<raw>/2026-10-22-alien-roster-r4/`; JPEGs, overview and handoff: `.../design/r4/`.

## Batch 2026-10-22-alien-roster-r5 (art #196, roster round 5)

Twelve heads (seven men, five women) from the design principles of animated alien and monster films: each a blend of
two or three animals written mostly as shapes (a few compare a shape to an animal); the men follow five rules (a soft skull with no
keratin, horn or beak; one silhouette; one alien eye idea under heavy lids; a big closed mouth with lips; one male
signal). Medium, 1024x1280, n = 3, and **two references** per edit: rf2 for the style (round 4's lead, framing sentence
and style tail) and one kept head (h01, m5a, w42 or w10a) for the face language only, with "never its head shape or
features" and a list of its shapes not to copy. The batch file is generated from
`<raw>/research/2026-10-22-roster/design/r5/concepts_r5.src.json`. 17 requests (five revised prompts after
the first look), $0.098 to $0.100 each (the second image adds about $0.03); **$1.6857** of the $5 cap. The face
reference carries the eyes, lids and lips well, but it also drags its head along: every man given h01 took its frog
mouth, m67 copied m5a's flat head, and the women all share one face. Ideas behind or beside the head (a streamer, a
nape coil, brow fins) slid into hair (a ponytail, a bun, one crest). Images:
`<raw>/2026-10-22-alien-roster-r5/`; JPEGs, overview and handoff: `.../design/r5/`.

## Batch 2026-10-22-alien-roster-r6 (art #196, roster round 6, inner states)

The engineer asked for aliens that differ inside too: a stoned, a sleepy, an angry and a scared one. **A**: seven
kept heads re-expressed (h02 angry, h03 scared, m5a stoned, h08 sleepy, m65 paranoid, w45 irritated, w10a smitten),
each an edit of the kept head's own raw PNG alone, no rf2, led by "keep this exact head, shape, features, colours,
finish, framing and light; change ONLY the facial expression and what the lids, eyes, mouth and soft parts do".
**B**: four new heads whose shape carries the state (m71 stoned, m72 sleepy, w71 angry, w72 scared), rf2 as the style
reference only, round 4's lead, framing sentence and style tail. Medium, 1024x1280, n = 3; the batch file is
generated from `<raw>/research/2026-10-22-roster/design/r6/concepts_r6.src.json`. 13 requests (two
revised prompts, h02r and w71r, after the first look), $0.068 to $0.070 each; **$0.8931** of the $4 cap. An edit of
the kept image alone keeps the head, colour, finish and framing every time; strong states read in one second, but
the model only nudges a kept look unless the prompt asks for an extreme, and mixed states (offended, smitten) come out
as the nearest simple one. Soft parts act best (limp whiskers, drooping gills, pinned ears, raised spines). Images:
`<raw>/2026-10-22-alien-roster-r6/`; JPEGs, overview and handoff: `.../design/r6/`.

## Batch 2026-10-22-alien-roster-r7 (art #196, roster round 7, ten men by character type)

The engineer rejected round 6's emotions: he meant heads whose base features hint at a character type at a calm,
neutral rest, as the kept ones do (the catfish a count, the night ears a vampire). Ten new men, m81..m90: an old
professor, a gentle giant, a sleazy salesman, an old sea captain, a rock star, a hermit sage, a young jock, a mob boss,
a serene monk and a butler, each carried by the head and face shapes alone (no clothes, hats or props), by round 5's
principles. rf2 as the style reference only, round 5's lead, framing sentence and style tail; the prompt names the type
in plain words, then forbids anything worn or held and any visible emotion. Medium, 1024x1280, **n = 1** (three
variants came out nearly alike); a concept that missed got one revised item instead (m82r, m85r, m87r, m89r, m90r).
The batch file is generated from `<raw>/research/2026-10-22-roster/design/r7/concepts_r7.src.json`. 15
requests, $0.0231 to $0.0236 each; **$0.3495** of the $3 cap. Eight of ten types read in a second; the giant and the
butler only half. Full lips, eyeliner or a mass hanging at the sides of the head turned two men into women (m85, m89);
the types pull the faces toward human, so the alien lives in the head shape. Images:
`<raw>/2026-10-22-alien-roster-r7/`; JPEGs, overview and handoff: `.../design/r7/`.

## Batch 2026-10-22-alien-roster-r8 (art #196, roster round 8, three men reworked)

The engineer marked three round-7 men as maybe, "a cool concept, needs a little rework": m82r the gentle giant, m89
the serene monk (the first try) and m87r the young jock. Two different reworks per man (m82a/b, m89a/b, m87a/b), each
an edit of that man's own round-7 PNG (hash pinned) with rf2 as the second, style-only reference; medium, 1024x1280,
**n = 1**. Both serene reworks missed, so m89c is that man's one revised item; the third eye was dropped (no forehead
marks or sacred iconography). 7 requests, $0.032597 to $0.032967 each (two input images cost about $0.0095 more per
request than round 7's one); **$0.2292** of the $2 cap. The jock is solved (m87b: golden slit-pupil eyes, level lids,
no smirk); the giant reads as one only with a bull neck and shoulders (m82b), which breaks the shared body; the serene
man is closer (m89c's nose pad, thin lips and lobes behind the jaw) but still slightly androgynous. Lobes beside the
cheeks read as hair whatever the prompt says. Images: `<raw>/2026-10-22-alien-roster-r8/`; JPEGs, overview
and handoff: `<raw>/research/2026-10-22-roster/design/r8/`.

## Batch 2026-10-22-openai-quality-compare (art #276, medium vs high for one image)

The engineer asked whether the one image per concept should be at a better quality (#276). Round 7's m83 (the sleazy
salesman he kept), the same prompt and rf2 reference, edit, 1024x1280, n = 1, once per quality, under the standing
permission. Medium: 759 text + 1,024 image input and 378 output tokens, **$0.0233**, 20.0 s; high: the same input
and 1,510 output tokens, **$0.0573**, 33.2 s: 2.5 times the price (only the output grows, 4 times) and 1.7 times the
time; $0.0806 of the $1 cap. The concept, pose, light and colour came out the same; high followed the prompt's small
asks better (the rectangular slit pupils and the thin pencil-moustache line, which medium drew round and fused into
the lip) and has crisper lid and brow edges and a finer sheen, a gap that shows mostly at 1:1. At 1024x1280 both
paid more output tokens than the 1536x1024 measurements scaled by pixels predict (286 and 1,143), within the
estimate's margin. Recommendation: explore at medium, n = 1; high for the picked concept's edits and final sheets.
Sheets and notes: `<raw>/research/2026-10-22-roster/design/quality/` (`m83_medium_vs_high.jpg`,
`m83_face_crop_1to1.jpg`, `compare.md`).

## Batches 2026-10-22-alien-mantis-dots and 2026-10-22-alien-shark (art #196, two small asks)

The engineer asked about the kept mantis head h06-2's three forehead dots (round 2's concept: the real mantis's three
simple eyes; a real mantis also has antennae, its simple eyes two above and one below): two edits of h06-2's own PNG
at **high** (focused work on a picked piece), n = 1: md1 removes the dots, md2 adds two thin antennae and the three
simple eyes, two above and one below; $0.0562 and $0.0565, **$0.1127** of the $0.50 cap. He then asked for an
ordinary shark beside the hammerhead, an aggressive man, perhaps with gills on the neck: one concept at medium, n = 1,
an edit with rf2 for style only, sh1 with three gill slits a side and sh2 without; **$0.0462** of the $0.50 cap
(about $0.023 each). Both read at once (a conical snout, a dorsal fin on the head, flat black eyes, a down-turned
mouth with a tooth tip at its near corner, a pale belly line); both came out with a scowl (angled, frowning brows)
though the prompts asked for no visible emotion, kept as the aggressive type he asked for. Images: `<raw>/2026-10-22-alien-mantis-dots/`,
`<raw>/2026-10-22-alien-shark/`; sheets: `<raw>/research/2026-10-22-roster/design/mantis/`,
`.../design/shark/`.

## Batch 2026-10-22-alien-roster-r9 (art #196, roster round 9, ten women by character type)

The roster is ten men and ten women; the men are done, eight women are kept and two are to go, and the engineer wants
a choice. Ten new women, w91..w100, by round 7's method: a stern matriarch, a bookish nerd, a tomboy athlete, a
glamorous diva, an old fortune-teller, a gloomy goth, a girl next door, a ruthless executive, a dreamy hippie and a
tough biker, each carried by the head and face shapes alone, each with a growth that suggests a hairstyle (beehive,
set curl, pigtails, ponytail, braids) as a smooth part of the skull. rf2 as the style reference only, round 7's lead,
framing sentence and style tail; medium, 1024x1280, **n = 1**; a concept that missed got one revised item (w92r,
w93r, w98r). The batch file is generated from
`<raw>/research/2026-10-22-roster/design/r9/concepts_r9.src.json`. 13 requests, $0.023017 to $0.023457
each; **$0.3012** of the $2 cap. Six of ten types read in a second (matriarch, diva, fortune-teller, goth, girl next door,
biker); the tomboy and the hippie mostly (the hippie's lids lean stoned); the nerd and the executive only half. "Lashes" and "full lips" pull every woman toward
glamour unless the prompt says no make-up look; a darker crown tone with a hard edge reads as a swim cap or helmet
(w92, w98). Images: `<raw>/2026-10-22-alien-roster-r9/`; JPEGs, overview and handoff:
`<raw>/research/2026-10-22-roster/design/r9/`.

## Batches 2026-10-22-alien-rockgirl-hair, -orchid-cactus, -goth and -goth-bob (art #196, the roster's last picks)

Small asks of the engineer, one image each at medium (n = 1, "One image per concept"), edits that keep a kept head's
face (or rf2 for style only for a new concept). **Rock-star girl** (round 7's m85 first try): her face kept, nine head
growths (four new shapes, two restyled lock versions, three undercuts described in words; his reference photo was not
uploaded); he picked **ug3**; 9 requests, $0.02259 to $0.02287 each, **$0.2043**. **Orchid and cactus**: two cleaner
backs for the kept orchid (he picked **or1**) and two cactus men (rejected); $0.0899. **Goth**: three reworks of round
9's w96 ($0.0675), then w96's face with three new head growths and a new woman with g2's bob shape and three faces; he
picked **gh2** and **b2** ($0.1367); orchid-cactus 4, goth 3 and goth-bob 6 requests at $0.022367 to $0.022865 each. Images under
`<raw>/2026-10-22-alien-<rockgirl-hair|orchid-cactus|goth|goth-bob>/`; sheets under
`<raw>/research/2026-10-22-roster/design/<rockgirl|orchid-cactus|goth>/`; the roster line-up in `.../final/`.

## Batch 2026-10-22-alien-pilot-2d (art #196, the 3D pilot's 2D reference)

The engineer picked the chameleon man and the axolotl woman for the 3D pilot. Per head a turnaround sheet (front, side
profile, back in one row) and an expression sheet (neutral, happy, sad, angry, surprised, talking in a 3 x 2 grid),
**high** (work inside a picked concept), 1536x1024, n = 1, edits of each head's kept image (the chameleon from its
mirrored copy). 4 requests, **$0.2097** of the $1 cap. All four held the character; the axolotl's back view and the
gill count stay consistent across views. Images: `<raw>/2026-10-22-alien-pilot-2d/`.

## Batch 2026-10-22-alien-h1-mouthless (art #196, hypothesis H1: a mouthless head and a fitted mouth module)

H1 (the engineer, art#196 comment 6343841227): Meshy builds the head without a mouth, a smooth muzzle, and one designed
mouth module is fitted into that place. The 2D test, medium, n = 1: per pilot head its turnaround with the mouth
removed (`ax_nomouth`, `ch_nomouth`, edits of the pilot-2d turnarounds; both held the head and lost only the mouth), one
shared module sheet (soft rolled teal lips on a pale skin patch, front and 3/4, rest, smile, sad, O, talk), and per
head the mouthless head with the module fitted at rest, smile, sad and O (`ax_comp`, `ch_comp`, 1536x1536, edits from
this batch's own images with `from`/`pick`). The first module sheet missed (smile and sad barely differed from rest,
human pouty lips, a glowing patch), so `mouth_module_r` is its one revised item, and the composites use it. 6 requests,
$0.0237 to $0.0448 each, **$0.2098** of the $3 cap. On the chameleon the module reads as his own mouth; on the
axolotl it reads small and stuck on, a pout where her approved mouth is a wide thin smile across the muzzle, so a shared
module would need a per-head variant (width, thickness). Images: `<raw>/2026-10-22-alien-h1-mouthless/`;
JPEG copies and the sheet (with the approved expression sheets as the before row):
`<raw>/research/2026-10-22-roster/design/h1/`.

## Batch 2026-10-22-alien-h2-clayparts (art #196, hypothesis H2: clay with separate face pieces)

The engineer's hypothesis H2 (art#196 comment 6343841227): hand-made plasticine aliens whose eyes and mouth are
visibly separate clay pieces pressed onto the head, so swapping pieces gives expressions and the separateness reads
as charm. The two kept heads (w01 axolotl woman, m01 chameleon man; the roster's final JPEGs, pinned by sha256) as
clay busts, front and three-quarter (`ax_clay`, `ch_clay`); a parts kit on a worktable, per head five mouths, three
eyes with lids and two brows in its colours (`parts`, edit of both clay images); per head four expressions made only by
swapping pieces, rest, smile, sad, surprised, at 1536x1536 (`ax_expr4`, `ch_expr4`, edits of the clay image). Medium,
n = 1 (one image per concept); the style in words only (real modelling clay, fingerprints and tool marks, bead eyes in
shallow sockets, a rolled mouth with a soft seam). 5 requests, $0.0186 to $0.0367 each; **$0.1394** of the $3 cap;
no item needed a revision. All five kept both characters; the pressed-on mouths and lids read as intentional pieces
and the swap-only expressions read clearly; the surface reads more as smooth soft clay than as rough hand-worked
plasticine (fingerprints faint). Images: `<raw>/2026-10-22-alien-h2-clayparts/`; JPEGs and the labelled
sheet `h2_sheet.jpg`: `<raw>/research/2026-10-22-roster/design/h2/`.

## Batch 2026-10-22-alien-t2-partsbuilt (art #196, test T2: aliens built of parts, from scratch)

T2 (the engineer, art#196 comment 6344356802): new aliens designed as characters built of parts, a simple clay base
form with separate stuck-on eyes (some on stalks), a rolled mouth and clay "sausage" brows, so swapping the pieces gives
expressions. Six concepts, front three-quarter, head and shoulders, 1024x1536, medium, n = 1: a tall stick (m), a bean
(f), a stack of stones (m), a cone (f), a ball on a stalk neck (f), a flat disc (m). The first six (`c1_stick_m` to
`c6_disc_m`) went out with only the character text, because an item's `prompt` replaces its variant's (the doc line
under "Batch files" now says so): they came back clothed, in rooms, the bean woman with human hair; kept as a record.
The six `c*r_*` items carry the whole prompt (the shared style, then the character). `c2r_bean_f` was first refused by
moderation (HTTP 400 `moderation_blocked`, "sexual", $0) for a bare female body; reworded as a display-bust form with
no anatomical detail, it passed. The picks for the expression sheets are the stick man and the bean woman. Their parts
are the most clearly separate pieces, both read at a glance, and the bean keeps a human neck for the shared skeleton,
where the ball on a stalk does not. Each got a 3 x 2 swap sheet, 1536x1536, an edit of its concept: rest, smile, sad,
surprised, angry, and the swapped pieces laid out on the table (`x1_stick_m`, `x2_bean_f`). 15 requests (one refused),
**$0.2092** of the $1.50 cap. Both sheets kept the head and swapped only the pieces. The stick man's sheet drifted to a
front view, and his smile is weak. The bean woman's smile cell winks (one lid closed). The palette came out a muted
sage-teal, duller than the roster's teal. Images: `<raw>/2026-10-22-alien-t2-partsbuilt/`; one JPEG per
image and the labelled sheet `t2_sheet.jpg` (the six revised concepts, then both swap sheets):
`<raw>/research/2026-10-22-roster/design/t2/`.

## Batch 2026-10-22-alien-t1-sockets-2d (art #196, test T1: a socketed head and its separate pieces)

T1 (the engineer, art#196 comment 6344356802): the chameleon man's head is generated with recesses, a shallow mouth
dish and two round empty eye sockets, no brows, so separate pieces (mouths, eyes with lids, rolled brows) seat into
them and are swapped whole for expressions. **High** (focused work on one picked head), n = 1: his pilot turnaround
with the lips, eyeballs and lids taken out and the recesses left (`ch_sockets`, an edit of `ch_turn`, 1536x1024), and
one three-quarter product image per piece on a plain light grey, 1024x1024, edits of the H2 parts kit and his H2 swap
expressions (`mouth_rest`, `mouth_smile`, `mouth_sad`, `mouth_o`, `eye_open`, `eye_half`, `eye_closed`, `brow`). 9
requests, $0.0553 for the turnaround and $0.0784 to $0.0786 per piece (two 1536 references each), **$0.6834** of the
$2 cap; no item needed a revision. The turnaround kept the head, crest, bands, nostrils, neck and colours and shows
clean round sockets and a lens-shaped mouth dish (deeper than "shallow" in the profile, an open lip-shaped hollow);
the pieces match the H2 kit's teal clay (the rest mouth has a slight human bow; the O carries a mint skin back).
Images: `<raw>/2026-10-22-alien-t1-sockets-2d/`; the views cut for Meshy are in batch
2026-10-22-alien-t1-sockets-3d (`docs/meshy.md`).

## Batch 2026-12-08-suit-concepts (art #439 step 2, suits: Gate 0's concepts)

The M8 avatar becomes a swappable alien head plus a full-body suit (art #439). The batch draws the three directions
of `docs/research/2026-12-06-suit-references.md`:
- A, a fitted work coverall;
- B, a bulky padded shell;
- C, a middle segmented hard suit.

Each is an edit of two of our own renders of the v8 chameleon (front and three-quarter, `tools/run.sh render
--pose Idle_Loop --cell 640`; `<raw>/2026-12-08-suit-concepts/_refs/`), so the head, the body's proportions and the
four-digit hands carry over. Each prompt is a 1536x1024 sheet with the front view left and the three-quarter view
right, the player colour red, and the same rules for all three:
- the head in a hard neck ring, uncovered;
- gloves with a thumb and three fingers, dark fingers, the back and cuff in the player colour;
- one flat colour on the biggest panels, dark neutrals, one lit accent;
- rigid panels per body segment with soft joints.

Then each red image is recoloured blue by an edit with the same prompt for all three ("change only the player
colour"). Settings: medium (exploration), n = 1, cap $3; 6 requests, **$0.1566**. Edits cost $0.0292 from the two
640x640 renders and $0.0230 per recolour. Judged by eye side by side
(the review page linked from #439), every recolour kept its design and changed only the colour zone and the lit
accents. Images: `<raw>/2026-12-08-suit-concepts/`.

## Batch 2026-12-08-suit-bodies (art #439 step 2, round 2: three suits on both bodies)

The engineer asked to see the suits on the female body as well (2026-12-08). The round has three suits: one neutral,
one masculine-leaning and one feminine-leaning. Each must look right on body A (the chameleon) and on body B (the
female axolotl). The workflow has two steps:

1. Draw each suit first on the body it leans to: the neutral and masculine suits on A, the feminine suit on B. The
   reference is that body's two Blender renders.
2. Carry the same suit onto the other body with an edit. The edit takes the other body's two renders plus the first
   sheet; the prompt says that the suit follows the body.

Round 1's fixes go into all three suits:
- longer tapered four-digit gloves, with the thumb set low;
- no colour patch on the back of the glove;
- no straps or briefs at the hips;
- pale rings at the neck and wrists as the only light.

**What failed on the first attempt:** moving the feminine cut onto the male body. Twice the edit gave him a bust and
curved hips:
- `fem_a` failed in this way;
- `fem_a_r2` also failed, even with his flat chest spelled out in the prompt, and its ground came out dark and
  glowing.

**What worked:** `fem_a_r3`, which starts from his own suited sheet (`neutral_a`, where his body is already right) and
changes only the suit's cut. So to carry a cut onto a body, edit an image where that body already wears a suit; don't
redraw the body from its renders.

`fem_b_r2` is a one-change edit of `fem_b` that turns its dark V-shaped panels at the crotch red.

**After the critics:**
- Both calibrated critics called her `fem_b_r2` body an hourglass in a glossier red. `fem_b_r3` redraws it the same
  way as `fem_a_r3`, from her own `neutral_b` sheet.
- The engineer then remarked that a pronounced bust looks odd on him. So `neutral_b_plate` shows the abstract option:
  one rigid, smooth chest plate across her bust, which keeps her waist and hips.

**Cost:** eleven requests at medium, n = 1, **$0.3759** of the $3 cap:
- a first sheet from two 640x640 renders: $0.0295;
- a transfer with three images: $0.042;
- a one-image fix: $0.023;
- `fem_a_r3`, two 1536x1024 images: $0.036.

Images: `<raw>/2026-12-08-suit-bodies/`.

## Batch 2026-12-09-suit-abstract (art #439 step 2, round 3: three sexless suits on both bodies)

The engineer's direction of 2026-12-09: the aliens are sexless, so no suit shows a bust, a groin, buttocks or an
hourglass. The batch draws the three cuts again, neutral, masculine-leaning and feminine-leaning, each on both bodies,
so that every cut fits every body.

**What is fixed in every cut:**
- the chest is one rigid plate;
- a hard pelvis guard runs from the belt to the top of the thighs;
- the waist is not pinched.

**What makes the cuts differ:** the shoulder caps, the seams, the belt, the pelvis guard's edge and the boots. Never
the body.

**The workflow** applies round 2's lesson:
1. a sexless neutral sheet per body, edited from the round 2 sheet where that body already wears the suit
   (`neutral_a`, `neutral_b_plate`);
2. the masculine and feminine cuts as one-image edits of that neutral sheet.

**What failed:**
- `fem_a` and `fem_b` drew curved seams over the chest, and on both bodies they read as a bust.
- `fem_a_r2` and `fem_b_r2` move the softness to rounded pieces and side seams, and spell out that the chest is one
  blank plate.
- The blind critic (Opus, calibrated on c02, c04 and c05) found that `fem_a_r2`'s pelvis guard came to a point over
  his crotch, like a codpiece. `fem_b_r2`'s guard dipped into a V between her thighs and hugged her hips.
- `fem_a_r3` and `fem_b_r3` hang the guard straight with one level hem, and put the softness in a curved yoke under
  the neck ring and a collar flange.

**Rules for a feminine-leaning cut:**
- Name the chest blank. "Curved seams sweeping to the waist" alone draws breasts.
- Name the hem straight, or the guard grows a point or a V.
- Keep the softness high, in the caps, the collar and a yoke.

The critic took the neutral cut as the default too.

**Cost:** ten requests at medium, n = 1, **$0.2430** of the $2 cap. A one-image 1536x1024 edit costs about $0.024.
Step 2 so far: $0.77.

Images: `<raw>/2026-12-09-suit-abstract/`.
