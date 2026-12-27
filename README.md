# mSkip

mSkip will find the commercials in recordings made by [mHub](https://github.com/Jator71/mHub), and learn from the ones you correct. It is part of the mSuite apps.

**It isn't used for skipping yet.** So far it only shows how well it would do:

- **Lessons:** it reads from mHub which recordings you corrected, and what each program had found in them.
- **Score:** it compares every program, and simple ways to combine them, with your corrections. mSkip has to beat these.
- **Finding:** it marks what pycommflag found, and what is outside the guide times. The other two programs only count where a break reaches the longest that pycommflag allows, to see how far it goes on. From your corrections it learns how long after those times shows really start and end, and in the score it is tested only on shows it hasn't learned from. For long events, which often run over, a guide time only counts when a program saw a break there.
- **Measurements:** it measures picture and sound once per recording with [pycommflag](https://github.com/b-pass/pycommflag) and keeps the result, so new ideas can be tried in seconds, also after the recording is deleted.

mSkip only reads your recordings and mHub's database, and changes nothing in mHub.

## Your recordings stay private

Lessons and measurements come from your recordings, so they stay in mSkip's data folder on your server. They never belong in this repository, which is public.

## Setting it up

You need Docker on the server that runs mHub 0.25.0 or later. The examples keep mSkip's data in `/opt/docker/mSkip/data`.

1. Build the image. It takes a few minutes and 2 to 3 GB.

   ```
   docker build -t mskip https://github.com/Jator71/mSkip.git
   ```

2. Read the lessons from mHub, whose container is called `mhub` here. Do this again whenever you have corrected more recordings.

   ```
   docker run --rm mskip export-script | docker exec -i mhub node - | docker run --rm -i -v /opt/docker/mSkip/data:/data mskip save-lessons
   ```

3. See the score.

   ```
   docker run --rm -v /opt/docker/mSkip/data:/data mskip score
   ```

4. Measure the recordings, corrected ones first. This runs in the background and takes about as long as pycommflag does: from minutes to more than an hour for each. Give it the same recording folders as mHub, under the same names. `docker logs -f mskip-measure` shows how far it is, and you can stop it at any time: the next time it goes on with what is missing. Only what was being measured starts over.

   ```
   docker run -d --rm --name mskip-measure --cpus 8 --cpu-shares 128 --memory 10g -v /opt/docker/mSkip/data:/data -v /opt/docker/mHub/recordings:/recordings:ro mskip measure --at-once 2
   ```

   More processors don't make one recording faster, because pycommflag only keeps one to three of them busy. More recordings at once do: `--at-once` says how many. Each needs about 5 GB, so raise `--memory` along with it, and leave enough for the rest of the server.

If you aren't sure about a correction, put the recording's number from the score in `unclear.txt` in the data folder, one per line. It is then left out of the totals.

## Reading the score

**Missed** is commercial time a program didn't mark, and **Wrong** is show time it did mark, the same as in mHub. **of it at start/end** is the missed part in the breaks at the very start and end of a recording, mostly leftovers of the shows before and after. **+ guide times** also marks everything outside the show's times in the guide.

The answer a program gave first counts. One that learns may look again after your correction, when it already knows the result.

## Licenses

mSkip is under the MIT license. [THIRD-PARTY.md](THIRD-PARTY.md) lists what its image uses from others.
