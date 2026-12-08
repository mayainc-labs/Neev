# Neev introduction video

Scripts that make the product video from the running app. The storyboard and narration are in `script.md` and `narration.json`. Media files go to `work/` and `out/`. Git ignores these folders.

## What you need

- macOS `say` with the voice "Aman" (English, India), and `ffmpeg` with libx264.
- `npm install` in this folder (Playwright). The scripts use the cached Chromium build, so they download no browser.
- The showcase data in the database `bricksprime_showcase`:
  `cd backend && APP_ENV=local DATABASE_URL=…/bricksprime_showcase uv run python -m app.cli seed-showcase director@example.test`
- Three servers from `.claude/launch.json`: `backend-demo` (port 8011, director), `backend-yard` (port 8012, yard user Vikas), and `frontend-demo` (port 3000).

## Steps

1. `sh voice.sh`: narration, one WAV file for each scene.
2. `sh music.sh`: the background music.
3. `node cards.mjs`: the title cards.
4. Save a copy of the data before the first recording:
   `docker compose exec -T db pg_dump -U bricksprime -Fc bricksprime_showcase > video/work/showcase-base.dump`
5. `node record.mjs`: the app scenes. Scenes 04, 07 and 08 change the data. To record them again, run `sh reset-db.sh` first, then record 04, 07 and 08 in that order.
6. `node build.mjs`: the full video, `out/neev-intro-draft.mp4`. To use other music, set `MUSIC=/path/to/file.wav`.

## Change the voice

Put your own recordings in `work/voice/<scene-id>.wav` (the ids are in `narration.json`) and run `node build.mjs` again. Each scene becomes as long as its narration.

## Hindi version

The Hindi voice comes from Indic Parler-TTS (`ai4bharat/indic-parler-tts`, Apache 2.0). The script uses the Parler worker and the Python environments of the Drumroll project (`~/Developer/drumroll`, or set `DRUMROLL=`). The app scenes are the same; the cards and the voice are in Hindi.

1. `node voice-hi.mjs`: Hindi narration from `narration-hi.json`, one sentence at a time, in `work/voice-hi/`. Voice: `SPEAKER=Aman` (also Rohit, Divya, Rani).
2. `~/Developer/drumroll/.venv/bin/python -I check-hi.py`: Whisper listens to each sentence and compares it with the text. Whisper writes English trade words (GST, claim) in Latin letters, so such a line can get a low score and still be correct. To make one scene again: `SEED=11 node voice-hi.mjs 06-trip`.
3. `LANG_CODE=hi node cards.mjs`: Hindi cards in `work/cards-hi/`.
4. `LANG_CODE=hi node build.mjs`: `out/neev-intro-hi-draft.mp4`.
