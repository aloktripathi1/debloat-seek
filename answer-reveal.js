/*
 * Debloat SEEK: per-question "Show answer" for reviewed assessments.
 *
 * "Hide assignment answers" hides every verdict, correct/expected mark and
 * submitted choice in a reviewed assessment. While it is on, this script adds
 * a button to each reviewed question. Pressing it reveals the answer for that
 * question only; pressing it again hides it. The hiding itself is done by
 * styles.css, which skips any .evaluated-answer carrying data-seek-revealed.
 *
 * Revealed questions are remembered in memory only, so a reload starts with
 * everything hidden again. SEEK's own markup is never removed or edited apart
 * from the data attribute and the button this script owns.
 */
(function () {
  'use strict';

  const root = document.documentElement;
  const VIEW = 'app-assessment-question-view';
  const REVEALED_ATTRIBUTE = 'data-seek-revealed';
  const BAR_CLASS = 'debloat-answer-bar';
  const BUTTON_CLASS = 'debloat-answer-toggle';

  const revealed = new Set();
  let scanScheduled = false;

  function answersHidden() {
    return root.getAttribute('data-seek-answers') === 'on';
  }

  function assessmentId() {
    try {
      return new URL(globalThis.location.href).searchParams.get('id') || globalThis.location.pathname;
    } catch (error) {
      return globalThis.location.pathname;
    }
  }

  // The list view labels each card; the paged view only shows one question at
  // a time, so the highlighted question chip names it.
  function questionNumber(evaluated) {
    const card = evaluated.closest('section.question-card');
    const label = card && card.querySelector('.question-label');
    const fromLabel = /Question\s+(\d+)/i.exec(label ? label.textContent : '');

    if (fromLabel) {
      return fromLabel[1];
    }

    const current = document.querySelector(
      `${VIEW} button.chip.is-current, ${VIEW} button.chip.current`
    );
    const fromChip = current
      && /(\d+)/.exec(current.getAttribute('aria-label') || current.textContent || '');

    return fromChip ? fromChip[1] : '0';
  }

  function questionKey(evaluated) {
    return `${assessmentId()}:${questionNumber(evaluated)}`;
  }

  function createBar() {
    const bar = document.createElement('div');
    const button = document.createElement('button');

    bar.className = BAR_CLASS;
    button.type = 'button';
    button.className = BUTTON_CLASS;
    bar.appendChild(button);

    return bar;
  }

  function render(evaluated, bar) {
    const isRevealed = revealed.has(questionKey(evaluated));
    const button = bar.querySelector(`.${BUTTON_CLASS}`);
    const label = isRevealed ? 'Hide answer' : 'Show answer';

    if (evaluated.hasAttribute(REVEALED_ATTRIBUTE) !== isRevealed) {
      if (isRevealed) {
        evaluated.setAttribute(REVEALED_ATTRIBUTE, '');
      } else {
        evaluated.removeAttribute(REVEALED_ATTRIBUTE);
      }
    }

    if (button.textContent !== label) {
      button.textContent = label;
    }

    button.setAttribute('aria-pressed', isRevealed ? 'true' : 'false');
  }

  // Idempotent: it only touches the DOM when something is out of date, so the
  // mutation observer below settles after a single pass.
  function scan() {
    scanScheduled = false;

    const enabled = answersHidden();

    for (const evaluated of document.querySelectorAll(`${VIEW} .evaluated-answer`)) {
      let bar = evaluated.querySelector(`:scope > .${BAR_CLASS}`);

      if (!enabled) {
        if (bar) {
          bar.remove();
        }

        evaluated.removeAttribute(REVEALED_ATTRIBUTE);
        continue;
      }

      if (!bar) {
        bar = createBar();
        evaluated.prepend(bar);
      }

      render(evaluated, bar);
    }
  }

  function scheduleScan() {
    if (scanScheduled) {
      return;
    }

    scanScheduled = true;

    // A timer rather than requestAnimationFrame, which pauses in background tabs.
    globalThis.setTimeout(scan, 30);
  }

  function isOwnMutation(mutation) {
    if (mutation.type !== 'childList') {
      return false;
    }

    const target = mutation.target;

    if (target.nodeType === 1 && target.closest(`.${BAR_CLASS}`)) {
      return true;
    }

    const changed = [...mutation.addedNodes, ...mutation.removedNodes];

    return changed.length > 0
      && changed.every((node) => node.nodeType === 1 && node.classList.contains(BAR_CLASS));
  }

  document.addEventListener('click', (event) => {
    const button = event.target.closest && event.target.closest(`.${BUTTON_CLASS}`);

    if (!button) {
      return;
    }

    const evaluated = button.closest('.evaluated-answer');

    if (!evaluated) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();

    const key = questionKey(evaluated);

    if (revealed.has(key)) {
      revealed.delete(key);
    } else {
      revealed.add(key);
    }

    scan();
  }, true);

  // SEEK re-renders the review as the learner moves between questions, and the
  // extension flips data-seek-answers when the option changes.
  new MutationObserver((mutations) => {
    if (mutations.every(isOwnMutation)) {
      return;
    }

    scheduleScan();
  }).observe(root, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['class', 'data-seek-answers']
  });

  scheduleScan();
})();
