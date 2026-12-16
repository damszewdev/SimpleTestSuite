"""Render a single question as a PNG for the editor preview."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ..images import resolve_image_path
from ..typst.render import RenderError


def _markup(value: str) -> str:
    return f"#eval({json.dumps(value, ensure_ascii=False)}, mode: \"markup\")"


def render_question_preview(
    text: str,
    answers: list[str],
    *,
    image_path: str | Path | None = None,
    image_root: Path | None = None,
    image_bytes: bytes | None = None,
) -> bytes:
    import pypdfium2 as pdfium
    import typst

    with tempfile.TemporaryDirectory(prefix="sts-question-") as raw:
        workdir = Path(raw)
        lines = [
            "#set page(width: 150mm, height: auto, margin: 6mm)",
            '#set text(font: "Libertinus Serif", size: 11pt)',
            _markup(text or " "),
            "#v(5pt)",
        ]
        source: tuple[bytes, str] | None = None
        if image_bytes:
            source = image_bytes
        elif image_path:
            path = resolve_image_path(image_root, image_path)
            source = path.read_bytes() if path is not None else None
        if source is not None:
            import io

            from PIL import Image

            target = workdir / "image.png"
            try:
                Image.open(io.BytesIO(source)).save(target, format="PNG")
            except Exception as exc:  # noqa: BLE001 - shown by the editor
                raise RenderError(f"Nie można odczytać zdjęcia: {exc}") from exc
            lines.append(f"#image(\"{target.name}\", width: 110mm)")
            lines.append("#v(5pt)")
        for index, answer in enumerate(answers):
            letter = chr(ord("A") + index)
            lines.append(f"#text(weight: \"bold\")[{letter}.] {_markup(answer)}")
            lines.append("#linebreak()")
        (workdir / "main.typ").write_text("\n".join(lines), "utf-8")
        pdf_path = workdir / "preview.pdf"
        try:
            typst.compile(str(workdir / "main.typ"), output=str(pdf_path), root=str(workdir))
        except Exception as exc:  # noqa: BLE001 - shown by the editor
            raise RenderError(f"Typst compilation failed: {exc}") from exc
        document = pdfium.PdfDocument(str(pdf_path))
        bitmap = document[0].render(scale=2.0)
        image = bitmap.to_pil()
        import io

        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()
