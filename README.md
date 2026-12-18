# Computer Vision — De Píxeles a IA Multimodal

Especialización en Visión por Computador construida con **Quarto**. 12 sesiones organizadas en 5 módulos, 9 laboratorios prácticos, quizzes por módulo, quiz final y proyecto integrador. Stack: Python, OpenCV, PyTorch, Ultralytics YOLO y Google Colab.

## Estructura del repositorio

```text
.
├── _quarto.yml              # Configuración del libro Quarto
├── index.qmd                # Portada y mapa del curso
├── about.qmd                # Autor y enfoque pedagógico
├── SETUP.qmd                # Configuración del entorno
├── glosario.qmd             # Glosario técnico con referencias cruzadas
├── licencia.qmd             # Licencia CC BY-NC-SA 4.0
├── modulos/
│   ├── modulo1/sesion1.qmd, sesion2.qmd
│   ├── modulo2/sesion3.qmd, sesion4.qmd, sesion5.qmd
│   ├── modulo3/sesion6.qmd, sesion7.qmd, sesion8.qmd
│   ├── modulo4/sesion9.qmd, sesion10.qmd
│   └── modulo5/sesion11.qmd, sesion12.qmd
├── lab-practicos/           # 9 laboratorios guiados
├── quizzes/                 # 5 quizzes de módulo + quiz final
├── evaluacion/              # Proyecto final y rúbrica
├── css/styles.css           # Estilos personalizados
├── theme.scss               # Tema Solar personalizado
├── _extensions/             # Extensiones Quarto
└── .github/workflows/       # GitHub Actions → GitHub Pages
```

## GitHub Pages

https://statick88.github.io/computer_vision/

## Desarrollo local

Requisitos: [Quarto](https://quarto.org) ≥ 1.9.

El libro incluye fragmentos del [repositorio de prácticas](https://github.com/statick88/computer_vision_practicas). Antes de renderizar por primera vez, descarga la revisión que usa GitHub Actions:

```bash
git clone https://github.com/statick88/computer_vision_practicas.git _practice-code
git -C _practice-code checkout --detach 21bf74bceafcb5e214b42b7a857b318eba8d43fb
```

```bash
# Vista previa con recarga en vivo
quarto preview

# Renderizar el sitio a docs/
quarto render --to html --no-execute
```

El sitio generado queda en `docs/` y se publica automáticamente en GitHub Pages al hacer push a `main` mediante `.github/workflows/main.yml`.

## Convenciones de contenido

- **Idioma**: páginas en español; identificadores de código y nombres de variables en inglés.
- **Sesiones**: cada `sesionN.qmd` sigue una estructura común (objetivos de Bloom, prerrequisitos, activación, teoría, práctica guiada, desafío anti-IA, síntesis, autoevaluación, referencias).
- **Código**: ejemplos ejecutables en Google Colab; comentarios en inglés o español neutro.
- **Cross-references**: usar `@sec-*` para referencias internas entre sesiones, labs y quizzes.
- **Commits**: Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`), sin atribución a IA.

## Licencia

Contenido bajo [CC BY-NC-SA 4.0](licencia.qmd); código de ejemplo bajo MIT.
