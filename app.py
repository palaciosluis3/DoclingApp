import customtkinter as ctk
from tkinter import filedialog
import threading
import os
import queue
import tempfile
from pathlib import Path
from dotenv import load_dotenv, set_key

from converter_core import (
    OCR_LANGUAGES, LocalOptions, build_converter, convert_pdf_blocks,
    convert_docx, write_unique_markdown, apply_anchored_insertion,
)
from gemini_visual import (
    DEFAULT_MODEL, DEFAULT_RPM, GEMINI_MODELS, GeminiVisual, VisualUnavailable,
    VisualImageError, VisualCancelled, validate_rpm,
)

APP_DIR = Path(__file__).resolve().parent
ENV_FILE = APP_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE)


# Configuración Estética Cyberpunk Premium (v3.0)
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG_COLOR = "#080808"
ACCENT_GREEN = "#39ff14"
ACCENT_CYAN = "#00f3ff"
ACCENT_RED = "#ff003c"
CORNER_RADIUS = 15

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("DOCLING GPU // NEON CONVERTER")
        self.geometry("1020x870")
        self.minsize(900, 750)
        self.configure(fg_color=BG_COLOR)

        self.protocol("WM_DELETE_WINDOW", self.safe_exit)

        self.stop_event = threading.Event()
        self.running = False
        self.exit_requested = False
        self.events = queue.SimpleQueue()
        self.selected_files = []
        self.output_dir = APP_DIR / "MD_results"
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "")

        # Las funciones remotas y los enriquecimientos costosos son optativos.
        self.use_visual_analysis = ctk.BooleanVar(value=False)
        self.use_ocr = ctk.BooleanVar(value=False)
        self.ocr_language = ctk.StringVar(value="Español")
        self.use_formulas = ctk.BooleanVar(value=False)
        self.use_heading_hierarchy = ctk.BooleanVar(value=False)

        saved_model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
        self.gemini_model = ctk.StringVar(
            value=saved_model if saved_model in GEMINI_MODELS else DEFAULT_MODEL
        )
        try:
            rpm = validate_rpm(os.getenv("GEMINI_RPM", DEFAULT_RPM))
        except (ValueError, TypeError):
            rpm = DEFAULT_RPM
        self.gemini_rpm = ctk.StringVar(value=str(rpm))

        self._build_ui()
        self.after(50, self._drain_events)

    def _build_ui(self):
        # Header modernizado
        self.header = ctk.CTkFrame(self, fg_color="#111111", corner_radius=0, height=60)
        self.header.pack(fill="x", side="top")
        self.header.pack_propagate(False)

        self.lbl_title = ctk.CTkLabel(self.header, text="◆ DOCLING CYBER-CONVERTER", 
                                     font=("Consolas", 18, "bold"), text_color=ACCENT_CYAN)
        self.lbl_title.pack(side="left", padx=30)

        self.btn_hard_exit = ctk.CTkButton(self.header, text="✕", width=40, height=40,
                                          font=("Arial", 18, "bold"),
                                          corner_radius=8,
                                          fg_color="transparent", 
                                          hover_color=ACCENT_RED,
                                          text_color="#ffffff", 
                                          command=self.safe_exit)
        self.btn_hard_exit.pack(side="right", padx=10)

        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=30, pady=20)

        # Panel de API Key
        self.api_frame = ctk.CTkFrame(self.main_container, fg_color="#121212", 
                                     corner_radius=CORNER_RADIUS, border_width=1, border_color="#222222")
        self.api_frame.pack(fill="x", pady=(0, 8), ipady=5)

        self.lbl_api = ctk.CTkLabel(self.api_frame, text="GEMINI API KEY:", font=("Consolas", 11), text_color=ACCENT_CYAN)
        self.lbl_api.pack(side="left", padx=20)

        self.ent_api = ctk.CTkEntry(self.api_frame, fg_color="#0f0f0f", border_color="#333333", 
                                   text_color="#ffffff", font=("Consolas", 11), show="*")
        self.ent_api.pack(side="left", padx=10, fill="x", expand=True)
        self.ent_api.insert(0, self.gemini_api_key)

        self.btn_save_api = ctk.CTkButton(self.api_frame, text="GUARDAR", width=80,
                                         fg_color="#1a1a1a", border_color=ACCENT_CYAN, border_width=1,
                                         text_color=ACCENT_CYAN, hover_color="#002233", command=self.save_api_key)
        self.btn_save_api.pack(side="right", padx=20)

        self.model_frame = ctk.CTkFrame(self.main_container, fg_color="#121212",
                                        corner_radius=CORNER_RADIUS)
        self.model_frame.pack(fill="x", pady=(0, 12), ipady=4)
        ctk.CTkLabel(self.model_frame, text="MODELO LITE:", text_color=ACCENT_CYAN,
                     font=("Consolas", 11)).pack(side="left", padx=(16, 5))
        self.model_menu = ctk.CTkOptionMenu(
            self.model_frame, variable=self.gemini_model, values=list(GEMINI_MODELS),
            fg_color="#1a1a1a", button_color="#333333", width=235,
            font=("Consolas", 11),
        )
        self.model_menu.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(self.model_frame, text="LÍMITE LOCAL RPM:", text_color=ACCENT_CYAN,
                     font=("Consolas", 11)).pack(side="left", padx=(0, 5))
        self.rpm_entry = ctk.CTkEntry(self.model_frame, textvariable=self.gemini_rpm, width=50)
        self.rpm_entry.pack(side="left")
        ctk.CTkLabel(self.model_frame, text="Cuota real: AI Studio",
                     text_color="#aaaaaa", font=("Consolas", 10)).pack(side="left", padx=12)

        self.ctrl_frame = ctk.CTkFrame(self.main_container, fg_color="#121212", 
                                      corner_radius=CORNER_RADIUS, border_width=1, border_color="#222222")
        self.ctrl_frame.pack(fill="x", pady=(0, 20), ipady=15)

        self.btn_select = ctk.CTkButton(self.ctrl_frame, text="CARGAR ARCHIVOS", corner_radius=10,
                                        fg_color="#1a1a1a", border_color=ACCENT_CYAN, border_width=1,
                                        text_color=ACCENT_CYAN, hover_color="#002233", command=self.select_files)
        self.btn_select.pack(side="left", padx=20, expand=True, fill="x")

        self.btn_start = ctk.CTkButton(self.ctrl_frame, text="EJECUTAR CONVERSION", corner_radius=10,
                                       fg_color="#1a1a1a", border_color=ACCENT_GREEN, border_width=1,
                                       text_color=ACCENT_GREEN, hover_color="#002211", command=self.start_conversion)
        self.btn_start.pack(side="left", padx=20, expand=True, fill="x")

        self.btn_cancel = ctk.CTkButton(self.ctrl_frame, text="ABORTAR", corner_radius=10,
                                        fg_color="#1a1a1a", border_color=ACCENT_RED, border_width=1,
                                        text_color=ACCENT_RED, hover_color="#330000", command=self.cancel_conversion)
        self.btn_cancel.pack(side="left", padx=20, expand=True, fill="x")
        self.btn_cancel.configure(state="disabled")

        # Checkboxes de opciones
        self.opt_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.opt_frame.pack(fill="x", pady=(0, 10))
        
        self.chk_visual = ctk.CTkCheckBox(self.opt_frame, text="ACTIVAR ANÁLISIS VISUAL (GEMINI + PDFPLUMBER) • ENVÍA RECORTES A GOOGLE", 
                                         variable=self.use_visual_analysis,
                                         font=("Consolas", 11),
                                         fg_color=ACCENT_CYAN, hover_color="#002233",
                                         text_color="#ffffff", border_color="#444444")
        self.chk_visual.pack(side="top", anchor="w", padx=10, pady=5)

        self.chk_ocr = ctk.CTkCheckBox(self.opt_frame, text="ACTIVAR OCR DE PÁGINA COMPLETA (EasyOCR)",
                                         variable=self.use_ocr,
                                         font=("Consolas", 11),
                                         fg_color=ACCENT_CYAN, hover_color="#002233",
                                         text_color="#ffffff", border_color="#444444")
        self.chk_ocr.pack(side="top", anchor="w", padx=10, pady=5)

        self.ocr_language_frame = ctk.CTkFrame(self.opt_frame, fg_color="transparent")
        self.ocr_language_frame.pack(side="top", anchor="w", padx=10, pady=5)
        ctk.CTkLabel(self.ocr_language_frame, text="IDIOMA OCR:",
                     font=("Consolas", 11), text_color=ACCENT_CYAN).pack(side="left", padx=(0, 10))
        self.ocr_language_menu = ctk.CTkOptionMenu(
            self.ocr_language_frame, variable=self.ocr_language,
            values=list(OCR_LANGUAGES), fg_color="#1a1a1a",
            button_color="#333333", button_hover_color="#004444",
            text_color="#ffffff", font=("Consolas", 11), width=190,
        )
        self.ocr_language_menu.pack(side="left")

        self.enrich_frame = ctk.CTkFrame(self.opt_frame, fg_color="transparent")
        self.enrich_frame.pack(side="top", anchor="w", padx=10, pady=4)
        self.chk_formulas = ctk.CTkCheckBox(
            self.enrich_frame, text="FÓRMULAS A LATEX (LOCAL)",
            variable=self.use_formulas, font=("Consolas", 11),
            fg_color=ACCENT_CYAN, hover_color="#002233",
        )
        self.chk_formulas.pack(side="left", padx=(0, 20))
        self.chk_headings = ctk.CTkCheckBox(
            self.enrich_frame, text="INFERIR JERARQUÍA DE TÍTULOS (PDF)",
            variable=self.use_heading_hierarchy, font=("Consolas", 11),
            fg_color=ACCENT_CYAN, hover_color="#002233",
        )
        self.chk_headings.pack(side="left")

        ctk.CTkLabel(self.opt_frame,
                     text="Gemini usa tu proyecto: si tiene facturación habilitada, puede generar cargos.",
                     font=("Consolas", 10), text_color="#999999").pack(anchor="w", padx=10)

        self.lbl_files = ctk.CTkLabel(self.main_container, text="〉ARCHIVOS EN COLA", font=("Consolas", 12, "bold"), text_color="#666666")
        self.lbl_files.pack(anchor="w")
        
        self.txt_files = ctk.CTkTextbox(self.main_container, height=115, corner_radius=CORNER_RADIUS,
                                       fg_color="#0f0f0f", text_color="#aaaaaa", border_color="#222222", border_width=1, 
                                       font=("Consolas", 11))
        self.txt_files.pack(fill="x", pady=(0, 20))
        self.txt_files.configure(state="disabled")

        self.progressbar = ctk.CTkProgressBar(self.main_container, height=12, progress_color=ACCENT_GREEN, 
                                             fg_color="#111111", border_width=0, corner_radius=6)
        self.progressbar.pack(fill="x", pady=(0, 20))
        self.progressbar.set(0)

        self.lbl_log = ctk.CTkLabel(self.main_container, text="〉SYSTEM LOG", font=("Consolas", 12, "bold"), text_color=ACCENT_GREEN)
        self.lbl_log.pack(anchor="w")

        self.txt_log = ctk.CTkTextbox(self.main_container, corner_radius=CORNER_RADIUS,
                                     fg_color="#0f0f0f", text_color=ACCENT_GREEN, border_color="#113311", border_width=1,
                                     font=("Consolas", 11))
        self.txt_log.pack(fill="both", expand=True, pady=(0, 10))
        self.txt_log.configure(state="disabled")

        self.log_message("[OK] Sistema armado. Interfaz v3.0")

    def log_message(self, msg):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"> {msg}\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def save_api_key(self):
        key = self.ent_api.get().strip()
        try:
            rpm = validate_rpm(self.gemini_rpm.get())
            model = self.gemini_model.get()
            if model not in GEMINI_MODELS:
                raise ValueError("Modelo Gemini no admitido.")
            ENV_FILE.touch(exist_ok=True)
            if key:
                set_key(str(ENV_FILE), "GEMINI_API_KEY", key)
                self.gemini_api_key = key
            set_key(str(ENV_FILE), "GEMINI_MODEL", model)
            set_key(str(ENV_FILE), "GEMINI_RPM", str(rpm))
            self.log_message("[OK] Configuración guardada en .env." if key
                             else "[OK] Modelo y RPM guardados; no se cambió la API Key.")
        except (ValueError, OSError) as exc:
            self.log_message(f"[WARN] No se pudo guardar: {type(exc).__name__}.")

    def select_files(self):
        files = filedialog.askopenfilenames(title="Seleccionar Archivos", 
                                           filetypes=[("Archivos soportados", "*.pdf *.docx"), ("PDF", "*.pdf"), ("Word", "*.docx")])
        if files:
            self.selected_files = list(files)
            self.update_file_list()
            self.log_message(f"Cargados {len(self.selected_files)} archivos.")

    def update_file_list(self):
        self.txt_files.configure(state="normal")
        self.txt_files.delete("1.0", "end")
        for f in self.selected_files:
            self.txt_files.insert("end", f + "\n")
        self.txt_files.configure(state="disabled")

    def cancel_conversion(self):
        if self.running:
            self.stop_event.set()
            self.btn_cancel.configure(state="disabled")
            self.log_message("ABORTANDO… se terminará el bloque o solicitud en curso y se conservará lo recuperado.")

    def start_conversion(self):
        if not self.selected_files or self.running:
            if not self.selected_files:
                self.log_message("ERROR: No hay archivos.")
            return

        visual_requested = self.use_visual_analysis.get()
        try:
            rpm = validate_rpm(self.gemini_rpm.get()) if visual_requested else DEFAULT_RPM
        except (TypeError, ValueError):
            self.log_message("[WARN] Límite local RPM inválido: escribe un número entero entre 1 y 60.")
            return

        local = LocalOptions(
            ocr=self.use_ocr.get(), ocr_language=self.ocr_language.get(),
            formulas=self.use_formulas.get(), heading_hierarchy=self.use_heading_hierarchy.get(),
            accelerator=os.getenv("DOCLING_ACCELERATOR", "auto").lower(),
        )
        self.stop_event.clear()
        self.running = True
        self.progressbar.set(0)
        self.btn_select.configure(state="disabled")
        self.btn_start.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        # Cualquier dato de los widgets se captura antes de arrancar el hilo.
        threading.Thread(
            target=self._process_files,
            args=(list(self.selected_files), local, visual_requested,
                  self.ent_api.get().strip(), self.gemini_model.get(), rpm),
            daemon=True,
        ).start()

    def _emit(self, kind, value=None):
        self.events.put((kind, value))

    def _drain_events(self):
        # Tk solo se toca desde su hilo principal; ni Docling ni Gemini acceden
        # directamente a los widgets.
        for _ in range(200):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.log_message(value)
            elif kind == "progress":
                self.progressbar.set(value)
            elif kind == "done":
                self._on_process_complete()
                if self.exit_requested:
                    return
        self.after(50, self._drain_events)

    def _process_files(self, selected_files, options, visual_requested, api_key, model, rpm):
        visual = None
        visual_failure = None
        log = lambda message: self._emit("log", message)
        done = partial = failed = skipped = 0
        try:
            if visual_requested:
                log(f"[INFO] Gemini: {model}; límite local {rpm} solicitudes/min. La cuota depende del proyecto.")
                try:
                    visual = GeminiVisual(api_key, model, rpm)
                except VisualUnavailable as exc:
                    visual_failure = str(exc)
                except Exception:
                    visual_failure = "No se pudo iniciar el SDK de Gemini. Verifica instalación y configuración."
                if visual_failure:
                    log(f"[WARN] {visual_failure} Se conservará la conversión local.")
            else:
                log("[INFO] Análisis visual remoto desactivado.")

            log(f"Configurando Docling (acelerador: {options.accelerator})…")
            converter = build_converter(options)
            if options.ocr:
                log(f"[INFO] EasyOCR de página completa. Idioma: {options.ocr_language}.")
            if options.formulas:
                log("[INFO] Enriquecimiento local de fórmulas activado.")
            if options.heading_hierarchy:
                log("[INFO] Jerarquía de títulos activada; se infiere por cada bloque de PDF.")

            total = len(selected_files)
            for idx, file_path in enumerate(selected_files):
                if self.stop_event.is_set():
                    skipped += total - idx
                    break
                source = Path(file_path)
                is_pdf = source.suffix.lower() == ".pdf"
                log(f"[{source.name}] Procesando…")
                wants_visual = is_pdf and visual_requested

                def progress(value, first=idx, local_weight=0.80 if wants_visual else 0.95):
                    self._emit("progress", (first + local_weight * min(1.0, value)) / total)

                try:
                    if is_pdf:
                        import pdfplumber
                        with pdfplumber.open(source) as pdf:
                            total_pages = len(pdf.pages)
                        log(f"  〉PDF detectado ({total_pages} págs). Procesando por bloques…")
                        result = convert_pdf_blocks(
                            converter, source, total_pages, self.stop_event, log, progress,
                        )
                    elif source.suffix.lower() == ".docx":
                        result = convert_docx(converter, source, self.stop_event, log, progress)
                    else:
                        raise ValueError("Formato no soportado.")

                    final_md = result.markdown
                    incomplete = result.incomplete or self.stop_event.is_set()
                    visual_issues = []
                    descriptions = []
                    if wants_visual:
                        try:
                            if self.stop_event.is_set():
                                visual_issues.append("Análisis visual cancelado.")
                            elif visual_failure:
                                visual_issues.append(visual_failure)
                            elif visual is not None:
                                # Aísla recortes por documento/ejecución. El contexto
                                # temporal se limpia incluso si hay errores.
                                with tempfile.TemporaryDirectory(prefix="docling-visual-") as temp_dir:
                                    entries, extraction_issues = self.extract_pdfplumber_protocol(
                                        source, Path(temp_dir), result.pages,
                                    )
                                    visual_issues.extend(extraction_issues)
                                    if entries:
                                        log(f"  〉Analizando {len(entries)} recortes con Gemini…")
                                    else:
                                        log("  〉No hay imágenes filtradas en las páginas convertidas.")
                                    for i, entry in enumerate(entries):
                                        if self.stop_event.is_set():
                                            visual_issues.append(f"{len(entries) - i} recortes sin analizar por cancelación.")
                                            break
                                        log(f"    - Img {i + 1}/{len(entries)} (Pág. {entry['page_num']})…")
                                        try:
                                            desc = visual.analyze(entry["path"], self.stop_event, log)
                                            if desc != ".":
                                                descriptions.append({**entry, "description": desc})
                                        except VisualImageError as exc:
                                            visual_issues.append(f"Pág. {entry['page_num']}: {exc}")
                                            log(f"    [WARN] {visual_issues[-1]}")
                                        except VisualCancelled:
                                            visual_issues.append(f"{len(entries) - i} recortes sin analizar por cancelación.")
                                            break
                                        except VisualUnavailable as exc:
                                            visual_failure = str(exc)
                                            visual_issues.append(
                                                f"{visual_failure} {len(entries) - i} recortes sin analizar."
                                            )
                                            log(f"    [WARN] {visual_failure}")
                                            break
                                        except Exception:
                                            # Conservar siempre el Markdown local, aunque
                                            # una respuesta del proveedor sea inesperada.
                                            visual_failure = "Error inesperado en análisis visual; se detiene este lote de API."
                                            visual_issues.append(visual_failure)
                                            break
                                        self._emit("progress", (idx + 0.80 + 0.15 * (i + 1) / len(entries)) / total)

                        except Exception as exc:
                            visual_issues.append(f"Fallo en el análisis visual ({type(exc).__name__}); se conserva la conversión local.")
                    if descriptions:
                        try:
                            final_md = apply_anchored_insertion(final_md, descriptions)
                        except Exception as exc:
                            visual_issues.append(f"No se pudieron insertar descripciones ({type(exc).__name__}).")
                    if visual_issues:
                        incomplete = True
                        final_md += "\n\n> **ADVERTENCIA DE ANÁLISIS VISUAL:** resultado parcial.\n"
                        for issue in visual_issues:
                            final_md += f"> - {issue}\n"
                    if self.stop_event.is_set() and not result.cancelled:
                        incomplete = True
                        final_md += "\n\n> **CONVERSIÓN CANCELADA:** se detuvo el trabajo antes de finalizar.\n"
                    output_path = write_unique_markdown(self.output_dir, source, final_md, incomplete=incomplete)
                    if incomplete:
                        partial += 1
                        log(f"INCOMPLETO: {source.name}. Revisa {output_path.name}")
                    else:
                        done += 1
                        log(f"SUCCESS: {source.name} → {output_path.name}")
                except Exception as exc:
                    failed += 1
                    log(f"ERROR en {source.name}: {type(exc).__name__}: {exc}")

                self._emit("progress", (idx + 1) / total)
            if visual is not None:
                log(f"[INFO] Solicitudes Gemini realizadas: {visual.requests} (incluye reintentos).")
        except Exception as exc:
            log(f"ERROR CRÍTICO: {type(exc).__name__}: {exc}")
            skipped = max(0, len(selected_files) - done - partial - failed)
        finally:
            if visual is not None:
                try:
                    visual.close()
                except Exception:
                    log("[WARN] No se pudo cerrar el cliente de Gemini.")
            log(f"Lote terminado: {done} completos, {partial} parciales, {failed} fallidos y {skipped} sin procesar.")
            self._emit("done")

    def extract_pdfplumber_protocol(self, filepath, temp_dir, allowed_pages):
        """Mantiene el extractor probado de bitmaps y registra cualquier fallo."""
        import pdfplumber

        img_data = []
        issues = []
        try:
            with pdfplumber.open(filepath) as pdf:
                img_count = 0
                for page in pdf.pages:
                    if self.stop_event.is_set():
                        issues.append("Extracción de recortes cancelada.")
                        break
                    if page.page_number not in allowed_pages:
                        continue
                    try:
                        images = page.images
                        for img in images:
                            if self.stop_event.is_set():
                                issues.append("Extracción de recortes cancelada.")
                                break
                            w, h = float(img["width"]), float(img["height"])
                            if w < 45 or h < 45 or max(w, h) / min(w, h) > 10:
                                continue
                            img_count += 1
                            try:
                                image_path = temp_dir / f"visual_{img_count}.png"
                                x0, top, x1, bottom = img["x0"], img["top"], img["x1"], img["bottom"]
                                px0, ptop, px1, pbottom = page.bbox
                                bbox = (max(px0, x0), max(ptop, top), min(px1, x1), min(pbottom, bottom))
                                if bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
                                    raise ValueError("Recorte fuera de página")
                                page.crop(bbox).to_image(resolution=200).save(image_path)
                                text_above = ""
                                if bbox[1] > ptop:
                                    text_above = page.crop((px0, ptop, px1, bbox[1])).extract_text() or ""
                                lines = [line.strip() for line in text_above.splitlines() if len(line.strip()) > 10]
                                if not lines and bbox[3] < pbottom:
                                    # Texto inferior: no usarlo para una inserción
                                    # posterior equivocada; enviar al anexo con página.
                                    anchor = ""
                                else:
                                    anchor = "\n".join(lines[-2:])
                                img_data.append({
                                    "path": image_path, "anchor": anchor,
                                    "page_num": page.page_number,
                                })
                            except Exception as exc:
                                issues.append(f"Pág. {page.page_number}, recorte {img_count}: {type(exc).__name__}.")
                    except Exception as exc:
                        issues.append(f"Pág. {page.page_number}: extracción visual fallida ({type(exc).__name__}).")
                    finally:
                        # Libera caché de la página; los recortes ya están en disco.
                        page.close()
        except Exception as exc:
            issues.append(f"Extracción pdfplumber incompleta ({type(exc).__name__}).")
        return img_data, issues

    def _on_process_complete(self):
        self.running = False
        self.btn_select.configure(state="normal")
        self.btn_start.configure(state="normal")
        self.btn_cancel.configure(state="disabled")
        if self.exit_requested:
            self.destroy()

    def safe_exit(self):
        if self.running:
            self.exit_requested = True
            self.cancel_conversion()
            self.log_message("Cerrando cuando termine el bloque o la solicitud actual.")
        else:
            self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()
