# Debloat SEEK

Declutter and customize the IITM BS Degree SEEK Portal.

[Download latest release](https://github.com/aloktripathi1/debloat-seek/releases/latest) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)

Current version: **1.5.0**.

**Unofficial, beta, not affiliated with IIT Madras.** Debloat SEEK is a free, local-only Chrome extension that hides clutter, cleans up the course overview and assessment pages, adds themes, shows every quiz question at once, and can hide assignment answers for practice.

It does not call SEEK APIs, send data anywhere, or change course content, submissions, scores, or the lesson/video player.

## Demo

<p align="center">
  <img src="docs/showcase-1.5.gif" alt="Debloat SEEK turning off Prev/Next buttons, the Back to course tile, sidebar icons, the In Progress menu, Objectives, the transcript, Contents and Grades tabs, and the top header bar, then the Show answer button on a reviewed assignment" width="820">
</p>

The demo starts from a stock lesson page and switches off the Previous/Next buttons, the Back to course tile, the sidebar status icons, the "In Progress" menu, Objectives, the transcript panel, the Contents | Grades tabs, and the top header bar, one at a time. It then opens a reviewed assignment, turns on **Hide assignment answers**, and uses the per-question **Show answer** button.

## Features

### Default cleanup

- Hide the Previous/Next unit navigation
- Hide the "Back to course / Course overview" tile at the top of the contents sidebar
- Hide the Contents | Grades tabs in the top bar
- Hide the top header bar (Contents/Grades tabs, Forum, Calculator, Announcements, and the account button go with it)
- Hide the "In Progress" status dropdown in the lesson title bar
- Hide the status icons in the contents sidebar (not started, in progress, completed, and the check on completed weeks)
- Hide the icon rail that appears when the contents sidebar is collapsed
- Hide the line down the left edge of an open week in the contents sidebar
- When a course opens on its first lesson, keep the lesson but start with the Course Introduction week collapsed

### Optional cleanup

- Hide the video transcript panel
- **Hide assignment answers** hides expected answers, verdict headers, feedback, your submitted choice, and correctness colours in reviewed assignments. Each question gets a **Show answer** button to reveal just that one, and **Hide answer** to hide it again.
- Hide the Objectives tab and panel while keeping other lesson tabs usable
- Hide announcements
- Hide the Forum button
- Hide the Calculator button

### Quiz helper

- **Show all questions** captures every quiz question into one clean dialog
- Answer in the sheet; changes are mirrored back to the live quiz
- Refresh or save the sheet as PDF, and reopen with `Alt+Q` on a quiz page
- Adapted from the [unfold](https://github.com/civiks/unfold-iitm) extension

### Interface

- **System**, **Light**, **Dark**, and **Black** themes
- Cleaner course overview and assessment layouts
- A calm canvas with white cards, a short type scale, and consistent radii
- A calmer course shell with a clearer contents sidebar, course bar, lesson tabs, objectives, and transcript
- The contents sidebar keeps your scroll position and expanded units when you switch course tabs
- The lesson/video player and its playback behaviour stay untouched
- Settings sync through `chrome.storage.sync` and apply automatically when SEEK opens

## Popup

<img src="docs/popup-1.6.png" alt="Debloat SEEK popup" width="360">

## Install

Not on the Chrome Web Store yet. Install it manually:

1. Download the ZIP from the latest release using the link above, or open the [GitHub repository](https://github.com/aloktripathi1/debloat-seek), click **Code**, then **Download ZIP**.
2. Extract the ZIP. On Windows, right-click it and choose **Extract All**. On macOS, double-click it.
3. Open `chrome://extensions`.
4. Turn on **Developer mode** in the top-right corner.
5. Click **Load unpacked**.
6. Select the extracted folder that contains `manifest.json`.
7. Pin **Debloat SEEK** from the Chrome extensions menu, open SEEK, and reload the tab.

Works in Chrome and other Chromium browsers such as Edge and Brave. **It is not a Firefox extension.**

## Usage

Click the Debloat SEEK icon in the toolbar.

- Default cleanups are already on.
- Optional cleanups are off until you switch them on.
- Changes apply to open SEEK tabs immediately.
- **Default cleanup** and **Optional cleanup** collapse with a click on their header. Each header shows how many of its options are on, and the popup remembers which groups you left open.
- **Restore defaults** turns the default cleanups back on, the optional cleanups off, and the theme back to **System**.

## How it works

The content script sets state attributes on `<html>`, and `styles.css` hides or restyles matching SEEK elements. Elements are not deleted, and Angular can rerender the page without breaking the cleanup. The contents sidebar also keeps its scroll position and expanded units in `sessionStorage` for the current tab.

Everything is local. There is no remote code, analytics, or SEEK API access. Turning an option off removes its CSS rule and restores SEEK's original styling.

## Development

There is no build step. Load the repository folder directly with **Load unpacked**.

Run the checks from the repository root:

```bash
python3 tests/static-check.py
python3 tests/selector-check.py
python3 tests/e2e_extension.py
```

The browser test uses Playwright with Chrome for Testing. See the top of `tests/e2e_extension.py` for the one-time browser install command.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, and contribution guidelines.

Please keep private SEEK snapshots and personal data out of the public repository. Use the gitignored `local/` folder for those files.

## Troubleshooting

- **The icon is missing:** click the puzzle-piece icon in Chrome's toolbar and pin **Debloat SEEK**.
- **Changes are not showing:** reload the SEEK tab after installing or updating the extension.
- **An option stopped working:** SEEK may have changed its page structure. Turn the option off, reload, and open an issue with details.
- **You want a clean reset:** click **Restore defaults** in the popup, or remove the extension from `chrome://extensions`.

## Known limitations

- The extension only runs on `https://seek.study.iitm.ac.in/*` and `https://seek.onlinedegree.iitm.ac.in/*`.
- It is designed for Chromium browsers, not Firefox.
- SEEK can change its page structure at any time, so selectors may need updates.
- Changes are visual and local. The extension does not modify SEEK data or submissions.

## Disclaimer

- This extension is not affiliated with IIT Madras. “IITM” is used only to describe the portal it supports.
- SEEK updates may temporarily affect some features. The extension aims to keep the portal clean and customizable as it evolves.


## License

MIT. See [LICENSE](LICENSE).
