"""Conversión local y exportación; el módulo no requiere una interfaz gráfica."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os
import tempfile
from threading import Event
from typing import Callable

PDF_CHUNK_SIZE = 10
OCR_LANGUAGES = {
    "Español": ["es"],
    "English": ["en"],
    "Español + English": ["es", "en"],
}
Log = Callable[[str], None]
Progress = Callable[[float], None]


@dataclass(frozen=True)
class LocalOptions:
    ocr: bool = False
    ocr_language: str = "Español"
    formulas: bool = False
    heading_hierarchy: bool = False
    accelerator: str = "auto"


@dataclass
class ConvertedDocument:
    markdown: str
    incomplete: bool = False
    cancelled: bool = False
    pages: set[int] = field(default_factory=set)


def build_converter(options: LocalOptions):
    # La carga pesada se hace en el hilo de trabajo al iniciar una tarea,
    # no al abrir la ventana.
    from docling.datamodel.accelerator_options import AcceleratorOptions, AcceleratorDevice
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        EasyOcrOptions,
        HeadingHierarchyOptions,
        PdfPipelineOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    devices = {
        "auto": AcceleratorDevice.AUTO,
        "cpu": AcceleratorDevice.CPU,
        "cuda": AcceleratorDevice.CUDA,
    }
    if options.accelerator not in devices:
        raise ValueError("Acelerador inválido. Usa auto, cpu o cuda.")
    if options.accelerator == "cuda":
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA no disponible. Revisa setup_gpu.bat o utiliza run.bat (CPU).")

    pipeline_options = PdfPipelineOptions(
        do_table_structure=True,
        do_ocr=options.ocr,
        do_formula_enrichment=options.formulas,
        heading_hierarchy_options=HeadingHierarchyOptions(
            enabled=options.heading_hierarchy,
        ),
        accelerator_options=AcceleratorOptions(device=devices[options.accelerator]),
        document_timeout=3600,
        enable_remote_services=False,
    )
    if options.ocr:
        pipeline_options.ocr_options = EasyOcrOptions(
            lang=OCR_LANGUAGES[options.ocr_language],
            force_full_page_ocr=True,
        )
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF, InputFormat.DOCX],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)},
    )


def page_range_label(page_numbers) -> str:
    numbers = sorted(set(page_numbers))
    if not numbers:
        return ""
    ranges = []
    start = end = numbers[0]
    for number in numbers[1:]:
        if number == end + 1:
            end = number
        else:
            ranges.append(f"{start} a {end}" if start != end else str(start))
            start = end = number
    ranges.append(f"{start} a {end}" if start != end else str(start))
    return ", ".join(ranges)


def status_value(result) -> str:
    return str(getattr(result.status, "value", result.status)).lower()


def event_value(event, field: str) -> str:
    value = getattr(event, field, "")
    return str(getattr(value, "value", value))


def convert_pdf_blocks(converter, source, total_pages: int, stop: Event,
                       log: Log = print, progress: Progress = lambda _: None,
                       chunk_size: int = PDF_CHUNK_SIZE) -> ConvertedDocument:
    """Conserva la estrategia de bloques y valida páginas realmente convertidas."""
    if total_pages <= 0 or chunk_size <= 0:
        raise ValueError("No hay páginas para convertir o el bloque no es válido.")
    sections: list[str] = []
    pages: set[int] = set()
    incomplete = False
    cancelled = False
    for start in range(1, total_pages + 1, chunk_size):
        if stop.is_set():
            incomplete = cancelled = True
            label = page_range_label(range(start, total_pages + 1))
            sections.append(f"> **CONVERSIÓN CANCELADA:** páginas {label} sin procesar.")
            log(f"[WARN] Conversión cancelada; páginas {label} sin procesar.")
            break
        end = min(start + chunk_size - 1, total_pages)
        log(f"    - Extrayendo páginas {start} a {end}...")

        phase = None

        def on_progress(event, first=start, last=end):
            nonlocal phase
            kind = event_value(event, "kind")
            if kind == "page_completed":
                # Los hilos pueden terminar páginas fuera de orden.
                count = min(last - first + 1, event.completed_pages)
                progress((first - 1 + count) / total_pages)
                if not event.success:
                    log(f"    [WARN] Página {event.page_no}: procesamiento fallido.")
            elif kind == "enrichment_progress":
                log(f"    - {event.label}: {event.completed_items}/{event.total_items}")
            elif kind == "phase_started":
                phase = event_value(event, "phase")
                if phase in {"initialize", "assemble"}:
                    log(f"    - Fase Docling: {phase}")

        requested = set(range(start, end + 1))
        converted: set[int] = set()
        try:
            result = converter.convert(
                source, page_range=(start, end), raises_on_error=False,
                progress_callback=on_progress,
            )
            # ConversionResult.pages contiene solo las páginas que terminaron,
            # a diferencia de los placeholders que puede incluir document.pages.
            converted = {page.page_no for page in result.pages} & requested
            md = result.document.export_to_markdown()
            if md.strip():
                sections.append(md)
            pages.update(converted)
            missing = requested - converted
            if missing:
                incomplete = True
                label = page_range_label(missing)
                sections.append(
                    f"> **ADVERTENCIA DE CONVERSIÓN:** páginas {label} faltantes por error en la conversión."
                )
                log(f"    [ERROR] Páginas {label} faltantes en el Markdown.")
            status = status_value(result)
            if status != "success" or getattr(result, "errors", []):
                incomplete = True
                if not missing:
                    sections.append(
                        f"> **ADVERTENCIA DE CONVERSIÓN:** el bloque de páginas {start} a {end} "
                        f"terminó con estado {status} o errores; revisar este bloque."
                    )
                log(f"    [WARN] Bloque {start}-{end}: {status}; revisar errores.")
            if not md.strip():
                incomplete = True
                sections.append(
                    f"> **ADVERTENCIA DE CONVERSIÓN:** bloque {start} a {end} sin contenido Markdown; revisar."
                )
                log(f"    [WARN] Bloque {start}-{end} sin texto Markdown.")
        except Exception as exc:
            incomplete = True
            sections.append(
                f"> **ADVERTENCIA DE CONVERSIÓN:** páginas {start} a {end} faltantes por error en la conversión."
            )
            log(f"    [ERROR] Bloque {start}-{end} falló: {type(exc).__name__}: {exc}")
            if phase == "initialize" and end < total_pages:
                label = page_range_label(range(end + 1, total_pages + 1))
                sections.append(
                    f"> **ADVERTENCIA DE CONVERSIÓN:** páginas {label} sin procesar: "
                    "el motor no pudo inicializarse."
                )
                log("[ERROR] No se repite la inicialización fallida en los bloques restantes.")
                progress(end / total_pages)
                break
        progress(end / total_pages)

    # Una cancelación durante el último bloque no significa que falten páginas:
    # se conserva el resultado y se indica que se solicitó parar el trabajo.
    if stop.is_set() and not cancelled:
        cancelled = True
        incomplete = True
        sections.append("> **CONVERSIÓN CANCELADA:** se recibió una solicitud de cancelación durante el último bloque.")
    return ConvertedDocument(
        "\n\n".join(sections) + "\n",
        incomplete=incomplete, cancelled=cancelled, pages=pages,
    )


def convert_docx(converter, source, stop: Event,
                 log: Log = print, progress: Progress = lambda _: None) -> ConvertedDocument:
    if stop.is_set():
        return ConvertedDocument("> **CONVERSIÓN CANCELADA:** documento sin procesar.\n", True, True)
    result = converter.convert(source, raises_on_error=False)
    md = result.document.export_to_markdown()
    incomplete = status_value(result) != "success" or bool(getattr(result, "errors", [])) or not md.strip()
    if incomplete:
        log(f"[WARN] Word: estado {status_value(result)} o contenido incompleto; revisar.")
        md += (f"\n\n> **ADVERTENCIA DE CONVERSIÓN:** Word terminó con estado "
               f"{status_value(result)}, errores o sin contenido; revisar el documento.\n")
    if stop.is_set():
        md += "\n\n> **CONVERSIÓN CANCELADA:** se recibió una solicitud de cancelación.\n"
    progress(1.0)
    return ConvertedDocument(md, incomplete or stop.is_set(), stop.is_set())


def write_unique_markdown(output_dir: Path, source: Path, markdown: str,
                          incomplete: bool = False) -> Path:
    """Escribe primero en temporal, reserva un nombre sin sobrescribir y publica."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    base = Path(source).stem
    suffix = ".partial.md" if incomplete else ".md"
    temp: Path | None = None
    target: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output_dir,
            prefix=".docling-", suffix=".tmp", delete=False,
        ) as f:
            temp = Path(f.name)
            f.write(markdown)
            f.flush()
            os.fsync(f.fileno())
        for index in range(1, 100001):
            numbered = base if index == 1 else f"{base}_{index}"
            candidate = output_dir / (numbered + suffix)
            try:
                # La reserva exclusiva evita colisiones entre ejecuciones.
                with candidate.open("xb"):
                    pass
                target = candidate
                break
            except FileExistsError:
                continue
        if target is None:
            raise OSError("No se encontró un nombre de salida disponible.")
        try:
            os.replace(temp, target)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def apply_anchored_insertion(markdown: str, descriptions: list[dict]) -> str:
    """Solo inserta en un ancla inequívoca; si no, conserva página en un anexo."""
    import re

    inserts: dict[int, list[str]] = {}
    unanchored = []
    for i, item in enumerate(sorted(descriptions, key=lambda x: x["page_num"]), 1):
        caption = item["description"].strip()
        page = item["page_num"]
        if not caption or caption == ".":
            continue
        if "$$" in caption:
            insertion = f"\n\n**[ECUACIÓN (Análisis Visual) - Pág. {page}]**\n\n{caption}\n\n"
        else:
            quote = caption.replace("\n", "\n> ")
            insertion = f"\n\n> **FIGURA {i} (Análisis Visual) - Pág. {page}:** {quote}\n\n"
        anchor_lines = [
            line.strip() for line in item.get("anchor", "").splitlines()
            if line.strip() and not line.lstrip().startswith("|")
        ]
        position = None
        if anchor_lines:
            # Coincidencia por línea completa, con prefijo de título opcional;
            # los saltos/sangrías de Markdown pueden haber cambiado.
            def pattern(line):
                return r"^[ \t]*(?:#{1,6}[ \t]+)?" + re.escape(line) + r"[ \t]*$"

            queries = [r"\n[ \t]*\n?".join(pattern(line) for line in anchor_lines[-2:])]
            if len(anchor_lines) > 1:
                queries.append(pattern(anchor_lines[-1]))
            for query in queries:
                matches = list(re.finditer(query, markdown, flags=re.MULTILINE))
                if len(matches) == 1:
                    position = matches[0].end()
                    break
                if len(matches) > 1:
                    # No confiar en una línea todavía más corta si el contexto
                    # más completo se repite (por ejemplo, índice y cuerpo).
                    break
        if position is None:
            unanchored.append((page, caption))
        else:
            inserts.setdefault(position, []).append(insertion)

    # Buscar todas las anclas sobre el Markdown original, nunca sobre texto
    # generado por Gemini. Inserción inversa para no invalidar posiciones.
    for position in sorted(inserts, reverse=True):
        markdown = markdown[:position] + "".join(inserts[position]) + markdown[position:]
    if unanchored:
        markdown += "\n\n---\n# COMPLEMENTO DE ELEMENTOS NO ANCLADOS\n"
        for page, caption in unanchored:
            if "$$" in caption:
                markdown += f"\n\n**[ECUACIÓN - Pág. {page}]**\n\n{caption}\n"
            else:
                quote = caption.replace("\n", "\n> ")
                markdown += f"\n\n> **[ANÁLISIS - Pág. {page}]**\n> {quote}\n"
    return markdown
