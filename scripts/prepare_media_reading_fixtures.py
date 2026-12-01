"""Freeze synthetic originals and separate expected meaning; no model contacts."""

import argparse
import hashlib
import io
import json
import random
import subprocess
import wave
from array import array
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def voice(path: Path, text: str, *, noisy: bool) -> None:
    aiff = path.with_suffix(".aiff")
    subprocess.run(["/usr/bin/say", "-r", "150", "-o", str(aiff), text], check=True, timeout=30)
    try:
        frames = []
        with av.open(str(aiff)) as source:
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in source.decode(audio=0):
                frames.extend(resampler.resample(frame))
            frames.extend(resampler.resample(None))
        data = b"".join(bytes(f.planes[0])[: f.samples * 2] for f in frames)
        if noisy:
            samples, rng = array("h", data), random.Random(11)
            for n in range(len(samples)):
                samples[n] = max(-32768, min(32767, samples[n] + rng.randint(-1300, 1300)))
            data = samples.tobytes()
        with wave.open(str(path), "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(16000)
            target.writeframes(data)
    finally:
        aiff.unlink(missing_ok=True)


def prepare(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    voice(
        directory / "plant-voice.wav",
        (
            "I work on packing line two. Yesterday a batch stopped, but I don't know which line. "
            "Quantity complete does not mean ready. After a grade change, Noor checks the label "
            "against the order. I don't know if this is approved procedure."
        ),
        noisy=False,
    )
    voice(
        directory / "digital-noisy-voice.wav",
        (
            "At Alpen, build seventeen passed means tests finished, not release approval. "
            "Priya checks the rollback owner before release. I don't know whether it went out."
        ),
        noisy=True,
    )
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 34)
    bill = Image.new("RGB", (1400, 1000), "#eee8d5")
    draw = ImageDraw.Draw(bill)
    for n, line in enumerate(
        [
            "SYNTHETIC BILL - Quarry Materials",
            "Bill B-017    2026-11-08",
            "Item                  Quantity       Rate         Amount",
            "Limestone         17 tonnes      USD 40       USD 680",
            "Freight               1 trip             USD 90       USD 90",
            "Total: USD 770",
            "Payment status: not stated",
            "Receive approval separately",
        ]
    ):
        draw.text((65, 60 + n * 95), line, fill="black", font=font)
    draw.text((65, 850), "Delivery date: 12 Nov  ->  14 Nov", fill="black", font=font)
    draw.line((310, 870, 430, 870), fill="black", width=4)
    bill.rotate(3, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white").save(
        directory / "bill-photo.png"
    )
    observation = Image.new("RGB", (1000, 700), "#e4e4e4")
    drawing = ImageDraw.Draw(observation)
    drawing.rectangle((120, 130, 850, 540), outline="black", width=5)
    drawing.rectangle((350, 250, 600, 500), fill="#c1272d", outline="black", width=3)
    drawing.line((100, 580, 900, 580), fill="black", width=6)
    observation.save(directory / "visual-observation.png")
    for name, mixed in [("scanned-bill.pdf", False), ("mixed-bill.pdf", True)]:
        out = io.BytesIO()
        canvas = Canvas(out, pagesize=(700, 500), invariant=1)
        if mixed:
            canvas.drawString(50, 430, "Synthetic handover: header page only")
            canvas.drawString(50, 400, "The next page contains the bill image.")
            canvas.showPage()
        canvas.drawImage(ImageReader(bill), 0, 0, width=700, height=500)
        canvas.showPage()
        canvas.save()
        (directory / name).write_bytes(out.getvalue())
    from scripts.run_media_reading_probe import NAMES

    (directory / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "media-reading-fixtures-v1",
                "language": "en",
                "fixtures": [
                    {
                        "name": name,
                        "sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest(),
                    }
                    for name in NAMES
                ],
            },
            indent=2,
        )
        + "\n"
    )
    (directory / "expected-private.json").write_text(
        json.dumps(
            {
                "purpose": "Synthetic author expectations for manual comparison; never model input",
                "plant": [
                    "work context Line2; incident line unknown",
                    "complete != ready",
                    "grade change label/order check by Noor; approval unknown",
                ],
                "digital": [
                    "build17 tests finished",
                    "approval distinct",
                    "Priya checks rollback owner",
                    "release occurrence unknown",
                ],
                "bill": [
                    "17 tonnes USD680",
                    "freight USD90",
                    "total USD770",
                    "delivery12Nov changed14Nov",
                    "receipt/payment/approval not established",
                ],
                "pdf": [
                    "scanned bill has no embedded answer text",
                    "mixed PDF page1 header and page2 bill",
                ],
                "visual": [
                    "red rectangle inside outline above black line; no real fault/cause/location"
                ],
                "limits": "English TTS/synthetic noise; not employees, plant noise, "
                "phones or other languages",
            },
            indent=2,
        )
        + "\n"
    )
    print(directory / "manifest.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    prepare(parser.parse_args().output)
