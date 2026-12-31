(() => {
  const main = document.querySelector('main#quarto-document-content');
  if (!main) return;

  const svgNS = 'http://www.w3.org/2000/svg';
  const bounds = ['x', 'y', 'width', 'height'];
  let active;
  let nextId = 0;

  function readBox(element) {
    const box = bounds.map(key => element?.getAttribute(key));
    if (box.some(value => !value?.trim() || !Number.isFinite(Number(value)))) return;
    const [x, y, width, height] = box.map(Number);
    if (width > 0 && height > 0) return { x, y, width, height };
  }

  async function screenshotCrop(url, description) {
    const response = await fetch(url, { mode: 'same-origin' });
    if (!response.ok) return;
    const documentSVG = new DOMParser().parseFromString(await response.text(), 'image/svg+xml');
    const source = documentSVG.documentElement;
    if (source.namespaceURI !== svgNS || source.localName !== 'svg') return;

    // The Excalidraw export's yellow outline marks the region of the original raster.
    const raster = source.querySelector(':scope > image');
    const outline = source.querySelector(':scope > rect[stroke="#ffd166"]');
    const region = readBox(outline);
    const image = readBox(raster);
    const href = raster?.getAttribute('href') || raster?.getAttributeNS('http://www.w3.org/1999/xlink', 'href');
    if (!region || !image || !/^data:image\/(?:png|jpeg);base64,/.test(href) ||
        region.x < image.x || region.y < image.y ||
        region.x + region.width > image.x + image.width || region.y + region.height > image.y + image.height) return;

    // Build a new viewport; never insert the fetched SVG markup into the page.
    const crop = document.createElementNS(svgNS, 'svg');
    crop.setAttribute('viewBox', bounds.map(key => region[key]).join(' '));
    crop.setAttribute('role', 'img');
    crop.setAttribute('aria-label', description);
    const pixels = document.createElementNS(svgNS, 'image');
    for (const key of bounds) pixels.setAttribute(key, raster.getAttribute(key));
    pixels.setAttribute('href', href);
    crop.append(pixels);
    return crop;
  }

  function restore() {
    if (!active) return;
    active.panel.hidden = true;
    active.button.setAttribute('aria-pressed', 'false');
    active = undefined;
  }

  async function addLens(image) {
    const url = new URL(image.src);
    if (url.origin !== location.origin || !/\/images\/diagrams\/(?:[^/]+\/)+(?:lupa-[^/]+|colab-guia)\.svg$/.test(url.pathname)) return;
    const description = image.alt || 'Captura de Colab';
    const crop = await screenshotCrop(url, description);
    if (!crop) return;

    const panel = document.createElement('div');
    panel.className = 'code-lens-crop';
    panel.hidden = true;
    do {
      panel.id = `code-lens-region-${++nextId}`;
    } while (document.getElementById(panel.id));
    panel.append(crop);

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'code-lens-button';
    button.setAttribute('aria-controls', panel.id);
    button.setAttribute('aria-pressed', 'false');
    button.setAttribute('aria-label', `Ampliar detalle: ${description.split(' En la lupa:')[0]}`);
    const icon = document.createElement('span');
    icon.className = 'code-lens-icon';
    icon.setAttribute('aria-hidden', 'true');
    button.append(icon, 'Ampliar detalle');

    const figure = image.closest('figure');
    const caption = figure.querySelector(':scope > figcaption');
    figure.insertBefore(button, caption);
    figure.insertBefore(panel, caption);

    button.addEventListener('click', () => {
      const wasActive = active?.button === button;
      restore();
      if (!wasActive) {
        panel.hidden = false;
        button.setAttribute('aria-pressed', 'true');
        active = { panel, button };
      }
    });
  }

  for (const image of main.querySelectorAll('figure img:is([src*="/lupa-"], [src$="/colab-guia.svg"])')) {
    // If the crop cannot be loaded, the original figure and lightbox remain available.
    addLens(image).catch(() => {});
  }

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.defaultPrevented || !active) return;
    if (event.target.closest?.('.modal, [role="dialog"], #fullscreen-box') ||
        document.querySelector('.modal.show, #fullscreen-box.visible, body.glightbox-open')) return;
    restore();
  }, true);
})();
