# ⚡ DOCLING CYBER-CONVERTER

![License](https://img.shields.io/badge/license-MIT-blueviolet)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Docling](https://img.shields.io/badge/docling-2.159.2-ff69b4)

**DOCLING APP** convierte PDF y DOCX en Markdown listo para LLMs, manteniendo la interfaz de escritorio Cyberpunk y el procesamiento local, con enriquecimiento visual remoto optativo.

## Novedades de la versión 3.0

- Docling 2.159.2 y Google Gen AI SDK 3.12.0; Gemini 3.5 Flash-Lite como modelo visual predeterminado.
- Progreso por página mediante los nuevos eventos de Docling y preservación del control de páginas faltantes en bloques de diez.
- Reconocimiento local opcional de fórmulas LaTeX y de jerarquía de encabezados PDF. La jerarquía se infiere por bloque, no sobre todo el documento.
- Conversión local conservada cuando falla la parte visual; resultado parcial identificado como **.partial.md** y con advertencias dentro del archivo.
- Nombres de salida únicos sin sobrescribir, escritura mediante temporal y cancelación cooperativa.
- Límite local de solicitudes Gemini por minuto, reintentos acotados, y deduplicación de recortes idénticos dentro de un lote. No se cambia automáticamente de modelo.

## Instalación en Windows

Python **3.11 o superior**; se recomienda 3.11 o 3.12 por la disponibilidad de ruedas de PyTorch. El SDK reciente de Gemini requiere como mínimo 3.11. Conserva tu backup y actualiza el repositorio. Los scripts crean entornos nuevos, **sin modificar los anteriores** (venv y venv_gpu).

### CPU

1. Ejecuta **setup.bat**: crea venv_v3, instala PyTorch CPU, las dependencias fijadas y verifica las importaciones.
2. Ejecuta **run.bat**. Para ver una consola de depuración, usa **run.bat debug**.

### GPU NVIDIA (CUDA)

1. Verifica tu GPU y controlador ([matriz de PyTorch](https://pytorch.org/get-started/locally/) y [guía Docling RTX](https://docling-project.github.io/docling/getting_started/rtx/)).
2. Ejecuta **setup_gpu.bat** para el canal cu124 (se conserva como opción predeterminada del proyecto), o **setup_gpu.bat cu128** / **setup_gpu.bat cu130** si tu hardware/controlador y Python admiten esa variante.
3. Ejecuta **run_gpu.bat** (cu124) o **run_gpu.bat cu128** / **run_gpu.bat cu130** para el entorno correspondiente. Con **run_gpu.bat cu124 debug** mantienes la consola visible.

Cada canal tiene su propia carpeta venv_gpu_v3_ seguida del canal. El instalador verifica la build CUDA y la disponibilidad de la GPU; no reemplaza silenciosamente CUDA por CPU. Si no está disponible, el perfil GPU falla de manera explícita y puedes usar el perfil CPU. Los scripts guardan las versiones locales resueltas en cada entorno virtual y no reportan éxito si falla una instalación.

Docling puede descargar sus modelos locales la primera vez que se necesitan; las conversiones siguientes pueden reutilizar la caché. Fórmulas y OCR son más costosos que una conversión normal.

## Uso

1. Selecciona uno o varios archivos PDF o DOCX.
2. **OCR de página completa** (EasyOCR, español/inglés) para PDFs escaneados. Se mantiene desactivado por defecto para no reprocesar innecesariamente PDFs con texto nativo.
3. Activa **FÓRMULAS A LATEX (LOCAL)** o la inferencia de jerarquía de títulos si las necesitas. El modo de fórmulas usa el enriquecimiento nativo de Docling, no el proveedor remoto.
4. Opcionalmente, activa el análisis visual Gemini descrito abajo.
5. Pulsa **EJECUTAR CONVERSIÓN**; el progreso, fases y advertencias aparecen en la ventana.
6. Las salidas están en **MD_results/** junto a la aplicación. Se conservan versiones anteriores; los resultados incompletos o cancelados llevan sufijo .partial.md. Revisa las advertencias y el resultado frente al original antes de usarlo como evidencia o entrada de un LLM.

Cancelar espera a que termine el bloque de Docling o la solicitud HTTP que ya está en curso. El programa no se cierra por fuerza ni abandona los temporales deliberadamente. El timeout de Docling no equivale a una interrupción inmediata.

## Análisis visual con Gemini (opcional)

- Crea tu clave en [Google AI Studio](https://aistudio.google.com/), introdúcela en el campo **GEMINI API KEY** y pulsa **GUARDAR** para persistirla junto con el modelo y RPM.
- Modelo predeterminado: [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), modelo estable que ofrece nivel gratuito y razonamiento mínimo por defecto. Dispone de buena capacidad para análisis documental. Las alternativas manuales son gemini-3.1-flash-lite (retirada anunciada para mayo de 2027) y gemini-2.5-flash-lite (puede no estar habilitado para proyectos nuevos). No se utilizará un modelo alternativo sin seleccionarlo.
- El campo **LÍMITE LOCAL RPM** se configura según tu propia cuota (10 por defecto, 1–60 admitidas). Este es solo un límite local conservador: RPM/TPM/RPD reales dependen del proyecto y modelo; consulta [límites de Gemini](https://aistudio.google.com/docs/rate-limits). Si la cuota diaria se identifica como agotada, o persiste un 429 después de reintentos acotados, se detienen las solicitudes visuales del lote y se guarda la conversión local con advertencias.
- **Gratis no significa ilimitado.** El coste depende del proyecto vinculado a la clave. Si habilitaste facturación, las llamadas pueden generar cargos: configura el proyecto de nivel gratuito si deseas evitar consumo de pago. La app no activa facturación ni cambia de modelo automáticamente.
- Con el modo visual activado se envían a Google únicamente los recortes elegidos por el extractor (un recorte de un PDF escaneado podría equivaler a una página completa). No actives este modo para información que prefieras mantener local. Consulta [precios y uso de datos del nivel gratuito](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite#pricing).
- El archivo .env es local y contiene la clave en texto plano; está ignorado por Git. No lo compartas ni lo subas. El campo de clave se muestra enmascarado.
- Se preserva el extractor de pdfplumber para esta versión. Detecta bitmaps de tamaño suficiente, no necesariamente todos los gráficos vectoriales. Si no se identifica un ancla de texto inequívoca, la descripción se sitúa en un anexo con número de página. Las cifras inferidas por IA deben verificarse; para tablas se prefiere el contenido de Docling.

## Pruebas

    venv_v3\Scripts\python.exe -m unittest discover -s tests -v

Las pruebas unitarias verifican bloques y páginas faltantes, resultados parciales, cancelación, salidas sin sobrescritura, anclaje y gestión de cuota/caché Gemini con un cliente simulado. No requieren clave ni llamadas a Gemini. Para probar rendimiento y fidelidad local, compara con tu backup una muestra de documentos públicos representativos (tablas financieras, escaneos, fórmulas y gráficos) antes de retirar los entornos previos.

## Estructura

- app.py: interfaz de escritorio.
- converter_core.py: opciones Docling, validación de conversiones y exportación.
- gemini_visual.py: SDK visual y gestión de llamadas.
- setup*.bat, run*.bat: instalación y lanzamiento.
- tests/: regresiones automatizadas.
- MD_results/, .env y entornos: archivos locales ignorados.

MIT.
