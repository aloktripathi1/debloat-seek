#!/usr/bin/env python3
"""Static checks for the Debloat SEEK extension.

Run from the repository root:
    python3 tests/static-check.py
"""

from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://github.com/aloktripathi1/debloat-seek"
SEEK_ORIGINS = [
    "https://seek.study.iitm.ac.in/*",
    "https://seek.onlinedegree.iitm.ac.in/*"
]

failures = []


def check(condition, message):
    if condition:
        print(f"  PASS  {message}")
    else:
        print(f"  FAIL  {message}")
        failures.append(message)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def check_manifest():
    print("\nManifest")
    manifest = json.loads(read("manifest.json"))

    check(manifest.get("manifest_version") == 3, "Manifest V3 is used")
    check(manifest.get("permissions") == ["storage"], "Only the storage permission is requested")
    check("host_permissions" not in manifest, "No extra host permissions are requested")

    scripts = manifest.get("content_scripts", [])
    check(len(scripts) == 2, "Two content script entries are declared")

    for entry in scripts:
        check(entry.get("matches") == SEEK_ORIGINS,
              "Each content script is restricted to the two supported SEEK origins")
        check(entry.get("all_frames") is False, "Each content script runs in the top frame only")

    main_script = next(
        (entry for entry in scripts if entry.get("js") == ["settings.js", "content.js"]),
        None
    )
    quiz_script = next(
        (entry for entry in scripts if entry.get("js") == ["show-all-questions.js", "answer-reveal.js"]),
        None
    )

    check(main_script is not None, "Settings helper loads before the content script")

    if main_script:
        check(main_script.get("run_at") == "document_start",
              "Main content script starts before the page renders")
        check(main_script.get("css") == ["styles.css"], "Dedicated stylesheet is injected")

    check(quiz_script is not None, "Show-all-questions engine is declared")

    if quiz_script:
        check(quiz_script.get("run_at") == "document_idle",
              "Show-all-questions engine starts after the quiz renders")

    check(manifest.get("action", {}).get("default_popup") == "popup.html", "Popup is declared")
    check(manifest.get("background", {}).get("service_worker") == "background.js",
          "Background service worker is declared")
    check(manifest.get("minimum_chrome_version") == "105", "Minimum Chrome version covers :has() support")

    required_files = [
        "manifest.json", "settings.js", "content.js", "show-all-questions.js", "answer-reveal.js", "styles.css",
        "popup.html", "popup.css", "popup.js", "background.js",
        "icons/icon16.png", "icons/icon32.png", "icons/icon48.png", "icons/icon128.png"
    ]

    for name in required_files:
        check((ROOT / name).exists(), f"{name} exists")

    check((ROOT / "README.md").exists(), "README.md exists")


def check_syntax():
    print("\nJavaScript syntax")
    node = shutil.which("node")

    if not node:
        print("  SKIP  node is not installed")
        return

    for name in ["settings.js", "content.js", "show-all-questions.js", "answer-reveal.js", "popup.js", "background.js"]:
        result = subprocess.run(
            [node, "--check", str(ROOT / name)],
            capture_output=True,
            text=True
        )
        check(result.returncode == 0, f"{name} parses successfully")


def check_popup():
    print("\nPopup structure")
    soup = BeautifulSoup(read("popup.html"), "html.parser")
    inputs = soup.select("input[data-setting]")
    keys = [element.get("data-setting") for element in inputs]

    check(keys == [
        "answers", "unitNav", "backToCourse", "header", "courseTabs", "lessonStatus", "statusIcons", "outlineRail", "outlineLine", "startCollapsed",
        "transcript", "objectives", "announcements", "forum", "calculator"
    ], "Fifteen independent settings are present in the expected order")

    show_all = soup.select_one("#show-all-questions")
    check(show_all is not None and "Show all questions" in show_all.get_text(" "),
          "Show-all-questions action is present")

    check(soup.select_one("#insert-answers") is None, "Insert-answers action is not offered")

    default_keys = {"unitNav", "backToCourse", "header", "courseTabs", "lessonStatus", "statusIcons", "outlineRail", "outlineLine", "startCollapsed"}
    for element in inputs:
        key = element.get("data-setting")
        checked = element.has_attr("checked")
        expected = key in default_keys
        check(checked is expected, f"{key} HTML fallback default is {'on' if expected else 'off'}")

    check(soup.html.get("data-theme") == "system",
          "Popup uses its own system theme, independent of the SEEK theme")
    check("applyPopupTheme" not in read("popup.js"),
          "Popup does not apply the SEEK theme to itself")

    theme_options = soup.select("[data-theme-option]")
    theme_values = [element.get("data-theme-option") for element in theme_options]
    check(theme_values == ["system", "light", "dark", "black"],
          "System, Light, Dark, and Black theme options are present")
    check(soup.select_one(".theme-control[role='radiogroup']") is not None,
          "Theme control exposes a radiogroup")
    checked_themes = [
        element.get("data-theme-option")
        for element in theme_options
        if element.get("aria-checked") == "true"
    ]
    check(checked_themes == ["system"], "System theme is the accessible default")

    check(soup.select_one("#restore-defaults") is not None, "Restore defaults control is present")
    check(soup.select_one("#status[role='status'][aria-live='polite']") is not None,
          "Accessible live status message is present")
    check(len(soup.select("label.setting-row")) == 15, "Every setting has a clickable label row")

    groups = soup.select("details.cleanup-group[data-group]")
    check([g.get("data-group") for g in groups] == ["default", "optional"],
          "Default and Optional cleanup are collapsible groups")
    check(all(g.has_attr("open") for g in groups), "Both groups start open")
    check(all(g.select_one("summary.cleanup-summary .chevron") is not None for g in groups),
          "Each group header has a chevron")
    check(all(g.select_one("summary [data-count-for]") is not None for g in groups),
          "Each group header shows how many options are on")
    check(sum(len(g.select("input[data-setting]")) for g in groups) == 14,
          "The fourteen cleanup toggles sit inside a group (Hide assignment answers stays in Quiz)")
    popup_js = read("popup.js")
    check("bindGroups" in popup_js and "debloatSeek.popup.groups" in popup_js,
          "The popup remembers which groups are open")
    source_link = soup.select_one(f"a.source-link[href='{SOURCE_URL}']")
    check(source_link is not None, "Popup links to the public source repository")
    check(source_link is not None and source_link.get("target") == "_blank",
          "Source link opens in a new tab")
    check(source_link is not None and "noopener" in (source_link.get("rel") or []),
          "Source link uses rel=noopener")
    check(source_link is not None and bool(source_link.get("aria-label")),
          "Source link has an accessible label")
    check(soup.select_one("script[src='settings.js']") is not None,
          "Popup loads the shared settings helper")
    check(soup.select_one("script[src='popup.js']") is not None,
          "Popup loads its local controller")


def check_settings_model():
    print("\nSettings model")
    settings_js = read("settings.js")

    check("answers: false" in settings_js, "Assignment answer hiding is off by default")
    check("theme: 'system'" in settings_js, "System theme is the safe default")
    check("THEME_VALUES" in settings_js, "Theme values are declared once")
    check("'system', 'light', 'dark', 'black'" in settings_js,
          "Theme values include system, light, dark, and black")
    check("BOOLEAN_SETTING_KEYS" in settings_js, "Boolean settings are separated from theme")
    check("normalizeTheme" in settings_js, "Stored theme values are normalized")


def check_no_remote_code():
    print("\nNo remote code or telemetry")
    scanned = [
        "settings.js", "content.js", "show-all-questions.js", "answer-reveal.js", "styles.css", "popup.html",
        "popup.css", "popup.js", "background.js"
    ]

    forbidden = [
        r"https?://",
        r"\bfetch\s*\(",
        r"XMLHttpRequest",
        r"new\s+Function",
        r"\beval\s*\(",
        r"google-analytics",
        r"gtag\s*\(",
        r"sendBeacon"
    ]

    for name in scanned:
        text = read(name)

        if name == "popup.html":
            text = text.replace(SOURCE_URL, "")

        for pattern in forbidden:
            check(re.search(pattern, text) is None, f"{name} has no match for {pattern}")

    check("_ngcontent" not in read("styles.css"), "Generated _ngcontent attributes are not used in CSS")
    check("_ngcontent" not in read("content.js"), "Generated _ngcontent attributes are not used in JS")
    check(".remove(" not in read("content.js"), "Content script does not delete SEEK elements")
    check("style.setProperty" not in read("content.js"), "Content script does not write inline styles")


def check_css():
    print("\nStylesheet")
    css = read("styles.css")

    check(css.count("{") == css.count("}"), "CSS braces are balanced")
    check(css.count('html[data-seek-unit-nav="on"]') == 1, "Unit navigation is gated by its own state")
    check(css.count('html[data-seek-back-to-course="on"]') == 2,
          "Back-to-course selectors are gated by their own state")
    check(css.count('html[data-seek-transcript="on"]') == 2, "Transcript selectors are gated by their own state")
    check(css.count('html[data-seek-objectives="on"]') == 4,
          "Objectives selectors are gated by their own state")
    check("app-lesson-view .objectives" in css,
          "Objectives panel hiding is scoped to the lesson view")
    check("data-seek-objectives-tab" in css and "data-seek-objectives-tab" in read("content.js"),
          "Objectives tab is tagged by the content script and matched by CSS")
    check(css.count('html[data-seek-announcements="on"]') == 4,
          "Announcements selectors are gated by their own state")
    check(css.count('html[data-seek-forum="on"]') == 3, "Forum selectors are gated by their own state")
    check(css.count('html[data-seek-calculator="on"]') == 3,
          "Calculator selectors are gated by their own state")
    check(css.count('html[data-seek-top-bar="on"]') == 1, "Top header bar is gated by its own state")
    check(css.count('html[data-seek-course-tabs="on"]') == 2, "Contents/Grades tabs are gated by their own state")
    check(css.count('html[data-seek-outline-rail="on"]') == 1, "Sidebar icon rail is gated by its own state")
    check(css.count('html[data-seek-outline-line="on"]') == 1, "Open week line is gated by its own state")
    check(css.count('html[data-seek-status-icons="on"]') == 2, "Sidebar status icons are gated by their own state")
    check(css.count('html[data-seek-lesson-status="on"]') == 1,
          "Lesson status is gated by its own state")
    check(css.count('html[data-seek-answers="on"]') >= 20,
          "Assignment answer hiding is gated by its own state")
    check("app-assessment-question-view .evaluated-answer" in css,
          "Assignment answer hiding is scoped to the evaluated answer view")
    check(".reveal-badge" in css and ".expected-answer" in css,
          "Assignment answer hiding covers revealed and expected answers")
    check(".choice.is-correct" in css and ".choice.is-wrong" in css,
          "Assignment answer hiding neutralises correct and wrong choices")
    check(".evaluated-answer:not([data-seek-revealed]) .eval-header" in css
          and ".choice .choice-mark" in css,
          "Assignment answer hiding covers the verdict header and submitted-choice marker")
    check(css.count(":not([data-seek-revealed])") >= 10 and "data-seek-revealed" in read("answer-reveal.js"),
          "Assignment answer hiding skips questions revealed with their Show answer button")
    check(".debloat-answer-bar" in css and ".debloat-answer-toggle" in css,
          "Show answer button is styled")
    check(".chip.correct .chip-number" in css and ".chip.correct.is-current" in css,
          "Assignment answer hiding neutralises the question chips")
    check("startCollapsed" in read("settings.js") and "collapseDefaultUnit" in read("content.js"),
          "Start collapsed is a setting handled by the content script")
    check("data-seek-answers" in read("content.js"),
          "Content script exposes the assignment answer state")
    check("app-sidebar nav.sidebar > .sidebar-header" in css,
          "Back-to-course selector is scoped to the course navigation sidebar")
    check("course-bar" not in css,
          "Stylesheet no longer targets the retired course-bar host")
    check('aria-label^="Announcements"' in css,
          "Announcements label fallback uses a stable prefix, not a hardcoded count")
    check("display: none !important;" in css, "Targets are hidden through CSS rather than deletion")
    check('html[data-seek-theme="black"]:root' in css,
          "Black mode overrides SEEK's theme tokens with higher specificity")
    check("--color-background-surface-base: #000000;" in css,
          "Black mode uses a true black page surface")
    check("--color-background-surface-subtle: #05070b;" in css,
          "Black mode keeps subtle surfaces near black")
    check("--color-border-default: #1e2735;" in css,
          "Black mode keeps borders visible without glare")
    check(css.count('html[data-seek-cleaner="active"]') >= 100,
          "Premium interface rules are gated by the active content state")
    check("--seek-radius-lg: 1.6rem;" in css,
          "Shared large radius token is declared")
    check("--seek-canvas: #f5f6f8;" in css,
          "Shared canvas token is declared")
    check("--seek-text-base: 1.5rem;" in css,
          "Shared body type token is declared")
    check("--seek-duration: 180ms;" in css,
          "Shared motion duration is declared")
    check(".lesson-view .video-container" not in css,
          "Video player and lesson surfaces are left untouched")
    check("app-course-overview .module-card" in css,
          "Course overview module cards are styled")
    check("app-course-overview .module-status" in css,
          "Course overview module status is styled")
    check("app-course-overview .overview-card .continue-learning .btn" in css,
          "Course overview primary action is styled")
    check("grid-template-columns: minmax(0, 1fr) 30rem" in css,
          "Course overview removes the empty left rail")
    check("app-assessments-view .submission-overview" in css,
          "Assessment submission overview is styled")
    check("@media (prefers-reduced-motion: reduce)" in css,
          "Reduced-motion preferences are respected")
    check(":focus-visible" in css,
          "Visible keyboard focus states are declared")
    check("linear-gradient" not in css,
          "Decorative gradients are avoided in the redesign")


def check_readme():
    print("\nREADME")
    readme = read("README.md")
    required_phrases = [
        "chrome://extensions",
        "Developer mode",
        "Load unpacked",
        "chrome.storage.sync",
        "Troubleshooting",
        "Known limitations",
        "Calculator",
        "Objectives",
        "GitHub",
        "Assignment",
        "Back to course",
        "Black",
        "System"
    ]

    for phrase in required_phrases:
        check(phrase.lower() in readme.lower(), f"README mentions {phrase}")


def check_public_docs():
    print("\nPublic repository")
    check((ROOT / "CONTRIBUTING.md").is_file(), "Contributor guide is present")
    check((ROOT / "LICENSE").is_file(), "License file is present")
    check("MIT License" in read("LICENSE"), "License is MIT")
    check((ROOT / "docs" / "popup-1.6.png").is_file(), "Popup screenshot is present")
    check("CONTRIBUTING.md" in read("README.md"),
          "README links to the contributor guide")


def main():
    check_manifest()
    check_syntax()
    check_popup()
    check_settings_model()
    check_no_remote_code()
    check_css()
    check_readme()
    check_public_docs()

    if failures:
        print(f"\n{len(failures)} check(s) failed.")
        return 1

    print("\nAll static checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
