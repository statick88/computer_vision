(() => {
  const main = document.querySelector('main#quarto-document-content');
  if (!main || !Array.from(main.querySelectorAll('a[href]')).some(link =>
    link.protocol === 'https:' && link.hostname === 'colab.research.google.com'
  )) return;

  const blocks = main.querySelectorAll(
    'pre:is(.python, .language-python), pre:has(> code:is(.python, .language-python))'
  );
  let active;
  let nextId = 0;

  function restore() {
    if (!active) return;
    active.block.classList.remove('code-lens-enlarged');
    active.button.setAttribute('aria-pressed', 'false');
    active = undefined;
  }

  for (const block of blocks) {
    if (block.closest('.modal, #fullscreen-box')) continue;
    // Quarto's copy and fullscreen controls depend on their existing code siblings.
    const scaffold = block.closest('.code-copy-outer-scaffold') || block.closest('div.sourceCode') || block;
    if (!block.id) {
      let id;
      do {
        id = `code-lens-block-${++nextId}`;
      } while (document.getElementById(id));
      block.id = id;
    }

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'code-lens-button';
    button.setAttribute('aria-controls', block.id);
    button.setAttribute('aria-pressed', 'false');
    const icon = document.createElement('span');
    icon.className = 'code-lens-icon';
    icon.setAttribute('aria-hidden', 'true');
    button.append(icon, 'Ampliar código');
    scaffold.before(button);

    button.addEventListener('click', () => {
      const wasActive = active?.button === button;
      restore();
      if (!wasActive) {
        block.classList.add('code-lens-enlarged');
        button.setAttribute('aria-pressed', 'true');
        active = { block, button };
      }
    });
  }

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.defaultPrevented || !active) return;
    // Leave Escape in existing overlays to their own controls.
    if (event.target.closest?.('.modal, [role="dialog"], #fullscreen-box') ||
        document.querySelector('.modal.show, #fullscreen-box.visible')) return;
    restore();
  });
})();
