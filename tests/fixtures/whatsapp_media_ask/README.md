# WhatsApp media-backed Ask practical fixtures

These four unique facts avoid the earlier F-77 answer and make source leakage easy to detect:

| Case | Question | Oracle location |
| --- | --- | --- |
| Plain text / database | What is the approved maintenance window for Project Juniper? | Native database Evidence/State: `04:40 UTC on Tuesdays` |
| Audio as a document | What access phrase is stated in the attached audio document? | `audio_document.wav`: `Lumen four one eight` |
| Image | What inventory variance is shown in the attached image? | `image.png`: `37 units` |
| Bounded PDF | What renewal date is stated in the attached PDF? | `bounded.pdf`, page 2: `17 February 2027` |

For the three attachments, use the exact caption in `manifest.json`. The caption contains the
question but not its answer. Attach the WAV as a document/file when exercising the
audio-as-document provider boundary. The two-page PDF is inside the eight-page runtime bound.

The plain-text database fact must be authored through the native Evidence/Object/State APIs before
the question. Do not insert a Product Ask answer or model receipt directly. The attachment cases
must not seed their oracles into company State: their only admitted answer source is the native
Evidence published from the corresponding attachment, and the frozen Product Ask request must
contain exactly those media Evidence IDs in `context_evidence_ids`.

`scripts/prepare_whatsapp_media_ask_fixtures.py` validates a supplied recorded audio file and
regenerates the visual fixtures plus an auditable hash manifest. It contacts no database, Kafka,
WhatsApp, Codex, model, speech or vision provider:

```bash
uv run python scripts/prepare_whatsapp_media_ask_fixtures.py \
  --audio /absolute/path/to/recorded-audio.wav \
  --output /absolute/path/to/inert-fixtures
```

The committed WAV was synthesized locally with ffmpeg's built-in Flite filter. That makes the
source deterministic and intelligible without spending provider allowance. Provider-free scripted
tests prove mechanics only; a real speech-reader run remains a separate fidelity gate.

```bash
ffmpeg -hide_banner -loglevel error -f lavfi \
  -i "flite=text='The access phrase in this audio document is Lumen four one eight.':voice=slt" \
  -ar 16000 -ac 1 -c:a pcm_s16le -map_metadata -1 -y audio_document.wav
```

Do not use this directory as authority to enable the runtime or spend an allowance. Before any
authorized practical run, preserve the old Product Ask receipts, prepare a separately named finite
ledger, verify its `usage.json` reports zero physical calls, and inspect the independent durable
visual allowance/grant rows. Image and PDF each require one visual reservation; audio requires no
visual reservation. Every media-backed Ask can independently require a Product Ask call.
