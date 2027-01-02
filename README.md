# mSkip

mSkip will find the commercials in recordings made by [mHub](https://github.com/Jator71/mHub), and learn from the ones you correct. It is part of the mSuite apps.

**mHub 0.46.0 or later can skip what it finds**, with a switch under Settings, Commercials, to Comskip and back. Your corrections always go first, and Comskip's breaks are used until mSkip has answered. What mSkip does:

- **Lessons:** it reads from mHub which recordings you corrected, and what each program had found in them.
- **Score:** it compares every program, and simple ways to combine them, with your corrections. mSkip has to beat these.
- **Finding:** it marks what pycommflag found, and what is outside the guide times. Where a break reaches the longest that pycommflag allows, pycommflag's own model and Comskip say how far it goes on. Comskip also counts where it leaves out a part beside a break that is no commercial, such as a promo or the credits, and where it alone has a break with no other near it. From your corrections it learns how long after those times shows really start and end, and in the score it is tested only on shows it hasn't learned from. Long events often run over, and so does what is recorded much longer than the guide says. There, both programs have to agree on what is marked after the guide time. Older recordings may also have an answer from LiveTV Ad Detector, which mHub no longer asks. There, two of the three have to agree. In events of two and a half hours or more, it also looks for the channel's logo: where that is gone for five minutes or longer, it is halftime, with the studio between the commercials, or the event is over. A logo that only flashes up in between doesn't end it. Where the stream itself gives a break away, as on some internet channels, mHub 0.37.1 or later sends that along, and it always counts.
- **Clues:** while you correct a recording, mHub's **Edit breaks** shows where the picture is black, where it is silent, where the channel's logo is, and where it looks like commercials. It also splits a part of the recording where a commercial most likely begins or ends.
- **Measurements:** it measures picture and sound once per recording with [pycommflag](https://github.com/b-pass/pycommflag) and keeps the result, so new ideas can be tried in seconds, also after the recording is deleted. In events of 2.5 hours or more where pycommflag finds no channel logo, it looks for the logo once more in its own way, one recording at a time and at no more than 25 MB a second.

mSkip only reads your recordings, and changes nothing in mHub.

## Your recordings stay private

Lessons and measurements come from your recordings, so they stay in mSkip's data folder on your server. They never belong in this repository, which is public.

## Setting it up

You need Docker on the server that runs mHub 0.29.0 or later. The examples keep mSkip's data in `/opt/docker/mSkip/data`.

1. Build the image. It takes a few minutes and 2 to 3 GB.

   ```
   docker build -t mskip https://github.com/Jator71/mSkip.git
   ```

2. Start it from a stack, [docker/stack.yml](docker/stack.yml). Give it the same recording folders as mHub, under the same names.

3. In mHub, under **Settings > Commercials**, tick **Also send recordings to mSkip** and click **Save**. mHub checks right away whether it answers. The page of each recording then shows what mSkip found beside the other programs. **Settings > Commercials** shows how well each does per channel, and older recordings can be sent from there.

To update it, build the image again and update the stack. `docker logs mskip` shows the version that runs, and so does `http://127.0.0.1:8767/version` on the server.

mHub sends each recording when it has finished, one after the other. mSkip measures it, which takes about as long as pycommflag does, and then gets your corrections and what Comskip found. It doesn't wait for an answer that isn't there: then it finds the breaks without it. Of pycommflag it needs no answer, because it measures that itself.

## Trying things by hand

These commands aren't needed for mHub. They work with the same data, also while the service runs.

1. Read the lessons from mHub. mHub also sends them along whenever it asks the service about a recording, so you only need this to score what you corrected since. mHub's container is called `mhub` here.

   ```
   docker run --rm mskip export-script | docker exec -i mhub node - | docker run --rm -i -v /opt/docker/mSkip/data:/data mskip save-lessons
   ```

2. See the score.

   ```
   docker run --rm -v /opt/docker/mSkip/data:/data mskip score
   ```

3. Measure many recordings at once, corrected ones first. This runs in the background and takes about as long as pycommflag does: from minutes to more than an hour for each. Give it the same recording folders as mHub, under the same names. `docker logs -f mskip-measure` shows how far it is, and you can stop it at any time: the next time it goes on with what is missing. Only what was being measured starts over.

   ```
   docker run -d --rm --name mskip-measure --cpus 8 --cpu-shares 128 --memory 10g -v /opt/docker/mSkip/data:/data -v /opt/docker/mHub/recordings:/recordings:ro mskip measure --at-once 2
   ```

   More processors don't make one recording faster, because pycommflag only keeps one to three of them busy. More recordings at once do: `--at-once` says how many. Each needs about 5 GB, so raise `--memory` along with it, and leave enough for the rest of the server.

If you aren't sure about a correction, put the recording's number from the score in `unclear.txt` in the data folder, one per line. It is then left out of the totals.

## Reading the score

**Missed** is commercial time a program didn't mark, and **Wrong** is show time it did mark, the same as in mHub. **of it at start/end** is the missed part in the breaks at the very start and end of a recording, mostly leftovers of the shows before and after. **Either of the two** and **Both** combine pycommflag and Comskip. **+ guide times** also marks everything outside the show's times in the guide.

The answer a program gave first counts. One that learns may look again after your correction, when it already knows the result.

What LiveTV Ad Detector found in older recordings is left out of the score, also for mSkip, so the score says what you can expect on a new one.

## Licenses

mSkip is under the MIT license. [THIRD-PARTY.md](THIRD-PARTY.md) lists what its image uses from others.
