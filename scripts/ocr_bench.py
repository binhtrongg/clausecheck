"""Benchmark OCR on 5 images: CER, diacritic errors and cost (budget 0.05 USD).

From apps/api:
  PYTHONPATH=.:../.. uv run python ../../scripts/ocr_bench.py [--images DIR]

--images takes a directory of NAME.png|jpg with the correct text in NAME.txt. Without it, five
images are rendered from the dev attachments. Rendered images are cleaner than photos, so
treat their numbers as an upper bound on quality.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import textwrap
from dataclasses import dataclass
from pathlib import Path

from eval.metrics.ocr import OcrScore, score
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.composition import build_container
from app.config import Settings
from app.providers import build_primary_ocr, deepseek_price
from ports.errors import PortError
from ports.vision_ocr import VisionOCR

ATTACHMENTS = Path(__file__).resolve().parents[1] / "eval/golden/attachments"
# Attachments of dev questions only; the others belong to the frozen test set.
DEV_DOCUMENTS = ("email_xin_nghi_03.md", "hop_dong_02_dao_tao.md")
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
BUDGET_USD = 0.05
PROMPT_TOKENS_PER_IMAGE = 1000


@dataclass(frozen=True)
class Sample:
    name: str
    data: bytes
    mime_type: str
    text: str


def render(text: str, font_size: int) -> Image.Image:
    lines = [wrapped for raw in text.splitlines() for wrapped in (textwrap.wrap(raw, 80) or [""])]
    height = font_size + 8
    image = Image.new("RGB", (font_size * 46, 40 + height * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, font_size)
    for index, line in enumerate(lines):
        draw.text((20, 20 + height * index), line, font=font, fill="black")
    return image


def encode(image: Image.Image, kind: str, quality: int = 90) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, kind, quality=quality)
    return buffer.getvalue()


def rendered_samples() -> list[Sample]:
    email, contract = ((ATTACHMENTS / name).read_text(encoding="utf-8") for name in DEV_DOCUMENTS)
    tilted = render(email, 22).rotate(2, expand=True, fillcolor="white")
    blurred = render(contract, 22).filter(ImageFilter.GaussianBlur(1.0))
    small = render(email, 22).resize((600, render(email, 22).height * 600 // 1012))
    return [
        Sample("email-clean", encode(render(email, 22), "PNG"), "image/png", email),
        Sample("contract-clean", encode(render(contract, 22), "PNG"), "image/png", contract),
        Sample("email-tilted", encode(tilted, "PNG"), "image/png", email),
        Sample("contract-blurred", encode(blurred, "PNG"), "image/png", contract),
        Sample("email-lowres-jpeg", encode(small, "JPEG", 35), "image/jpeg", email),
    ]


def directory_samples(directory: Path) -> list[Sample]:
    types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    images = sorted(p for p in directory.iterdir() if p.suffix.lower() in types)
    return [
        Sample(
            p.stem,
            p.read_bytes(),
            types[p.suffix.lower()],
            p.with_suffix(".txt").read_text(encoding="utf-8"),
        )
        for p in images
    ]


async def measure(engine: VisionOCR, samples: list[Sample]) -> None:
    scores: list[OcrScore] = []
    for sample in samples:
        try:
            pages = await engine.extract(sample.data, sample.mime_type)
        except PortError as exc:
            print(f"{engine.model_id} {sample.name}: FAILED {exc}")
            continue
        result = score(sample.text, "\n".join(page.text for page in pages))
        scores.append(result)
        print(
            f"{engine.model_id} {sample.name}: CER {result.cer:.4f} "
            f"diacritic errors {result.diacritic_errors}/{result.characters}"
        )
    if scores:
        total = OcrScore(
            sum(s.characters for s in scores),
            sum(s.edits for s in scores),
            sum(s.diacritic_errors for s in scores),
        )
        print(
            f"{engine.model_id} TOTAL ({len(scores)}/{len(samples)}): CER {total.cer:.4f} "
            f"diacritic errors {total.diacritic_errors}"
        )


async def run(samples: list[Sample]) -> None:
    settings = Settings(ocr_provider="deepseek", max_run_usd=BUDGET_USD)
    container = build_container(settings)
    price = deepseek_price(settings)
    worst = len(samples) * price.cost(
        PROMPT_TOKENS_PER_IMAGE,
        settings.generator_max_output_tokens,
        price.peak_multiplier,
    )
    container.meter.check(usd=worst)
    for provider in ("deepseek", "tesseract"):
        chosen = settings.model_copy(update={"ocr_provider": provider})
        engine = build_primary_ocr(chosen, container.meter, container.clock)
        await measure(engine, samples)
    used = container.meter.run
    print(f"cost {used.cost_usd:.6f} USD (worst case estimate {worst:.4f})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path)
    args = parser.parse_args()
    asyncio.run(run(directory_samples(args.images) if args.images else rendered_samples()))


if __name__ == "__main__":
    main()
