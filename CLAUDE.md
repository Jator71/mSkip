# mSkip notes for Claude

mSkip will be the commercial scanner for mHub (part of the mSuite apps), one that learns from corrections. The owner is Jay.

**This repository is public.** Nothing that comes from recordings goes in: no video, pictures, sound, measurements, corrections, titles or scores of real recordings, and nothing about the owner's server. `tests/test_private.py` only lets code and text files in.

## Decisions
- Own code, not a fork. pycommflag (MIT) is used as it is, at one exact version, through the functions in `mskip/firstpass.py`. Ideas and code of LiveTV Ad Detector may be reused (Unlicense).
- Jay approved the finding part, with guide times "when it's appropriate" (2026-12-27): only where they fit, so not blindly when a show ran over. Since 2026-12-27 mHub also shows what it finds, only to compare it (Jay). Using it for skipping, profiles per channel and the admin page wait for Jay's go-ahead.
- Lessons come from mHub's corrections. What the owner marks counts as a commercial, also studio segments in sports and leftovers of the shows before and after.
- A new version is only used if it scores better on corrected recordings it hasn't learned from.
- A later release also scans the recordings of Channels DVR, Jellyfin and Emby, also without mHub (Jay, 2026-12-27). So mHub is one source of recordings among others: only `mhub-export.js`, `lessons.py` and `serve.py` may know it.
- mSkip only reads recordings and mHub's database.
- CI publishes the image from `main` for the owner's Portainer, as `latest` and as its version, and it stays private (Jay, 2026-12-27). A workflow of a public repository would create it public, for good, so the owner created it by hand and `docker/publish.sh` checks that before it uploads. Never add the label `org.opencontainers.image.source`: it would link the image to this repository and its access. Others build it themselves, so `docker/stack.yml` and the README stay as they are.

## Map
- `mskip/breaks.py`: calculating with breaks. `compare` has to count like `compare` in mHub's `src/learning.ts`.
- `mskip/mhub-export.js`: runs inside mHub's container, because reading its database from outside while it runs is fragile, and because only the needed columns get out. It depends on mHub's tables `recordings`, `detections` and `shells`, and gives the same as `src/lessons.ts` there, in the time pycommflag measures in (from the start of the video, not of the sound).
- `mskip/lessons.py`: the lessons in the data folder. `mskip/score.py`: the score, and simple rules to combine programs, which mSkip has to beat. mHub retired LiveTV Ad Detector in 0.35.0 (2026-12-28): `find.py` still uses its old answers, but the score leaves them out (`as_new`), so it is what a new recording gets.
- `mskip/find.py`: finds the breaks. What it learns comes from the lessons each time and is never saved in this repository. `held_out` tests it by leaving out every recording with the same title. There are few recordings to learn from, so prefer simple rules with a reason: a logistic model over every second did worse, and so did letting the programs vote, once there were new recordings (a program that missed the breaks votes against them). The rules for the logo in events (`pauses`) were made after looking at four games, and all four use them, so only new games can prove them. They stay the same when their numbers are changed a little; keep that so. Many shows are without a logo for minutes, so it only counts in events. A guide time never marks the end of an event that may run over: skipping the end of a game is worse than showing some leftovers.
- `mskip/measure.py`, `mskip/firstpass.py`: pycommflag's first pass, kept in `measurements/mhub-<recording>`: `features.json.gz` (every frame), `chances.json` (every second) and `logo.json` (when the logo was there; made from the features where it is missing). `raw_predict` changes the volumes in the features it gets, and `post_predict` has to get those, as in pycommflag's own `predict`. One first pass uses about 4 GB for 1080 lines, mostly pictures waiting in its queue, so hardly more for longer recordings; that and not the processor limits `--at-once`.
- `mskip/clues.py`: what mHub's page for correcting breaks shows (Jay, 2026-12-28): where the logo, black, silence and likely commercials are, and the places where its Split list cuts, best first. Kept as `clues.json` and made again when `FORMAT` changes. It never decides what is found. Its times are the picture's, and mHub shifts them.

- `mskip/secondlook.py`: looks again for the logo where pycommflag found none in something of 2.5 hours or more, and keeps `logo-again.json`. pycommflag also searches the pictures between the whole ones when those come more than 1.1 seconds apart, and can miss a plain logo then; this takes whole pictures only. It needs only the recording, so older measurements get it too, the next time mHub asks. It reads slowly and one recording at a time, because the recordings may be on a network drive (the owner, 2026-12-28). Anything new that reads whole recordings has to do the same.
- `mskip/serve.py`: the service that mHub asks (`#skip` in its `src/detector.ts`). mHub sends the lessons in the form `mhub-export.js` prints, made by its own `src/lessons.ts`: change them together, with a new `FORMAT`. The service and the `measure` command may run side by side.
- A recording is only found with lessons from other shows (`others` in `find.py`), also in the service, so what mHub compares is what a new show would get.

## Checking
Raise `VERSION` in `mskip/__init__.py` in every pull request: it is how the owner sees which one is installed (2026-12-27).

`python -m unittest` needs only Python 3.13 and Node 24. The versions in `requirements.txt` are tested together: av 19 breaks pycommflag 517efbb. CI builds the image and runs the first pass in it on a generated video, which shows that it works, not that it finds anything.
