# Photo trimming — how FaceID keeps a gallery healthy

> **TL;DR** — When a person goes over the photo limit, FaceID sets aside the photo
> that is **least similar to its closest matches** — the one nothing else in that
> person's gallery resembles. Typical photos and any second look with several photos
> (night, glasses) stay. Nothing is deleted silently — set-aside photos stay visible on
> the person card and can be restored with one click.

## Why a limit at all?

Every reference photo you assign to a person becomes a point the recognizer compares
against. More points is **not** automatically better:

- **Imbalance biases matching.** If Alice has 200 photos and Bob has 5, a borderline
  face is far more likely to be called "Alice" — simply because she has more chances to
  score a lucky match from an odd angle. A cap keeps people on a level playing field.
- **Redundancy adds nothing.** Thirty near-identical front shots don't help recognition
  more than five do — they just take up the budget that a side profile or a low-light
  shot could fill.

So FaceID bounds each person to a photo cap (default **40**, adjustable in **Settings →
Max photos per person**) and spends that budget on photos that actually get matched.

## What gets trimmed, and why that's the right one

When adding a photo would push a person over the cap, FaceID looks at every photo's
**five closest matches** within that person's gallery and sets aside the photo whose
closest matches are the weakest — the most isolated one. The photo you just added is
never the one that goes: it would otherwise be the first candidate every time you assign
a new look, and a full gallery could never change again.

| Photo | what its closest matches look like | fate |
|---|---|---|
| typical daylight shot | many near neighbours | **kept** |
| night / infrared shot, one of several | the other night shots | **kept** |
| back of the head, blown-out frame, a one-off | nothing close | **set aside first** |

### Why not "the most redundant one"? (changed in 0.30.3)

Up to 0.30.2 the rule was the opposite: set aside the photo with the **highest average
similarity** to all the others, on the idea that it was a duplicate. Measured on a real
gallery, that photo is not a duplicate but the person's most *typical* face. Every photo
added to a full gallery removed the centre and kept the fringe, and recognition faded
the more diligently photos were assigned:

| Rule, cap 60 | stored faces recognised (of 536) | of those at night (of 109) |
|---|---|---|
| highest average similarity (old) | 36 | 11 |
| lowest average similarity | 105 | 5 |
| weakest five closest matches | 112 | 11 |
| **the same, never the photo just added (now)** | **106** | **7** |
| no cap at all | 133 | — |

Plain "lowest average" also works for daylight, but it treats a whole second look as
outliers and halved night-time recognition. Looking only at the closest matches keeps a
second look alive as long as it has a handful of photos.

Sparing the photo just added costs a few hits at a tight limit (none at a limit of 100:
130 either way). Without it, half of all evictions in the replay (58 of 114) hit the
very photo that had just been assigned.

If your gallery has been full for a while, the centre may already be gone — the cohesion
of two full galleries here had dropped from 0.24 to 0.11. Photos still listed under
`✂︎ SET ASIDE` can be restored; older ones only from a backup.

There's a second safety net on the way *in*: a genuinely new photo is only stored if it
adds something — a near-duplicate of one you already have is skipped before it's ever
saved.

## Nothing disappears silently

Trimmed photos are **not deleted**. They move to a "set aside" area shown on the person's
card (desaturated, under a `✂︎ SET ASIDE` label). For each one you can:

- **↩ Restore** — bring it back into the active gallery (allowed even if it briefly puts
  the person over the cap; you decide, not the algorithm).
- **× Delete** — remove it for good, once you're sure it's redundant.

Lowering the cap in Settings trims everyone down to the new number **immediately**, so
you can see exactly what moved and undo any choice you disagree with. Raising the cap
does *not* auto-restore — bring photos back yourself, so nothing reappears unexpectedly.

## References that make two people confusable

A photo can be worse than useless: it can actively make recognition *worse*.

A hard profile, a blown-out IR shot, a steeply tilted head — these carry little real facial
information, and what ArcFace produces from them is a **generic** embedding. Generic
embeddings resemble each other regardless of who is in the picture. Keep two such photos of
two different people, and those two become measurably harder to tell apart.

This is not theoretical. On one household gallery the two most similar people sat at
**0.411** against a threshold of 0.45 — a margin of 0.039. Removing three photos (two IR
night shots, one hard profile) dropped it to **0.368**, widening the margin to 0.052.
Before that, one of the two was in fact published under the other's name.

FaceID therefore checks every reference against the *other* people in your gallery:

* **When a photo is added** — from review, from upload, from the history scan. Anything too
  close to someone else is set aside immediately rather than enrolled.
* **On demand for the existing gallery** — Settings → *Keeping the gallery clean* →
  **check gallery now**. It works iteratively: after each removal the remaining photos are
  re-scored, so it only sets aside as many as it has to.

The limit follows your threshold: `match_threshold - cross_risk_margin` (default margin
0.05, so 0.45 → 0.40). Change the threshold and the limit moves with it. Set
`cross_risk_margin: -1` to switch the check off.

Set-aside photos of this kind are marked with the name they clash with and carry the
reason, e.g. *"too close to Eli (0.411) — a reference this ambiguous makes the two
confusable"*. Restoring one is a click away, and the tooltip says what it costs you.

**Why not just delete them?** Because the judgement is statistical, not visual. A photo
that scores 0.41 against another person may still be a perfectly good likeness that you
have a reason to keep. Setting it aside makes the trade-off visible and reversible;
deleting would make it silent and final.

## References that do not resemble their own person

The check above has a blind spot, and it cost a misidentification here five days after it
shipped.

A photo in my own gallery — taken from above, showing mostly the back of a head — was
published under my name when a **different** person walked through the door. Against her
live face it reached **0.576**, well past the threshold of 0.45.

The cross-check had seen that photo and let it pass at **0.368**, just under its limit. It
was not wrong. It compares *stored photo against stored photo*, and a **live** face comes
far closer than any stored photo of the same person does. Gallery-vs-gallery is a lower
bound on the real risk, and this case shows by how much: 0.368 measured, 0.576 in reality.

The stronger signal needed no second person at all. That photo's average similarity to my
own other 49 photos was **−0.011**, where **0.265** is normal for me — the single
worst-fitting photo in my own gallery:

| | |
|---|---|
| average similarity to its own person | **−0.011** |
| normal for that person (median) | 0.265 |
| rank among that person's 49 photos | **0 — last** |
| similarity to the stranger it matched | 0.576 |

That is the whole mechanism in four numbers. A reference that barely resembles the person
it belongs to contains almost no face information, and an embedding without face
information matches **everyone** a little. It cannot help its own person — it can only
attract other people's faces.

So FaceID also checks each reference against **the rest of that person's own photos**,
in the same pass and at the same three moments (on add, at startup, and via *check gallery
now*).

**Why a ratio rather than a fixed number.** How alike a person's photos normally are
depends entirely on how varied the shots are — across the people in one household gallery
the median ran from 0.23 to 0.47. A photo is set aside when it falls below
`self_outlier_ratio` (default **0.25**) of *that person's* median, and only for people with
at least **5** photos, below which a median means nothing. `self_outlier_ratio: -1` turns
the check off.

**This does not punish unusual angles** — that distinction is the whole reason the default
sits at 0.25. A genuinely useful photo from an awkward angle still lands around 0.10–0.20
(≈40–60 % of its person's median) and is kept, deliberately, because it covers a pose
nothing else does. What falls out is the range below a quarter of the median: overexposed
IR frames, heads seen from above, faces pointed at the floor. On the gallery here, 3 of 188
photos across 13 people.

Set-aside photos of this kind are marked ⚠ and carry the numbers, e.g. *"barely resembles
the other photos of Christian (−0.011 where 0.265 is normal for this person)"*.

**Does it actually fix anything?** Replayed against the real event: with that one photo set
aside, the same face no longer matches me at all — I drop out of the top three entirely —
and it is correctly recognised as the right person at 0.460. One reference photo, one wrong
identification.

## Practical tips

- **Poor recognition from one angle?** Add a photo taken from *that* angle. Being unusual,
  it scores low similarity to the rest and is automatically kept — as long as a face is
  actually visible in it. A shot where the face is turned away carries nothing to match
  and is set aside instead (see above); an unusual *view of a face* is exactly what you
  want, an unusual *absence of a face* is not.
- **Want more/fewer references per person?** Change **Max photos per person** in Settings.
  Higher keeps more variety but costs a little RAM/CPU; the default of 40 is plenty for
  a household.
- **Curating by hand?** Restore the set-aside photos you want, delete the ones you don't —
  the cap only acts on *new* additions, so a gallery you've hand-tuned stays as you left it
  until you add more.

## Two kinds of duplicate

**Remove duplicates** looks for two different things, because they need different tools:

1. **The same image twice** — detected by a perceptual hash of the picture itself. This
   catches cases face-similarity *cannot* see: if the identical crop is stored twice, the
   two entries may carry embeddings of different faces, so the recognizer sees no
   similarity at all while your eyes see an obvious duplicate. Such a reference can't be
   judged on its own and is set aside.
2. **Near-identical faces** — detected by embedding similarity, with the sensitivity
   slider (see below).

## Removing duplicates on demand

The per-person cap only acts when you go *over* it. But even under the limit, several
near-identical photos add nothing to recognition. **Settings → Remove duplicates** scans
every person and sets aside photos near-identical to one you already have:

- A **Duplicate sensitivity** slider controls how strict "near-identical" is, with a live
  preview of how many photos would be set aside. **Important:** small camera crops score
  much lower than phone photos — two near-identical doorbell frames may only be ~0.66
  similar (a phone would be 0.95+). So on camera data, useful values are around
  **0.60–0.70**, not 0.9. Use the live preview to dial it to your cameras.
- Of each too-similar pair, the **more redundant** one is set aside, so a diverse set
  always remains.
- Everything goes to the set-aside area — fully reversible.

It's a button, not an automatic step: you decide when to compact a gallery.

## It won't pile up forever

Set-aside photos are capped too: FaceID keeps only the most recent **`trimmed_keep`** per
person (default 10, in Settings) and deletes older ones. So even after years of a person
walking past the camera, the set-aside area stays small. A **clear all** button per person
removes them on demand.

Note: recognizing a face live does **not** add it to the gallery — only *you* do, by
assigning or uploading. Walking past the camera costs nothing in storage.

## Under the hood

- Similarity is cosine similarity between L2-normalized ArcFace embeddings — the same
  512-dimensional face vectors used for recognition itself.
- "Most isolated" = lowest mean cosine similarity to a photo's five nearest neighbours
  among the person's other embeddings.
- Set-aside photos and their embeddings live in `data/persons/<slug>/_trimmed/`
  (`log.json` records the reason, timestamp and similarity), so a restore is exact — the
  original embedding is put back, not recomputed.
