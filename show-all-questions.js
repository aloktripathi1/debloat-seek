/* Show every IITM quiz question at once in a clean dialog. The live
   app-assessment-question owns the form state, so the sheet is a mirror:
   answers are replayed on it. Ported from the [unfold] extension. */
(async () => {
  "use strict";

  // Bumped whenever the engine changes; printed to the console so it is
  // obvious whether the tab is running this build or a stale copy.
  const BUILD = "2026-10-24b";

  // The toolbar popup injects this file on every click. If the content-script
  // copy is already installed, reuse it. Two engines would each run a
  // MutationObserver and tear down the other's overlay/sheet mid-capture.
  if (window.__saqOpen) {
    console.info("[Debloat SEEK] engine already loaded — reusing it");
    window.__saqOpen();
    return;
  }
  console.info("[Debloat SEEK] engine " + BUILD + " starting");

  // Shared across copies/instances: while a capture is in flight nothing may
  // remove our UI, even if the portal briefly unmounts the quiz component.
  window.__saqBusy = false;

  // ── Selectors / config ──────────────────────────────────────────────────
  const SEL = {
    chip: "div.chips button.chip",
    chips: "div.chips",
    question: "app-assessment-question",
    view: "app-assessment-question-view",
    option: "[role=radio],[role=checkbox]",
    text: "textarea,input[type=text],input[type=number]",
    save: "app-save-status",
    timer: "app-submission-timer",
  };
  const SETTLE_MS = 700; // fallback pause if no save-status element is present
  const SAVE_TIMEOUT = 9000; // give up waiting for "Saved" after this long
  const DEFAULT_SHORTCUT = "Alt+Q";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const liveQ = () => $(SEL.question);
  const chips = () => $$(SEL.chip);
  const isQuiz = () => !!$(SEL.chips) && !!liveQ();

  // ── Styles ──────────────────────────────────────────────────────────────
  const CSS = `:root {
  --saq-font: var(--seek-font-sans, Roboto, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
  --saq-bg: var(--seek-surface, #ffffff);
  --saq-subtle: var(--seek-surface-subtle, #f9f9fa);
  --saq-strong: var(--seek-surface-strong, #eff0f2);
  --saq-border: var(--seek-border, #e4e7ed);
  --saq-border-strong: var(--seek-border-strong, #d3d8e2);
  --saq-text: var(--seek-text, #202124);
  --saq-muted: var(--seek-text-muted, #5f6368);
  --saq-subtle-text: var(--seek-text-subtle, #7a8296);
  --saq-accent: var(--seek-accent, #494f69);
  --saq-accent-soft: var(--seek-accent-soft, #e9ebf2);
  --saq-on-accent: var(--seek-on-accent, #ffffff);
  --saq-focus: var(--seek-focus, #3384ff);
  --saq-radius-sm: var(--seek-radius-sm, 8px);
  --saq-radius: var(--seek-radius-md, 12px);
  --saq-radius-lg: var(--seek-radius-lg, 16px);
  --saq-shadow: var(--seek-shadow-lg, 0 24px 60px -40px rgba(16, 24, 40, 0.55));
  --saq-duration: var(--seek-duration, 180ms);
  --saq-ease: var(--seek-ease, cubic-bezier(0.2, 0.8, 0.2, 1));
}

#saq-overlay {
  position: fixed; inset: 0; z-index: 2147483600;
  display: flex; align-items: center; justify-content: center;
  background: rgba(16, 24, 40, 0.38);
  opacity: 1; transition: opacity var(--saq-duration) var(--saq-ease);
}
#saq-overlay[data-leaving] { opacity: 0; }
.saq-card {
  display: flex; flex-direction: column; gap: 12px;
  width: min(320px, calc(100vw - 32px));
  padding: 20px;
  border: 1px solid var(--saq-border);
  border-radius: var(--saq-radius);
  background: var(--saq-bg);
  color: var(--saq-text);
  box-shadow: var(--saq-shadow);
  font-family: var(--saq-font);
  font-size: 13px; line-height: 1.5;
}
.saq-card-row { display: flex; align-items: center; gap: 10px; }
.saq-msg { color: var(--saq-muted); word-break: break-word; }
.saq-spinner {
  width: 16px; height: 16px; flex: none; border-radius: 50%;
  border: 2px solid var(--saq-border);
  border-top-color: var(--saq-accent);
  animation: saq-spin 0.7s linear infinite;
}
.saq-count { margin-left: auto; color: var(--saq-muted); font-variant-numeric: tabular-nums; }
.saq-track { height: 3px; border-radius: 999px; background: var(--saq-strong); overflow: hidden; }
.saq-bar {
  height: 100%; width: 100%; background: var(--saq-accent);
  transform: scaleX(0); transform-origin: left;
  transition: transform 220ms var(--saq-ease);
}

/* Backdrop and centered dialog. */
#saq-backdrop {
  position: fixed; inset: 0; z-index: 2147483400;
  background: rgba(16, 24, 40, 0.38);
  opacity: 0; pointer-events: none;
  transition: opacity var(--saq-duration) var(--saq-ease);
}
#saq-backdrop.is-open { opacity: 1; pointer-events: auto; }

#saq-sheet {
  position: fixed; top: 50%; left: 50%; z-index: 2147483450;
  display: flex; flex-direction: column;
  width: min(760px, calc(100vw - 32px));
  max-height: min(84vh, 880px);
  border: 1px solid var(--saq-border);
  border-radius: var(--saq-radius-lg);
  background: var(--saq-bg);
  color: var(--saq-text);
  box-shadow: var(--saq-shadow);
  font-family: var(--saq-font);
  color-scheme: light;
  opacity: 0; pointer-events: none;
  transform: translate(-50%, -48%) scale(0.98);
  transition:
    opacity var(--saq-duration) var(--saq-ease),
    transform var(--saq-duration) var(--saq-ease);
}
#saq-sheet.is-open {
  opacity: 1; pointer-events: auto;
  transform: translate(-50%, -50%) scale(1);
}
html[data-seek-theme="dark"] #saq-sheet,
html[data-seek-theme="black"] #saq-sheet { color-scheme: dark; }

.saq-header {
  flex: none; display: flex; align-items: center; gap: 8px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--saq-border);
}
.saq-title { color: var(--saq-text); font-size: 15px; font-weight: 600; letter-spacing: -0.01em; }
.saq-count-pill { color: var(--saq-muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.saq-tag {
  padding: 2px 8px; border-radius: 999px;
  background: var(--saq-accent-soft); color: var(--saq-accent);
  font-size: 11px; font-weight: 600;
}
.saq-actions { margin-left: auto; display: flex; align-items: center; gap: 4px; }
.saq-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  height: 32px; padding: 0 10px;
  border: 1px solid var(--saq-border);
  border-radius: var(--saq-radius-sm);
  background: var(--saq-bg);
  color: var(--saq-muted);
  font: 500 12px/1 var(--saq-font);
  cursor: pointer;
  transition:
    background-color var(--saq-duration) var(--saq-ease),
    border-color var(--saq-duration) var(--saq-ease),
    color var(--saq-duration) var(--saq-ease);
}
.saq-btn:hover { background: var(--saq-subtle); border-color: var(--saq-border-strong); color: var(--saq-text); }
.saq-btn:focus-visible { outline: 2px solid var(--saq-focus); outline-offset: 2px; }
.saq-btn svg { width: 15px; height: 15px; }
.saq-icon { width: 32px; padding: 0; border-color: transparent; background: transparent; }
.saq-icon:hover { background: var(--saq-subtle); }
.saq-clock {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 0 6px;
  color: var(--saq-muted);
  font-size: 12px; font-weight: 500;
  font-variant-numeric: tabular-nums; white-space: nowrap;
}
.saq-clock svg { width: 14px; height: 14px; }
.saq-warn {
  flex: none; display: flex; align-items: center; gap: 8px;
  padding: 9px 18px;
  border-bottom: 1px solid #fcd34d;
  background: #fffbeb; color: #92400e;
  font-size: 12px; line-height: 1.45;
}
.saq-warn svg { flex: none; width: 15px; height: 15px; }

.saq-scroll {
  flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding: 4px 18px 18px;
  scrollbar-width: thin;
  scrollbar-color: var(--saq-border-strong) transparent;
}
.saq-inner { max-width: 100%; margin: 0 auto; }

.saq-launcher {
  position: fixed; left: 50%; bottom: 24px; z-index: 2147483400;
  display: inline-flex; align-items: center; gap: 8px;
  height: 40px; padding: 0 15px;
  border: 1px solid var(--saq-accent);
  border-radius: var(--saq-radius-sm);
  background: var(--saq-accent);
  color: var(--saq-on-accent);
  font: 600 13px/1 var(--saq-font);
  box-shadow: var(--seek-shadow-md, 0 16px 40px -32px rgba(16, 24, 40, 0.45));
  cursor: pointer;
  opacity: 0; pointer-events: none;
  transform: translate(-50%, 6px);
  transition:
    opacity var(--saq-duration) var(--saq-ease),
    transform var(--saq-duration) var(--saq-ease),
    background-color var(--saq-duration) var(--saq-ease);
}
.saq-launcher.is-shown { opacity: 1; pointer-events: auto; transform: translateX(-50%); }
.saq-launcher:hover { filter: brightness(0.95); }
.saq-launcher:focus-visible { outline: 2px solid var(--saq-focus); outline-offset: 2px; }
.saq-launcher svg { width: 16px; height: 16px; }

.saq-block {
  position: relative;
  padding: 18px 0;
  border-bottom: 1px solid var(--saq-border);
  scroll-margin-top: 8px;
}
.saq-block:last-child { border-bottom: 0; padding-bottom: 6px; }
.saq-qlabel {
  margin: 0 0 8px;
  color: var(--saq-subtle-text);
  font-size: 11px; font-weight: 600;
  letter-spacing: 0.08em; text-transform: uppercase;
}
.saq-block.is-syncing {
  opacity: 0.55; pointer-events: none;
  transition: opacity var(--saq-duration) var(--saq-ease);
}
.saq-block.is-syncing::after {
  content: ""; position: absolute; top: 18px; right: 0;
  width: 14px; height: 14px; border-radius: 50%;
  border: 2px solid var(--saq-border);
  border-top-color: var(--saq-text);
  animation: saq-spin 0.7s linear infinite;
}
.saq-block.saq-unsaved { border-bottom-color: #f87171; }
.saq-block.saq-unsaved::before {
  content: "Not saved — check the original quiz";
  position: absolute; top: 14px; right: 0;
  padding: 3px 8px; border-radius: var(--saq-radius-sm);
  background: #dc2626; color: #fff;
  font-size: 11px; font-weight: 600;
}
#saq-sheet legend, #saq-sheet .choices-legend { display: none !important; }
.saq-stem {
  margin: 0 0 14px;
  color: var(--saq-text);
  font-size: 15px; font-weight: 400; line-height: 1.6;
}
.saq-stem .katex { font-size: 1.04em; }
.saq-stem p { margin: 0 0 8px; }
#saq-sheet .evaluated-answer .header {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 12px; margin-bottom: 12px; font-weight: 600;
}
#saq-sheet .feedback {
  margin-top: 16px; padding: 12px 14px;
  border: 1px solid var(--saq-border);
  border-radius: var(--saq-radius-sm);
  background: var(--saq-subtle);
  color: var(--saq-text);
  font-size: 14px; line-height: 1.55;
}
#saq-sheet .feedback .title {
  display: flex; align-items: center; gap: 6px; margin-bottom: 6px;
  font-size: 11px; font-weight: 600;
  letter-spacing: 0.04em; text-transform: uppercase;
}
#saq-sheet .textarea-wrapper,
#saq-sheet .form-field {
  border: 0 !important; background: transparent !important;
  box-shadow: none !important; padding: 0 !important;
}
#saq-sheet textarea,
#saq-sheet input[type=text],
#saq-sheet input[type=number] {
  width: 100%; box-sizing: border-box;
  padding: 10px 12px;
  border: 1px solid var(--saq-border);
  border-radius: var(--saq-radius-sm);
  background: var(--saq-bg) !important;
  color: var(--saq-text) !important;
  -webkit-text-fill-color: var(--saq-text);
  caret-color: var(--saq-text);
  font: 400 14px/1.5 var(--saq-font) !important;
  outline: none; resize: vertical;
  transition:
    border-color var(--saq-duration) var(--saq-ease),
    box-shadow var(--saq-duration) var(--saq-ease);
}
#saq-sheet textarea { min-height: 110px; }
#saq-sheet textarea:focus,
#saq-sheet input[type=text]:focus,
#saq-sheet input[type=number]:focus {
  border-color: var(--saq-focus);
  box-shadow: 0 0 0 3px var(--saq-accent-soft);
}
#saq-sheet textarea::placeholder,
#saq-sheet input::placeholder {
  color: var(--saq-subtle-text) !important;
  -webkit-text-fill-color: var(--saq-subtle-text);
}

@keyframes saq-spin { to { transform: rotate(360deg); } }
@keyframes saq-fade { from { opacity: 0; } }

@media (prefers-reduced-motion: reduce) {
  #saq-sheet {
    transform: translate(-50%, -50%);
    transition: opacity 120ms ease;
  }
  .saq-launcher { transform: translateX(-50%); transition: opacity 120ms ease; }
}

#saq-sheet.saq-compact .saq-block { padding: 12px 0; }
#saq-sheet.saq-compact .saq-stem { font-size: 14px; margin-bottom: 10px; }
#saq-sheet.saq-compact .saq-qlabel { margin-bottom: 6px; }

@media (max-width: 600px) {
  #saq-sheet { width: calc(100vw - 16px); max-height: calc(100vh - 16px); }
  .saq-header { padding: 12px 14px; }
  .saq-scroll { padding: 2px 14px 14px; }
  .saq-launcher { bottom: 16px; }
  .saq-btn[data-act="refresh"] span { display: none; }
  .saq-btn[data-act="refresh"] { width: 32px; padding: 0; }
}

@media (max-width: 420px) {
  .saq-count-label { display: none; }
}

@media print {
  body > * { display: none !important; }
  body > #saq-sheet { display: block !important; }
  #saq-sheet {
    position: static !important;
    width: auto !important; max-height: none !important; height: auto !important;
    opacity: 1 !important; pointer-events: auto !important;
    transform: none !important;
    border: 0 !important; border-radius: 0 !important;
    box-shadow: none !important;
    background: #fff !important; color: #000 !important;
  }
  .saq-header, .saq-warn { display: none !important; }
  .saq-scroll { overflow: visible !important; height: auto !important; padding: 0 !important; }
  .saq-inner { max-width: none !important; }
  .saq-block {
    break-inside: avoid;
    border-bottom: 1px solid #ddd !important;
    background: #fff !important; color: #000 !important;
  }
  .saq-block .saq-stem, .saq-block .saq-stem * { color: #000 !important; }
}`;

  const ensureStyle = () => {
    // Idempotent: detect() runs on every portal mutation, so removing and
    // re-adding the <style> each time made the open sheet flicker.
    if ($("#saq-style")) return;
    const s = document.createElement("style");
    s.id = "saq-style";
    s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  };

  // Settle after a chip click: text either changed from prev, or went stable.
  const sig = () => (liveQ()?.textContent || "").replace(/\s+/g, " ").trim().slice(0, 120);

  const waitReady = async (prev) => {
    let last = null, steady = 0;
    for (let i = 0; i < 60; i++) {
      await sleep(50);
      const s = sig();
      if (!s) { steady = 0; last = s; continue; }
      if (s !== prev) { await sleep(40); return sig(); } // switched → done fast
      if (s === last) { if (++steady >= 2) return s; } else steady = 0; // stable → done
      last = s;
    }
    return sig();
  };

  // The patched portal can unmount app-assessment-question for a beat while it
  // swaps questions. Wait for the component to come back before snapshotting.
  const waitQuestion = async () => {
    for (let i = 0; i < 60 && !liveQ(); i++) await sleep(50);
    return liveQ();
  };

  // Safety-critical: poll app-save-status (don't guess a delay) so a slow
  // connection can't drop an answer before it commits.
  const isSaved = (t) => {
    t = t.toLowerCase();
    return t.includes("saved") && !t.includes("unsaved") && !t.includes("saving");
  };
  const waitSaved = async () => {
    const el = $(SEL.save);
    if (!el) { await sleep(SETTLE_MS); return true; }
    await sleep(200); // let the status flip out of a stale "Saved" first
    const start = Date.now();
    while (Date.now() - start < SAVE_TIMEOUT) {
      if (isSaved(el.textContent)) return true;
      await sleep(100);
    }
    return false; // timed out — surfaced to the user as a warning
  };

  // Label by e.code (physical key), so e.g. macOS Option+Q resolves to "Q".
  const keyName = (e) => {
    const c = e.code || "";
    if (/^Key[A-Z]$/.test(c)) return c.slice(3);
    if (/^Digit[0-9]$/.test(c)) return c.slice(5);
    if (/^Numpad[0-9]$/.test(c)) return "Num" + c.slice(6);
    if (/^F\d{1,2}$/.test(c)) return c;
    const names = {
      Space: "Space",
      ArrowUp: "Up",
      ArrowDown: "Down",
      ArrowLeft: "Left",
      ArrowRight: "Right",
      Escape: "Esc",
    };
    if (names[c]) return names[c];
    const k = e.key || "";
    return k.length === 1 ? k.toUpperCase() : k;
  };
  const shortcutFromEvent = (e) => {
    if (["Control", "Shift", "Alt", "Meta"].includes(e.key)) return "";
    const key = keyName(e);
    const parts = [];
    if (e.ctrlKey) parts.push("Ctrl");
    if (e.altKey) parts.push("Alt");
    if (e.shiftKey) parts.push("Shift");
    if (e.metaKey) parts.push("Meta");
    if (!parts.length && !/^F\d{1,2}$/.test(key)) return "";
    parts.push(key);
    return parts.join("+");
  };
  const isTypingTarget = (el) =>
    !!el?.closest?.("input, textarea, select, [contenteditable=true], [contenteditable='']");

  // ── Capture every question's HTML ───────────────────────────────────────
  const overlay = {
    el: null,
    bar: null,
    count: null,
    show() {
      const el = document.createElement("div");
      el.id = "saq-overlay";
      el.innerHTML = `<div class="saq-card">
        <div class="saq-card-row">
          <div class="saq-spinner"></div>
          <span>Loading questions</span>
          <span class="saq-count">0/0</span>
        </div>
        <div class="saq-track"><div class="saq-bar"></div></div>
      </div>`;
      document.body.appendChild(el);
      this.el = el;
      this.bar = $(".saq-bar", el);
      this.count = $(".saq-count", el);
    },
    progress(done, total) {
      if (this.count) this.count.textContent = `${done}/${total}`;
      if (this.bar) this.bar.style.transform = `scaleX(${total ? done / total : 0})`;
    },
    async hide() {
      if (!this.el) return;
      this.el.setAttribute("data-leaving", "");
      await sleep(200);
      this.el.remove();
      this.el = null;
    },
  };

  // Header "Question N / TOTAL" — verify we captured all (chips can be windowed).
  const totalQuestions = () => {
    const m = ($(SEL.view)?.textContent || "").match(/Question\s+\d+\s*\/\s*(\d+)/i);
    return m ? +m[1] : null;
  };

  let captureWarning = ""; // surfaced in the sheet header when non-empty

  const captureAll = async () => {
    reviewMode = isReview(); // post-deadline results view (read-only + scores)
    const list = chips();
    if (!list.length) {
      throw new Error(
        "Could not find the question chips on this page. The portal layout may have changed."
      );
    }
    const wasActive = list.findIndex((c) => c.classList.contains("active"));
    const snaps = [];
    let prev = sig();
    for (let i = 0; i < list.length; i++) {
      overlay.progress(i, list.length);
      // Re-query each time: the patched portal replaces the chip row when it
      // re-renders, so the original nodes can be detached by now.
      const chip = chips()[i] || list[i];
      chip?.click();
      prev = await waitReady(prev);
      await waitQuestion();
      snaps.push(liveQ() ? grabQuestion() : { stem: "", opts: "" });
    }
    overlay.progress(list.length, list.length);
    if (wasActive >= 0) {
      const p = sig();
      (chips()[wasActive] || list[wasActive])?.click();
      await waitReady(p);
      await waitQuestion();
    }

    const total = totalQuestions();
    captureWarning =
      total && total !== snaps.length
        ? `Captured ${snaps.length} of ${total} questions — some may be missing. Use the original quiz to be safe.`
        : "";
    return snaps;
  };

  // Prompt is rendered into .backend-html OUTSIDE the component (which holds only
  // the answer controls), so capture stem + opts separately to keep math intact.
  let snaps = []; // [{ stem, opts }]

  // Live nodes for the built sheet, kept by reference so a portal re-render (or
  // anything else that clears the DOM) can be repaired without recapturing.
  let sheetEl = null;
  let backdropEl = null;
  let sheetWanted = false; // a sheet has been built and must keep existing
  let sheetOpen = false; // the user wants it visible right now
  let sheetHref = ""; // URL the sheet was captured on

  const isEscapedHtml = (el) =>
    el.children.length === 0 && /<[a-z!/][^>]*>/i.test(el.textContent);

  // Post-deadline the question is wrapped in .evaluated-answer (score + feedback).
  // Capture that panel; the sheet is read-only in this mode.
  let reviewMode = false;
  const isReview = () =>
    !!$(".evaluated-answer") ||
    /Answer is (Correct|Incorrect)|Score\s*:\s*\d/.test($(SEL.view)?.textContent || "");

  const lowestCommonAncestor = (a, b) => {
    const anc = new Set();
    for (let n = a; n; n = n.parentElement) anc.add(n);
    for (let n = b; n; n = n.parentElement) if (anc.has(n)) return n;
    return null;
  };

  // The evaluated result panel (review mode only).
  const resultPanel = () =>
    liveQ()?.closest(".evaluated-answer, .panel.right-panel, .cell") || null;

  const grabStem = () => {
    const view = $(SEL.view);
    const q = liveQ();
    const rp = reviewMode ? resultPanel() : null; // keep feedback out of the stem
    const seen = new Set();
    const stems = $$(".backend-html", view)
      .filter((el) => !q.contains(el) && !(rp && rp.contains(el)))
      .map((el) => el.outerHTML)
      .filter((h) => !seen.has(h) && seen.add(h)); // drop responsive duplicates
    if (stems.length) return stems.join("");
    const leg = q.querySelector("legend,.choices-legend");
    return leg ? `<div>${isEscapedHtml(leg) ? leg.textContent : leg.innerHTML}</div>` : "";
  };

  // Typed text lives in .value, not serialized HTML — bake it in so the
  // re-snapshot keeps what the user entered.
  const bakeValues = (root) =>
    $$(SEL.text, root).forEach((t) => {
      if (t.tagName === "TEXTAREA") t.textContent = t.value;
      else t.setAttribute("value", t.value);
    });

  const grabOpts = () => {
    const q = liveQ();
    if (!reviewMode) { bakeValues(q); return q.innerHTML; }
    // Prefer the evaluated panel (banner + options + "Correct" + feedback).
    const rp = resultPanel();
    if (rp) return rp.outerHTML;
    // Fallback: the smallest common ancestor of the banner and the options.
    const banner = $$("*", $(SEL.view))
      .filter((e) => /Answer is (Correct|Incorrect)|Score\s*:/.test(e.textContent) && !e.contains(q))
      .sort((a, b) => a.querySelectorAll("*").length - b.querySelectorAll("*").length)[0];
    return (banner ? lowestCommonAncestor(banner, q) : q).outerHTML;
  };

  const grabQuestion = () => ({ stem: grabStem(), opts: grabOpts() });

  const fillBlock = (block, i) => {
    block.innerHTML =
      `<div class="saq-qlabel">Question ${i + 1}</div>` +
      `<div class="saq-stem">${snaps[i].stem}</div>` +
      snaps[i].opts;
    // Drop feedback sections that have only the "Feedback" label and no body.
    block.querySelectorAll(".feedback").forEach((fb) => {
      const title = fb.querySelector(".title");
      const body = fb.textContent.replace(title?.textContent || "", "").trim();
      if (!body) fb.remove();
    });
    fixContrast(block); // no-op while detached; fixes blocks re-filled in place
  };

  // ── Keep captured markup readable on the always-light sheet ──────────────
  // A dark portal theme can leave copied question text white. Correct only the
  // combinations that are unreadable on the sheet (light-on-light or
  // dark-on-dark), so highlighted options, review panels and code keep their
  // own colors.
  const parseRGB = (s) => {
    const m = s && s.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[,/\s]+/).filter(Boolean).map(Number);
    if (p.length < 3 || p.slice(0, 3).some(Number.isNaN)) return null;
    const a = p.length > 3 && !Number.isNaN(p[3]) ? p[3] : 1;
    return { r: p[0], g: p[1], b: p[2], a };
  };
  const luma = ({ r, g, b }) => {
    const f = (v) => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  // Composite the nearest backgrounds over white so translucent portal panels
  // are judged by what the user actually sees.
  const surface = (el) => {
    const layers = [];
    for (let n = el; n; n = n.parentElement) {
      const c = parseRGB(getComputedStyle(n).backgroundColor);
      if (!c || c.a <= 0) continue;
      layers.push(c);
      if (c.a >= 0.99) break;
    }
    let out = { r: 255, g: 255, b: 255 };
    for (let i = layers.length - 1; i >= 0; i--) {
      const c = layers[i];
      out = {
        r: c.r * c.a + out.r * (1 - c.a),
        g: c.g * c.a + out.g * (1 - c.a),
        b: c.b * c.a + out.b * (1 - c.a),
      };
    }
    return out;
  };
  const fixContrast = (root) => {
    if (!root || !root.isConnected) return;
    root.querySelectorAll("[data-saq-fg]").forEach((el) => {
      el.style.removeProperty("color");
      el.style.removeProperty("-webkit-text-fill-color");
      el.removeAttribute("data-saq-fg");
    });
    for (const el of root.querySelectorAll("*")) {
      const cs = getComputedStyle(el);
      const fg = parseRGB(cs.getPropertyValue("-webkit-text-fill-color")) || parseRGB(cs.color);
      if (!fg || fg.a < 0.05) continue;
      const lit = luma(fg), bg = luma(surface(el));
      const color =
        lit > 0.55 && bg > 0.55 ? "#18181b" :
        lit < 0.35 && bg < 0.45 ? "#f4f4f5" : "";
      if (!color) continue;
      el.style.setProperty("color", color, "important");
      el.style.setProperty("-webkit-text-fill-color", color, "important");
      el.setAttribute("data-saq-fg", "");
    }
  };

  const ICON = {
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    launch: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>',
    warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>',
    download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  };

  // Render the question blocks into the sheet's scroll area.
  const renderBlocks = (scroll) => {
    const inner = document.createElement("div");
    inner.className = "saq-inner";
    snaps.forEach((_, i) => {
      const b = document.createElement("div");
      b.className = "saq-block";
      b.id = "saq-q-" + i;
      b.dataset.q = i;
      fillBlock(b, i);
      inner.appendChild(b);
    });
    scroll.replaceChildren(inner);
  };

  // Compact pref (popup toggle) — applied as a class so it's live, no rebuild.
  let compact = false;
  const applyPrefs = (sheet = $("#saq-sheet")) => {
    if (sheet) sheet.classList.toggle("saq-compact", compact);
  };

  const buildSheet = () => {
    const sheet = document.createElement("div");
    sheet.id = "saq-sheet";
    applyPrefs(sheet);
    const warn = captureWarning
      ? `<div class="saq-warn">${ICON.warn}<span>${captureWarning}</span></div>`
      : "";
    sheet.innerHTML = `
      <div class="saq-header">
        <span class="saq-title">All questions</span>
        <span class="saq-count-pill">${snaps.length}<span class="saq-count-label"> ${snaps.length === 1 ? "question" : "questions"}</span></span>
        ${reviewMode ? '<span class="saq-tag">Results</span>' : ""}
        <div class="saq-actions">
          <span class="saq-clock" title="Time remaining">${ICON.clock}<span class="saq-clock-val"></span></span>
          <button class="saq-btn saq-icon" data-act="pdf" title="Save as PDF (opens print dialog)" aria-label="Save as PDF">${ICON.download}</button>
          <button class="saq-btn" data-act="refresh" title="Refresh questions">${ICON.refresh}<span>Refresh</span></button>
          <button class="saq-btn saq-icon" data-act="dismiss" title="Close">${ICON.close}</button>
        </div>
      </div>
      ${warn}
      <div class="saq-scroll"></div>`;
    renderBlocks($(".saq-scroll", sheet));
    // Listen on the whole sheet so header actions fire too, not just the scroll area.
    sheet.addEventListener("click", onClick, true);
    sheet.addEventListener("change", onChange, true);
    return sheet;
  };

  // Mirror the live timer into the header (copy text on an interval) so it stays
  // visible behind the backdrop.
  let clockTimer = null;
  const startClock = () => {
    stopClock();
    const tick = () => {
      const wrap = $(".saq-clock");
      const val = $(".saq-clock-val");
      if (!wrap || !val) return;
      const txt = ($(SEL.timer)?.textContent || "").replace(/\s+/g, " ").trim();
      val.textContent = txt;
      wrap.style.display = txt ? "" : "none";
    };
    tick();
    clockTimer = setInterval(tick, 500);
  };
  const stopClock = () => { if (clockTimer) { clearInterval(clockTimer); clockTimer = null; } };

  // ── Proxy: replay an answer on the live component, then flush + re-snapshot
  let queue = Promise.resolve();
  let suppressScroll = false;

  const proxy = (qi, idx, sel, apply, full) => {
    queue = queue
      .then(async () => {
        const stack = $(".saq-scroll");
        const block = $("#saq-q-" + qi);
        if (!stack || !block) return; // sheet rebuilt/dismissed while queued
        const list = chips();
        suppressScroll = true;
        const scrollTop = stack.scrollTop;
        block.classList.add("is-syncing");

        const before = sig();
        (list[qi] || chips()[qi])?.click();
        await waitReady(before);
        await waitQuestion();
        const target = liveQ() ? $$(sel, liveQ())[idx] : null;

        let saved = true;
        if (target) {
          apply(target);
          saved = await waitSaved(); // wait for the app to confirm the answer
        }

        if (liveQ()) snaps[qi] = grabQuestion();
        fillBlock(block, qi);

        const flush = qi === 0 ? (list[1] ? 1 : 0) : 0; // commit via navigate-away
        if (flush !== qi) {
          (chips()[flush] || list[flush])?.click();
          saved = (await waitSaved()) && saved;
        }

        // Text answers only serialize their value after the navigate-away round
        // trip — re-snapshot once we come back so the field isn't left blank.
        if (full && flush !== qi) {
          const p = sig();
          (chips()[qi] || list[qi])?.click();
          await waitReady(p);
          await waitQuestion();
          if (liveQ()) snaps[qi] = grabQuestion();
          fillBlock(block, qi);
          const back = sig();
          (chips()[flush] || list[flush])?.click();
          await waitReady(back);
          await waitQuestion();
        }

        block.classList.toggle("saq-unsaved", !saved); // red flag if it never saved
        block.classList.remove("is-syncing");
        stack.scrollTop = scrollTop;
        await sleep(50);
        stack.scrollTop = scrollTop;
        suppressScroll = false;
      })
      .catch((e) => console.warn("[Debloat SEEK]", e));
  };

  function onClick(e) {
    const btn = e.target.closest("[data-act]");
    if (btn) {
      e.preventDefault();
      if (btn.dataset.act === "refresh") refresh();
      else if (btn.dataset.act === "pdf") window.print();
      else dismiss();
      return;
    }
    const block = e.target.closest("[data-q]");
    if (!block || e.target.closest(SEL.text)) return;
    if (reviewMode) return; // results view is read-only — no proxying
    const qi = +block.dataset.q;

    // Radio / checkbox option — match by index against the identical snapshot.
    const opt = e.target.closest(SEL.option);
    if (opt && block.contains(opt)) {
      e.preventDefault();
      e.stopPropagation();
      proxy(qi, $$(SEL.option, block).indexOf(opt), SEL.option, (t) => t.click());
      return;
    }
    // Any other action button (e.g. "Clear Selection") — proxy it too.
    const action = e.target.closest("button,[role=button]");
    if (action && block.contains(action)) {
      e.preventDefault();
      e.stopPropagation();
      const all = "button,[role=button]";
      proxy(qi, $$(all, block).indexOf(action), all, (t) => t.click());
    }
  }

  function onChange(e) {
    if (reviewMode) return; // results view is read-only
    const block = e.target.closest("[data-q]");
    if (!block || !e.target.matches(SEL.text)) return;
    const qi = +block.dataset.q;
    const idx = $$(SEL.text, block).indexOf(e.target);
    const value = e.target.value;
    proxy(qi, idx, SEL.text, (t) => {
      Object.getOwnPropertyDescriptor(t.constructor.prototype, "value").set.call(t, value);
      t.dispatchEvent(new Event("input", { bubbles: true }));
      t.dispatchEvent(new Event("change", { bubbles: true }));
      t.dispatchEvent(new Event("blur", { bubbles: true }));
    }, true);
  }

  // ── Open / dismiss ───────────────────────────────────────────────────────
  const removeAll = () => {
    stopClock();
    sheetWanted = false;
    sheetOpen = false;
    sheetEl?.remove();
    backdropEl?.remove();
    sheetEl = null;
    backdropEl = null;
    ["#saq-backdrop", "#saq-sheet", "#saq-launcher", "#saq-overlay", "#saq-style"]
      .forEach((s) => $(s)?.remove());
  };

  // Surface a failure instead of leaving the user staring at a blank page after
  // the loading card disappears.
  const showError = (message) => {
    if (!message) return;
    ensureStyle();
    $("#saq-overlay")?.remove();
    const el = document.createElement("div");
    el.id = "saq-overlay";
    el.innerHTML = `<div class="saq-card" role="alert">
      <div class="saq-card-row"><span>Couldn't open all questions</span></div>
      <div class="saq-msg"></div>
      <div class="saq-card-row"><button class="saq-btn" type="button">Close</button></div>
    </div>`;
    const msg = $(".saq-msg", el);
    msg.textContent = message;
    el.querySelector("button").addEventListener("click", () => el.remove());
    document.body.appendChild(el);
  };

  const dismiss = () => {
    sheetOpen = false;
    stopClock(); // the live timer is visible again once the backdrop is gone
    (sheetEl || $("#saq-sheet"))?.classList.remove("is-open");
    (backdropEl || $("#saq-backdrop"))?.classList.remove("is-open");
    $("#saq-launcher")?.classList.add("is-shown");
  };

  // Animate the already-built sheet into view. Instant — no recapture.
  const show = () => {
    const backdrop = backdropEl || $("#saq-backdrop");
    const sheet = sheetEl || $("#saq-sheet");
    if (!backdrop || !sheet) return;
    fixContrast($(".saq-inner", sheet) || sheet);
    sheetOpen = true;
    sheetHref = location.href;
    $("#saq-launcher")?.classList.remove("is-shown");
    startClock(); // mirror the live timer while the backdrop covers it
    // rAF is throttled in background/headless tabs; the timeout guarantees the
    // sheet is never left parked off-screen.
    let revealed = false;
    const reveal = () => {
      if (revealed) return;
      revealed = true;
      backdrop.classList.add("is-open");
      sheet.classList.add("is-open");
    };
    requestAnimationFrame(reveal);
    setTimeout(reveal, 120);
  };

  // Capture fresh, (re)build the sheet, and show it. Used on first run and on
  // explicit Refresh only — NOT on every reopen.
  const rebuild = async () => {
    if (window.__saqBusy) return; // a second click while capture is running
    window.__saqBusy = true;
    try {
      $("#saq-overlay")?.remove();
      overlay.show();
      try {
        snaps = await captureAll();
      } finally {
        await overlay.hide(); // always take the loading card down
      }
      ensureStyle(); // a stray detect() may have removed it during capture
      if (!snaps.length) throw new Error("No questions were captured.");
      const backdrop = document.createElement("div");
      backdrop.id = "saq-backdrop";
      backdrop.addEventListener("click", dismiss);
      const sheet = buildSheet();
      // Swap only once the new sheet exists, so a failed Refresh leaves the
      // previous one intact instead of dumping the user back on the quiz.
      (sheetEl || $("#saq-sheet"))?.remove();
      (backdropEl || $("#saq-backdrop"))?.remove();
      sheetEl = sheet;
      backdropEl = backdrop;
      sheetWanted = true;
      sheetHref = location.href;
      document.body.append(backdrop, sheet);
      show();
      console.info("[Debloat SEEK] built sheet with", snaps.length, "questions at", sheetHref);
    } catch (e) {
      console.warn("[Debloat SEEK] Could not build the sheet:", e);
      showError(e?.message || String(e));
    } finally {
      window.__saqBusy = false;
    }
  };

  // Launcher: reopen the existing sheet instantly; only capture if it's gone.
  const reopen = () => (sheetEl?.isConnected ? show() : rebuild());

  const ensureLauncher = () => {
    if ($("#saq-launcher")) return;
    const b = document.createElement("button");
    b.id = "saq-launcher";
    b.className = "saq-launcher";
    b.innerHTML = `${ICON.launch}<span>Show all questions</span>`;
    b.addEventListener("click", reopen);
    document.body.appendChild(b);
  };

  const refresh = rebuild; // the Refresh button re-captures on demand

  // The ported engine keeps the original defaults. Debloat SEEK opens it from
  // the popup, the launcher, or Alt+Q on a quiz page.
  let enabled = true;
  let autoLauncher = true;
  let openShortcutEnabled = true;
  let openShortcut = DEFAULT_SHORTCUT;

  // Esc dismisses; the configured shortcut opens the all-questions sheet.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("#saq-sheet")?.classList.contains("is-open")) dismiss();
    if (!enabled || !openShortcutEnabled || !openShortcut || e.repeat || isTypingTarget(e.target)) return;
    if (shortcutFromEvent(e) !== openShortcut || !isQuiz()) return;
    e.preventDefault();
    e.stopPropagation();
    window.__saqOpen();
  }, true);

  // ── Auto-detect ──────────────────────────────────────────────────────────
  // Show the launcher when a quiz is on the page. A built sheet is never torn
  // down because the portal briefly unmounts its question component (it does
  // that on many transitions); only the master toggle deletes it.
  let leaveTimer = null;
  const clearLeave = () => {
    if (leaveTimer) { clearTimeout(leaveTimer); leaveTimer = null; }
  };
  const detect = () => {
    if (window.__saqBusy) return; // capture in flight — leave its UI alone
    if (!enabled) { clearLeave(); removeAll(); return; }

    if (isQuiz()) {
      clearLeave();
      ensureStyle(); // keep an open sheet styled even if the site nuked it
      if (!autoLauncher && !sheetWanted) return; // user opted out of auto-show
      ensureLauncher();
      if (sheetOpen) $("#saq-launcher")?.classList.remove("is-shown");
      else $("#saq-launcher")?.classList.add("is-shown");
      return;
    }

    // Not a quiz right now. Never act on a single frame: the portal unmounts
    // quiz pieces while it routes. Only close after it has stayed non-quiz for
    // a while, and always keep the sheet node so reopening is instant.
    $("#saq-launcher")?.classList.remove("is-shown");
    if (!sheetWanted || !sheetOpen || leaveTimer) return;
    leaveTimer = setTimeout(() => {
      leaveTimer = null;
      if (window.__saqBusy || isQuiz()) return;
      // Only a URL change away from the quiz counts as leaving. And if the
      // chip row is still mounted, the quiz page is still there mid-render:
      // never auto-close the sheet in that case.
      if (location.href === sheetHref || $(SEL.chips)) return;
      dismiss();
    }, 4000);
  };

  // Repair anything the portal removes from under us — it clears large parts
  // of the DOM during navigation, which is why the sheet used to vanish even
  // though nothing in this file deleted it. Cheap; no-ops until a sheet exists.
  let restoreLogs = 0;
  const repair = () => {
    if (!enabled || !sheetWanted || window.__saqBusy || !sheetEl) return;
    // Still on the page the sheet belongs to (or back on a quiz): re-attach.
    if (location.href !== sheetHref && !isQuiz()) return;
    ensureStyle();
    if (backdropEl && !backdropEl.isConnected) document.body.appendChild(backdropEl);
    if (!sheetEl.isConnected) {
      if (restoreLogs++ < 3) {
        console.warn("[Debloat SEEK] page removed the sheet — restoring it (same URL)");
      }
      document.body.appendChild(sheetEl);
    }
    if (sheetOpen) {
      sheetEl.classList.add("is-open");
      backdropEl?.classList.add("is-open");
      $("#saq-launcher")?.classList.remove("is-shown");
    } else {
      ensureLauncher();
      $("#saq-launcher")?.classList.add("is-shown");
    }
  };
  setInterval(repair, 500);

  // Manual entry point used by the toolbar popup, the launcher, and the shortcut.
  window.__saqOpen = () => {
    if (!isQuiz() && !sheetWanted) {
      return { ok: false, reason: "Open a quiz page with numbered questions first." };
    }
    if (window.__saqBusy) {
      return { ok: false, reason: "Questions are already loading." };
    }
    ensureStyle();
    ensureLauncher();
    reopen();
    return { ok: true };
  };

  // The Debloat SEEK popup asks this content script to open the sheet. Keeping
  // the engine here means the popup does not need scripting or host permissions.
  try {
    chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
      if (message?.type !== "debloat-seek:show-all-questions") return;
      sendResponse(window.__saqOpen());
    });
  } catch {}

  // Read from the console when reporting a problem: window.__saqDebug()
  window.__saqDebug = () => ({
    build: BUILD,
    quiz: isQuiz(),
    busy: !!window.__saqBusy,
    sheetWanted,
    sheetOpen,
    sheetInDom: !!sheetEl?.isConnected,
    styleInDom: !!$("#saq-style"),
    questions: snaps.length,
    href: location.href,
    sheetHref,
  });

  // SPA-navigation observer, once per page (debounced).
  if (!window.__saqDetect) {
    window.__saqDetect = true;
    let t = null;
    new MutationObserver(() => {
      clearTimeout(t);
      t = setTimeout(() => { detect(); repair(); }, 250);
    }).observe(document.documentElement, { childList: true, subtree: true });
  }

  detect();
  console.info("[Debloat SEEK] quiz engine ready —", window.__saqDebug());

  // Bookmarklet / console use (page world, no extension APIs): open immediately.
  const inExtension = (() => { try { return !!chrome?.runtime?.id; } catch { return false; } })();
  if (!inExtension && isQuiz()) reopen();
})();
