#!/usr/bin/env python3
"""End-to-end browser checks for Debloat SEEK.

Uses Playwright with an unbranded Chrome for Testing build because branded
Google Chrome 137+ ignores --load-extension. The test serves a privacy-safe DOM
fixture from the real SEEK origin and loads the unpacked extension.

Install a test browser once:
    npx --yes @puppeteer/browsers install chrome@stable --path /tmp/opencode/browsers

Run:
    python3 tests/e2e_extension.py
"""

from pathlib import Path
import os
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = (ROOT / "tests" / "fixtures" / "seek-fixture.html").read_text(encoding="utf-8")
OVERVIEW_FIXTURE = (ROOT / "tests" / "fixtures" / "course-overview-fixture.html").read_text(encoding="utf-8")
ASSESSMENT_FIXTURE = (ROOT / "tests" / "fixtures" / "assessment-fixture.html").read_text(encoding="utf-8")
ASSIGNMENT_FIXTURE = (ROOT / "tests" / "fixtures" / "assignment-fixture.html").read_text(encoding="utf-8")
QUIZ_FIXTURE = (ROOT / "tests" / "fixtures" / "quiz-fixture.html").read_text(encoding="utf-8")
def outline_page(open_unit, selected):
    """A minimal copy of SEEK's contents sidebar. Clicking a unit header
    toggles it, like SEEK's own component does."""
    units = []
    for number, title in enumerate(("Course Introduction", "Week 1", "Week 2")):
        is_open = number == open_unit
        rows = "".join(
            f'<button type="button" class="child-row{" is-selected" if (number, row) == selected else ""}">'
            f'<span class="child-title">Lesson {number}.{row}</span></button>'
            for row in range(2)
        )
        units.append(
            f'<div class="unit-container{" is-open" if is_open else ""}" id="unit-{number}">'
            f'<button type="button" class="unit-header"><span class="unit-title">{title}</span></button>'
            f'<div class="child-container"><div class="child-list">{rows}</div></div></div>'
        )
    return (
        "<!doctype html><html><body><app-root><app-canvas><div class='side'><app-sidebar>"
        "<nav class='sidebar'><div class='sidebar-content'><div class='outline-nav'>"
        + "".join(units)
        + "</div></div></nav></app-sidebar></div></app-canvas></app-root>"
        "<script>document.addEventListener('click', (event) => {"
        "const header = event.target.closest('.unit-header'); if (!header) return;"
        "header.closest('.unit-container').classList.toggle('is-open');});</script>"
        "</body></html>"
    )


OUTLINE_START = outline_page(open_unit=0, selected=(0, 0))
OUTLINE_RESUME = outline_page(open_unit=2, selected=(2, 1))
REVIEW_FIXTURE = (ROOT / "tests" / "fixtures" / "assessment-review-fixture.html").read_text(encoding="utf-8")
MINIMAL = "<!doctype html><html lang='en'><body><h1>SEEK</h1></body></html>"
SEEK_PATTERNS = [
    "https://seek.study.iitm.ac.in/**",
    "https://seek.onlinedegree.iitm.ac.in/**"
]
STORAGE_KEY = "debloatSeek.settings.v1"

DEFAULT_SETTINGS = {
    "unitNav": True,
    "backToCourse": True,
    "header": True,
    "courseTabs": True,
    "transcript": False,
    "answers": False,
    "objectives": False,
    "announcements": False,
    "forum": False,
    "calculator": False,
    "lessonStatus": True,
    "statusIcons": True,
    "outlineRail": True,
    "outlineLine": True,
    "startCollapsed": True,
    "theme": "system"
}

BOOLEAN_SETTINGS = {
    key: value for key, value in DEFAULT_SETTINGS.items() if key != "theme"
}

ATTRIBUTES = {
    "unitNav": "data-seek-unit-nav",
    "backToCourse": "data-seek-back-to-course",
    "header": "data-seek-top-bar",
    "courseTabs": "data-seek-course-tabs",
    "transcript": "data-seek-transcript",
    "answers": "data-seek-answers",
    "objectives": "data-seek-objectives",
    "announcements": "data-seek-announcements",
    "forum": "data-seek-forum",
    "calculator": "data-seek-calculator",
    "lessonStatus": "data-seek-lesson-status",
    "statusIcons": "data-seek-status-icons",
    "outlineRail": "data-seek-outline-rail",
    "outlineLine": "data-seek-outline-line",
    "startCollapsed": "data-seek-start-collapsed",
}

TARGETS = {
    "unitNav": 'nav.unit-nav[aria-label="Previous and next unit"]',
    "backToCourse": 'app-sidebar nav.sidebar > .sidebar-header',
    "backToCourseDivider": 'app-sidebar nav.sidebar > .sidebar-header + .section-divider',
    "sidebarFooterDivider": '#footer-divider',
    "transcript": 'app-lesson-view aside.transcript-panel',
    "objectives": 'app-lesson-view .objectives',
    "objectivesTab": 'app-lesson-view [data-seek-objectives-tab]',
    "objectivesOnlyBar": 'app-lesson-view [data-seek-objectives-only]',
    "announcements": 'nav.actions app-button[data-announcements-trigger]',
    "forum": 'nav.actions app-button[label="Forum"]',
    "calculator": 'nav.actions app-button[label="Calculator"]',
    "header": 'app-canvas app-bar.canvas-bar',
    "courseTabs": 'nav.actions > app-tab-bar',
    "courseTabsDivider": 'nav.actions > app-tab-bar + span.vertical-divider-solid-light-thin',
    "lessonStatus": 'app-title-bar app-lesson-status',
    "outlineRail": 'app-sidebar .outline-rail',
    "outlineLine": 'app-sidebar .unit-container.is-open',
}

failures = []
page_errors = []


def check(condition, message):
    if condition:
        print(f"  PASS  {message}")
    else:
        print(f"  FAIL  {message}")
        failures.append(message)


def find_chrome():
    candidates = []

    configured = os.environ.get("SEEK_TEST_CHROME")

    if configured:
        candidates.append(Path(configured))

    candidates.extend(sorted(Path("/tmp/opencode/browsers/chrome").glob("*/chrome-linux64/chrome")))
    candidates.extend(sorted(Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux64/chrome")))

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    return None


def route_handler(route):
    request = route.request

    if request.resource_type != "document":
        route.abort()
        return

    url = request.url.rstrip("/")

    if url.endswith("/courses/empty"):
        body = MINIMAL
    elif url.endswith("/courses/overview"):
        body = OVERVIEW_FIXTURE
    elif url.endswith("/courses/assessment"):
        body = ASSESSMENT_FIXTURE
    elif url.endswith("/courses/assignment"):
        body = ASSIGNMENT_FIXTURE
    elif url.endswith("/courses/quiz"):
        body = QUIZ_FIXTURE
    elif url.endswith("/courses/review"):
        body = REVIEW_FIXTURE
    elif url.endswith("/courses/outline-start"):
        body = OUTLINE_START
    elif url.endswith("/courses/outline-resume"):
        body = OUTLINE_RESUME
    else:
        body = FIXTURE

    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)


def display_of(page, selector):
    return page.locator(selector).first.evaluate("element => getComputedStyle(element).display")


def check_hidden(page, selector, should_be_hidden, label):
    try:
        actual = display_of(page, selector)
    except Exception as error:
        check(False, f"{label}: selector {selector!r} is missing ({error})")
        return

    if should_be_hidden:
        check(actual == "none", f"{label} is hidden (display: {actual})")
    else:
        check(actual != "none", f"{label} is visible (display: {actual})")


def computed_style(page, selector, property_name):
    return page.locator(selector).first.evaluate(
        "(element, propertyName) => getComputedStyle(element).getPropertyValue(propertyName).trim()",
        property_name
    )


def theme_surface(page):
    return page.evaluate(
        "() => getComputedStyle(document.documentElement).getPropertyValue('--color-background-surface-base').trim()"
    )


def popup_surface(popup):
    return popup.evaluate(
        "() => getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()"
    )


def expected_theme_surface(resolved_theme):
    return {
        "light": "#ffffff",
        "dark": "#1b1d29",
        "black": "#000000"
    }[resolved_theme]


def expected_popup_surface(popup):
    return popup.evaluate(
        "() => matchMedia('(prefers-color-scheme: dark)').matches ? '#131417' : '#f2f3f4'"
    )


def wait_for_root(page, settings):
    expected = {
        ATTRIBUTES[key]: "on" if settings[key] else "off"
        for key in ATTRIBUTES
    }

    page.wait_for_function(
        """(expected) => {
            const root = document.documentElement;
            return root.getAttribute('data-seek-cleaner') === 'active'
                && Object.entries(expected).every(([name, value]) => root.getAttribute(name) === value);
        }""",
        arg=expected,
        timeout=5000
    )


def check_theme(page, expected_setting):
    expected_resolved = page.evaluate(
        """(theme) => theme === 'system'
            ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
            : theme""",
        expected_setting
    )
    actual_setting = page.evaluate("() => document.documentElement.getAttribute('data-seek-theme-setting')")
    actual_resolved = page.evaluate("() => document.documentElement.getAttribute('data-seek-theme')")
    actual_seek = page.evaluate("() => document.documentElement.getAttribute('data-theme')")

    check(actual_setting == expected_setting,
          f"theme setting is {expected_setting} (got {actual_setting})")
    check(actual_resolved == expected_resolved,
          f"theme resolves to {expected_resolved} (got {actual_resolved})")
    check(actual_seek == ("light" if expected_resolved == "light" else "dark"),
          f"SEEK data-theme matches {expected_resolved}")

    return expected_resolved


def check_default_page(page, theme="system"):
    resolved_theme = check_theme(page, theme)
    check(theme_surface(page) == expected_theme_surface(resolved_theme),
          f"page surface matches {resolved_theme} theme")

    check_hidden(page, TARGETS["unitNav"], True, "unit navigation")
    check_hidden(page, TARGETS["backToCourse"], True, "Back to course tile")
    check_hidden(page, TARGETS["backToCourseDivider"], True, "Back to course divider")
    check_hidden(page, "nav.sidebar .sidebar-content", False, "sidebar contents list")
    check_hidden(page, TARGETS["sidebarFooterDivider"], False, "divider above the sidebar footer")
    check_hidden(page, TARGETS["transcript"], False, "transcript panel")
    check_hidden(page, TARGETS["announcements"], False, "announcements trigger")
    check_hidden(page, TARGETS["forum"], False, "forum trigger")
    check_hidden(page, TARGETS["calculator"], False, "calculator trigger")
    check_hidden(page, TARGETS["header"], True, "top header bar")
    check_hidden(page, TARGETS["courseTabs"], True, "Contents | Grades tabs")
    check_hidden(page, TARGETS["courseTabsDivider"], True, "divider after the Contents | Grades tabs")
    check_hidden(page, "app-lesson-view app-tab-bar", False, "lesson tab bar")
    check_hidden(page, TARGETS["lessonStatus"], True, "lesson status dropdown")
    check_hidden(page, "#progress-icon", True, "in-progress sidebar icon")
    check_hidden(page, "#done-icon", True, "completed sidebar icon")
    check_hidden(page, "#todo-icon", True, "not-started sidebar icon")
    check_hidden(page, "#unit-done-icon", True, "completed-week sidebar icon")
    check_hidden(page, "#unit-count", False, "week progress count")
    check_hidden(page, TARGETS["outlineRail"], True, "collapsed sidebar icon rail")
    check_hidden(page, "#decoy-outline-rail", False, "unrelated icon rail")
    check(computed_style(page, TARGETS["outlineLine"], "border-left-color") == "rgba(0, 0, 0, 0)",
          "the open week line is transparent")
    check(computed_style(page, "#decoy-open-unit", "border-left-color") != "rgba(0, 0, 0, 0)",
          "an open unit outside the sidebar keeps its border")

    # These must never be caught by the scoped selectors.
    check_hidden(page, "nav.actions > span.divider", False, "course-actions divider decoy")
    check_hidden(page, "#decoy-app-bar", False, "unrelated app bar")
    check_hidden(page, "#decoy-back-tile", False, "unrelated back tile")
    check_hidden(page, "#decoy-sidebar-header", False, "unrelated sidebar header")
    check_hidden(page, "#decoy-section-divider", False, "unrelated section divider")
    check_hidden(page, "#decoy-lesson-status", False, "unrelated lesson status")
    check_hidden(page, "#decoy-progress-icon", False, "unrelated in-progress icon")
    check_hidden(page, "#decoy-unit-nav", False, "unrelated unit navigation")
    check_hidden(page, "#decoy-announcements", False, "unrelated announcements button")
    check_hidden(page, "#decoy-forum", False, "unrelated forum button")
    check_hidden(page, "#decoy-calculator", False, "unrelated calculator button")
    check_hidden(page, "#decoy-transcript", False, "unrelated transcript panel")
    check_hidden(page, 'button[aria-label="Close announcements"]', False, "announcements panel close button")


def check_stock_lesson(page):
    checks = [
        ('.lesson-view', 'padding', '16px', "lesson surface keeps SEEK's original padding"),
        ('.lesson-view', 'gap', '8px', "lesson surface keeps SEEK's original column gap"),
        ('.unit-view .title-bar .title', 'font-size', '14px',
         "lesson title keeps SEEK's original type scale"),
        ('.lesson-view .video-container', 'border-radius', '0px',
         "video player keeps SEEK's original shape")
    ]

    for selector, property_name, expected, label in checks:
        actual = computed_style(page, selector, property_name)
        check(actual == expected, f"{label} ({property_name}: {actual})")

    check_hidden(page, TARGETS["objectives"], False, "objectives panel stays visible by default")
    check_hidden(page, TARGETS["objectivesTab"], False, "objectives tab stays visible by default")
    check_hidden(page, TARGETS["objectivesOnlyBar"], False,
                 "objectives-only tab bar stays visible by default")
    check_hidden(page, "#decoy-objectives", False, "unrelated objectives panel")


def check_workspace_redesign(page):
    checks = [
        ('.outline-title', 'font-size', '11px', "contents label uses the compact type scale"),
        ('.unit-header', 'border-top-left-radius', '8px', "unit headers use the shared radius"),
        ('.child-row', 'border-top-left-radius', '8px', "lesson rows use the shared radius"),
        ('.title-bar', 'padding', '12px 24px', "lesson header uses the workspace rhythm"),
        ('.title-bar .title-icon', 'color', 'rgb(122, 130, 150)',
         "lesson header icon stays quiet"),
        ('.tab-bar-wrapper', 'border-top-left-radius', '12px', "lesson tabs use the shared radius"),
        ('.tab-item', 'height', '32px', "lesson tabs use a compact height"),
        ('.tab-item', 'z-index', '1', "lesson tab labels stay above the slider"),
        ('.objectives', 'border-top-left-radius', '12px',
         "objectives panel uses the shared radius"),
        ('.transcript-panel', 'border-top-left-radius', '12px',
         "transcript panel uses the shared radius"),
        ('.transcript-panel .cue', 'display', 'grid',
         "transcript cues use a two-column rhythm")
    ]

    for selector, property_name, expected, label in checks:
        actual = computed_style(page, selector, property_name)
        check(actual == expected, f"{label} ({property_name}: {actual})")

    check(computed_style(page, 'body', 'background-color') == 'rgb(245, 246, 248)',
          "workspace sits on the quiet canvas")


def check_sidebar_stability(page):
    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            if (!nav) return;

            // Constrain the list and add height so it scrolls like a full course.
            nav.style.height = '600px';
            nav.style.flex = '0 0 auto';

            const filler = document.createElement('div');
            filler.dataset.sidebarFiller = '';
            filler.style.height = '1600px';
            nav.appendChild(filler);

            // Mimic SEEK's own unit toggle so expansion restoration is visible.
            if (!window.__seekOutlineToggle) {
                window.__seekOutlineToggle = true;
                document.addEventListener('click', (event) => {
                    const header = event.target.closest('.unit-header');
                    if (!header) return;

                    const unit = header.closest('.unit-container');
                    const open = !unit.classList.contains('is-open');
                    unit.classList.toggle('is-open', open);
                    header.setAttribute('aria-expanded', String(open));

                    const child = unit.querySelector('.child-container');
                    if (child) {
                        child.classList.toggle('is-open', open);
                        if (open) child.removeAttribute('inert');
                        else child.setAttribute('inert', '');
                    }
                });
            }
        }"""
    )

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.scrollTop = 0;
            nav.scrollTo({top: 300, behavior: 'auto'});
        }"""
    )
    page.wait_for_timeout(300)
    allowed = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(allowed == 300, f"sidebar keeps the first reveal (scrollTop: {allowed})")

    page.wait_for_timeout(1800)

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.scrollTo({top: 0, behavior: 'auto'});
        }"""
    )
    page.wait_for_timeout(150)
    suppressed = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(suppressed == 300, f"sidebar ignores a same-lesson re-reveal (scrollTop: {suppressed})")

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.dispatchEvent(new WheelEvent('wheel', {bubbles: true}));
            nav.scrollTop = 500;
        }"""
    )
    page.wait_for_timeout(400)

    state = page.evaluate(
        """() => {
            const key = 'debloatSeek.outline.' + location.pathname.split('/')[2];
            return JSON.parse(sessionStorage.getItem(key) || 'null');
        }"""
    )
    check(isinstance(state, dict) and state.get("scrollTop") == 500,
          "sidebar stores the learner's scroll position")
    check(isinstance(state, dict) and len(state.get("units", [])) == 2,
          "sidebar stores expanded units")

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            const clone = nav.cloneNode(true);
            clone.scrollTop = 0;

            const firstUnit = clone.querySelector('.unit-container');
            if (firstUnit) {
                firstUnit.classList.remove('is-open');
                const header = firstUnit.querySelector('.unit-header');
                if (header) header.setAttribute('aria-expanded', 'false');
                const child = firstUnit.querySelector('.child-container');
                if (child) {
                    child.classList.remove('is-open');
                    child.setAttribute('inert', '');
                }
            }

            nav.replaceWith(clone);
        }"""
    )
    page.wait_for_timeout(500)

    scroll_restored = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(scroll_restored == 500,
          f"sidebar restores scroll after a remount (scrollTop: {scroll_restored})")

    expanded = page.evaluate(
        """() => {
            const unit = document.querySelector('app-course-outline .unit-container');
            return unit ? unit.classList.contains('is-open') : false;
        }"""
    )
    check(expanded, "sidebar restores expanded units after a remount")

    page.evaluate(
        """() => {
            history.pushState({}, '', '/courses/test?tab=outline&id=43');
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.scrollTo({top: 700, behavior: 'auto'});
        }"""
    )
    page.wait_for_timeout(300)
    different_lesson = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(different_lesson == 700,
          f"sidebar lets a different lesson reveal (scrollTop: {different_lesson})")

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.scrollTo({top: 200, behavior: 'auto'});
        }"""
    )
    page.wait_for_timeout(150)
    same_lesson = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(same_lesson == 700,
          f"sidebar protects the new lesson position (scrollTop: {same_lesson})")

    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            const units = Array.from(nav.querySelectorAll('.unit-container')).map((unit, index) => ({
                index,
                title: (unit.querySelector('.unit-title')?.textContent || '').trim(),
                open: unit.classList.contains('is-open')
            }));

            sessionStorage.setItem('debloatSeek.outline.test', JSON.stringify({
                scrollTop: 100,
                selectedId: '42',
                units,
                updatedAt: Date.now()
            }));

            const clone = nav.cloneNode(true);
            clone.scrollTop = 0;
            nav.replaceWith(clone);
        }"""
    )
    page.wait_for_timeout(100)
    page.evaluate(
        """() => {
            const nav = document.querySelector('app-course-outline .outline-nav');
            nav.scrollTo({top: 700, behavior: 'auto'});
        }"""
    )
    page.wait_for_timeout(300)
    fresh_lesson = page.evaluate(
        """() => document.querySelector('app-course-outline .outline-nav').scrollTop"""
    )
    check(fresh_lesson == 700,
          f"sidebar does not restore a previous lesson position (scrollTop: {fresh_lesson})")


def check_assignment_review(page, hidden):
    header = 'app-assessment-question-view .evaluated-answer > .header'
    badge = 'app-assessment-question-view .evaluated-answer .reveal-badge'
    feedback = 'app-assessment-question-view .evaluated-answer .choice-feedback'
    wrong_choice = 'app-assessment-question-view .evaluated-answer .choice.is-wrong'
    expected_choice = 'app-assessment-question-view .evaluated-answer .choice.is-expected'
    selected_radio = 'app-assessment-question-view .evaluated-answer .choice .radio.is-checked'
    radio_dot = 'app-assessment-question-view .evaluated-answer .choice .radio-dot'
    checkbox_icon = 'app-assessment-question-view .evaluated-answer .choice .checkbox.is-checked svg'
    answer_label = 'app-assessment-question-view .evaluated-answer .short-answer .answer-label'
    short_answer = 'app-assessment-question-view .evaluated-answer .short-answer .show-submission'
    chip_badge = 'app-assessment-question-view .chip.correct .badge'
    instructions_badge = 'app-assessment-question-view .chip.instructions .badge'
    instructions_circle = 'app-assessment-question-view .chip.instructions .circle'
    chip_circle = 'app-assessment-question-view .chip.correct.current .circle'
    chip_current = 'app-assessment-question-view .chip.correct.current'
    success_cell = 'app-assessment-question-view .cell.has-success'
    incorrect_panel = 'app-assessment-question-view .evaluated-answer.incorrect'
    linear_header = ('app-assessment-question-view app-assessment-linear-view '
                     '.linear-view .evaluated-answer .eval-header')
    linear_text = ('app-assessment-question-view app-assessment-linear-view '
                   '.linear-view .evaluated-answer .eval-text')
    linear_feedback = 'app-assessment-question-view app-assessment-linear-view .linear-view .feedback'
    linear_incorrect = ('app-assessment-question-view app-assessment-linear-view '
                        '.linear-view .evaluated-answer.incorrect')

    if hidden:
        check_hidden(page, header, True, "reviewed answer header is hidden")
        check_hidden(page, badge, True, "correct/expected badges are hidden")
        check_hidden(page, feedback, True, "per-choice feedback is hidden")
        check_hidden(page, radio_dot, True, "selected radio marker is hidden")
        check_hidden(page, checkbox_icon, True, "checked checkbox marker is hidden")
        check_hidden(page, answer_label, True, "short-answer label is hidden")
        check_hidden(page, short_answer, True, "submitted and expected short answers are hidden")
        check_hidden(page, chip_badge, True, "question correctness badges are hidden")
        check_hidden(page, linear_header, True, "list-view verdict header is hidden")
        check_hidden(page, linear_text, True, "list-view verdict text is hidden")
        check_hidden(page, linear_feedback, True, "list-view feedback is hidden")
        check(computed_style(page, linear_incorrect, 'border-color') == 'rgb(223, 228, 237)',
              "list-view answer panel border is neutralised")
        check_hidden(page, instructions_badge, False, "instructions chip badge stays visible")
        check(computed_style(page, instructions_circle, 'background-color') == 'rgb(224, 242, 254)',
              "instructions chip keeps its own colour")

        check(computed_style(page, wrong_choice, 'background-color') == 'rgb(249, 249, 250)',
              "wrong choice uses the neutral surface")
        check(computed_style(page, expected_choice, 'background-color') == 'rgb(249, 249, 250)',
              "expected choice uses the neutral surface")
        check(computed_style(page, wrong_choice, 'border-color') == 'rgba(0, 0, 0, 0)',
              "wrong choice border is neutralised")
        check(computed_style(page, expected_choice, 'border-style') == 'solid',
              "expected choice dashed border is neutralised")
        check(computed_style(page, selected_radio, 'border-color') == 'rgb(223, 228, 237)',
              "selected radio border is neutralised")
        check(computed_style(page, success_cell, 'border-color') == 'rgb(223, 228, 237)',
              "review cell border is neutralised")
        check(computed_style(page, incorrect_panel, 'border-color') == 'rgb(223, 228, 237)',
              "review panel border is neutralised")
        check(computed_style(page, chip_circle, 'background-color') == 'rgb(246, 246, 246)',
              "question chips lose correctness colour")
        check(computed_style(page, chip_circle, 'color') == 'rgb(36, 36, 36)',
              "question chip numbers use the default text colour")
        check(computed_style(page, chip_current, 'border-color') == 'rgb(36, 36, 36)',
              "current question keeps a neutral marker")
    else:
        check_hidden(page, header, False, "reviewed answer header is visible")
        check_hidden(page, badge, False, "correct/expected badges are visible")
        check_hidden(page, feedback, False, "per-choice feedback is visible")
        check_hidden(page, radio_dot, False, "selected radio marker is visible")
        check_hidden(page, checkbox_icon, False, "checked checkbox marker is visible")
        check_hidden(page, answer_label, False, "short-answer label is visible")
        check_hidden(page, short_answer, False, "submitted and expected short answers are visible")
        check_hidden(page, chip_badge, False, "question correctness badges are visible")
        check_hidden(page, linear_header, False, "list-view verdict header is visible")
        check_hidden(page, linear_text, False, "list-view verdict text is visible")
        check_hidden(page, linear_feedback, False, "list-view feedback is visible")
        check(computed_style(page, linear_incorrect, 'border-color') == 'rgb(217, 45, 32)',
              "list-view answer panel keeps SEEK's error border")
        check_hidden(page, instructions_badge, False, "instructions chip badge is visible by default")

        check(computed_style(page, wrong_choice, 'background-color') == 'rgb(254, 243, 242)',
              "wrong choice keeps SEEK's error tint")
        check(computed_style(page, expected_choice, 'background-color') == 'rgb(255, 250, 235)',
              "expected choice keeps SEEK's warning tint")
        check(computed_style(page, success_cell, 'border-color') == 'rgb(3, 152, 85)',
              "review cell keeps SEEK's success border")
        check(computed_style(page, incorrect_panel, 'border-color') == 'rgb(217, 45, 32)',
              "review panel keeps SEEK's error border")
        check(computed_style(page, chip_circle, 'background-color') == 'rgb(3, 152, 85)',
              "current question keeps its correctness colour")
        check(computed_style(page, chip_current, 'border-color') == 'rgb(3, 152, 85)',
              "current question keeps its correctness border")


def check_overview_redesign(page):
    checks = [
        ('.overview-page', 'padding', '24px', 'course overview uses the page rhythm'),
        ('.overview-page', 'gap', '24px', 'course overview uses consistent spacing'),
        ('.overview-card', 'border-radius', '16px', 'course overview card uses the shared radius'),
        ('.course-header', 'padding', '24px', 'course header has generous padding'),
        ('.course-header', 'background-color', 'rgb(255, 255, 255)', 'course header sits on the card surface'),
        ('.course-header', 'border-bottom-width', '1px', 'course header is divided by a hairline'),
        ('.course-title', 'font-size', '22px', 'course title has clear hierarchy'),
        ('.course-title', 'font-weight', '700', 'course title has strong emphasis'),
        ('.module-card', 'border-radius', '16px', 'module cards use the shared radius'),
        ('.module-card', 'padding', '16px', 'module cards use consistent padding'),
        ('.widget', 'border-radius', '16px', 'side widgets use the shared radius'),
        ('.due-item', 'padding', '12px 8px', 'upcoming items use compact spacing')
    ]

    for selector, property_name, expected, label in checks:
        actual = computed_style(page, selector, property_name)
        check(actual == expected, f"{label} ({property_name}: {actual})")

    columns = computed_style(page, '.overview-page', 'grid-template-columns')
    check(len(columns.split()) == 2, f"course overview removes the empty left rail ({columns})")
    check(computed_style(page, '.overview-side', 'width') == '300px',
          "course overview keeps one supporting rail")

    page.locator('.module-card').first.hover()
    page.wait_for_timeout(220)
    check(computed_style(page, '.module-card', 'transform') == 'matrix(1, 0, 0, 1, 0, -1)',
          "module cards lift subtly on hover")

    page.locator('.module-card').first.focus()
    check(computed_style(page, '.module-card', 'outline-width') == '2px',
          "module cards have a visible keyboard focus ring")

    page.emulate_media(reduced_motion='reduce')
    page.wait_for_timeout(50)
    durations = computed_style(page, '.module-card', 'transition-duration')
    check(
        all(float(part.strip().rstrip('s')) <= 0.001 for part in durations.split(',') if part.strip()),
        f"reduced motion removes long transitions ({durations})"
    )
    page.emulate_media(reduced_motion='no-preference', color_scheme='light')

    check(computed_style(page, '.continue-learning .btn', 'border-radius') == '8px',
          "course overview primary action uses the compact radius")
    check(computed_style(page, '.continue-learning .btn', 'background-color') not in ('rgba(0, 0, 0, 0)', 'transparent'),
          "course overview primary action has a filled primary surface")
    check(computed_style(page, '.module-status', 'border-radius') == '999px',
          "module status uses a quiet pill")
    check(computed_style(page, '.module-progress', 'height') == '4px',
          "module progress uses a slim track")

    original_viewport = page.viewport_size

    for width, height, label in [(768, 900, 'tablet'), (390, 844, 'phone')]:
        page.set_viewport_size({'width': width, 'height': height})
        page.wait_for_timeout(150)
        overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
        check(not overflow, f"course overview has no horizontal overflow at {label} width")

        side_top = page.evaluate("() => document.querySelector('.overview-side').getBoundingClientRect().top")
        modules_top = page.evaluate("() => document.querySelector('.modules').getBoundingClientRect().top")
        check(side_top > modules_top, f"supporting rail follows course contents at {label} width")

    page.set_viewport_size(original_viewport)
    page.wait_for_timeout(100)


def check_assessment_redesign(page):
    checks = [
        ('.pa-start-page', 'padding', '24px', 'assessment start page uses the page rhythm'),
        ('.assessment-instructions', 'border-radius', '16px', 'assessment instructions use the shared radius'),
        ('.submission-overview', 'border-radius', '16px', 'submission overview uses the shared radius'),
        ('.submission-overview', 'padding', '24px', 'submission overview has generous padding'),
        ('.submission-overview', 'background-color', 'rgb(249, 249, 250)',
         'submission overview uses the subtle surface'),
        ('.card-title', 'font-size', '11px', 'submission label uses the compact type scale'),
        ('.card-title', 'font-weight', '600', 'submission label has clear emphasis'),
        ('.earned', 'font-size', '32px', 'submission score has strong hierarchy'),
        ('.earned', 'font-weight', '700', 'submission score has strong emphasis'),
        ('.submission-toolbar', 'border-radius', '12px', 'submission toolbar uses the compact radius'),
        ('.test-case-card', 'border-radius', '12px', 'test cases use the compact radius'),
        ('.test-case-card', 'background-color', 'rgb(249, 249, 250)',
         'test cases use the subtle surface')
    ]

    for selector, property_name, expected, label in checks:
        actual = computed_style(page, selector, property_name)
        check(actual == expected, f"{label} ({property_name}: {actual})")


def check_show_all_questions(context, extension_id):
    page = context.new_page()
    page.on("pageerror", lambda error: page_errors.append(f"quiz: {error}"))
    page.emulate_media(color_scheme="light")
    page.goto("https://seek.study.iitm.ac.in/courses/quiz", wait_until="domcontentloaded")
    wait_for_root(page, BOOLEAN_SETTINGS)
    page.wait_for_selector("#saq-launcher.is-shown", timeout=5000)

    check(page.locator("#saq-launcher").inner_text().strip() == "Show all questions",
          "quiz page shows the Show all questions launcher")

    popup = open_popup(context, extension_id)
    page.bring_to_front()
    popup.evaluate("() => document.getElementById('show-all-questions').click()")
    page.wait_for_selector("#saq-sheet.is-open", timeout=10000)

    check(page.locator(".saq-block").count() == 3,
          "show all questions captures every question")
    check(page.locator(".saq-title").inner_text() == "All questions",
          "show all questions opens the question sheet")
    check(page.locator(".saq-clock-val").inner_text() == "12:34",
          "question sheet mirrors the live timer")
    check(page.locator('.saq-btn[data-act="pdf"]').count() == 1,
          "question sheet offers a PDF download action")

    block = page.locator('.saq-block[data-q="1"]')
    block.locator('[role="radio"]').nth(1).click()
    page.wait_for_function(
        """() => !document.querySelector('.saq-block[data-q="1"]')?.classList.contains('is-syncing')""",
        timeout=15000
    )
    check(block.locator('[role="radio"]').nth(1).get_attribute("aria-checked") == "true",
          "answering in the sheet updates the live quiz question")

    page.locator('.saq-btn[data-act="dismiss"]').click()
    page.wait_for_function(
        "() => !document.querySelector('#saq-sheet')?.classList.contains('is-open')",
        timeout=5000
    )
    check(page.locator("#saq-launcher").evaluate("element => element.classList.contains('is-shown')"),
          "closing the sheet restores the launcher")

    page.close()


def check_answer_reveal(page):
    print("\nShow answer button")
    bar = 'app-assessment-question-view .evaluated-answer > .debloat-answer-bar'
    page.wait_for_selector(bar, timeout=5000)
    check(page.locator(bar).count() == page.locator('app-assessment-question-view .evaluated-answer').count(),
          "every reviewed question gets a Show answer bar")

    header = 'app-assessment-question-view .evaluated-answer > .header'
    badge = 'app-assessment-question-view .evaluated-answer .reveal-badge'
    wrong_choice = 'app-assessment-question-view .evaluated-answer .choice.is-wrong'
    button = page.locator('.debloat-answer-toggle').first

    check(button.inner_text() == "Show answer", "the button starts as Show answer")
    check_hidden(page, header, True, "verdict is hidden before Show answer")
    check_hidden(page, badge, True, "badges are hidden before Show answer")
    neutral = computed_style(page, wrong_choice, 'background-color')

    button.click()
    page.wait_for_function(
        "() => document.querySelector('app-assessment-question-view .evaluated-answer')"
        "?.hasAttribute('data-seek-revealed')",
        timeout=5000
    )
    check(button.inner_text() == "Hide answer", "the button switches to Hide answer")
    check_hidden(page, header, False, "verdict is shown after Show answer")
    check_hidden(page, badge, False, "badges are shown after Show answer")
    check(computed_style(page, wrong_choice, 'background-color') != neutral,
          "the wrong choice recovers its own colour after Show answer")

    button.click()
    page.wait_for_function(
        "() => !document.querySelector('app-assessment-question-view .evaluated-answer')"
        "?.hasAttribute('data-seek-revealed')",
        timeout=5000
    )
    check(button.inner_text() == "Show answer", "the button returns to Show answer")
    check_hidden(page, header, True, "verdict is hidden again after Hide answer")


def check_answer_reveal_current_layout(context):
    print("\nShow answer button (current SEEK layout)")
    page = context.new_page()
    page.on("pageerror", lambda error: page_errors.append(f"review: {error}"))
    page.goto("https://seek.study.iitm.ac.in/courses/review", wait_until="domcontentloaded")
    page.wait_for_function(
        """() => document.documentElement.getAttribute('data-seek-answers') === 'on'""",
        timeout=5000
    )
    page.wait_for_selector('.debloat-answer-bar', timeout=5000)

    check(page.locator('.evaluated-answer > .debloat-answer-bar').count() == 3,
          "each reviewed question in the paged and list views gets its own button")

    paged = '.assessment-question-view > .cell .evaluated-answer'
    list_q1 = '#list-q1 .evaluated-answer'
    list_q2 = '#list-q2 .evaluated-answer'

    def shown(scope):
        return all(
            display_of(page, f"{scope} {part}") != "none"
            for part in (".eval-header", ".reveal-badge", ".choice-mark")
        )

    def hidden(scope):
        return all(
            display_of(page, f"{scope} {part}") == "none"
            for part in (".eval-header", ".reveal-badge", ".choice-mark")
        )

    check(hidden(paged) and hidden(list_q1) and hidden(list_q2),
          "verdict, badges, and the submitted marker start hidden everywhere")

    page.locator(f"{list_q2} .debloat-answer-toggle").click()
    page.wait_for_function(
        "() => document.querySelector('#list-q2 .evaluated-answer')?.hasAttribute('data-seek-revealed')",
        timeout=5000
    )
    check(shown(list_q2), "Show answer reveals the verdict, badge, and marker for that question")
    check(page.locator(f"{list_q2} .debloat-answer-toggle").inner_text() == "Hide answer",
          "the pressed button reads Hide answer")
    check(hidden(list_q1), "other questions stay hidden when one is revealed")
    check(hidden(paged), "the paged question stays hidden when a list question is revealed")

    page.locator(f"{list_q2} .debloat-answer-toggle").click()
    page.wait_for_function(
        "() => !document.querySelector('#list-q2 .evaluated-answer')?.hasAttribute('data-seek-revealed')",
        timeout=5000
    )
    check(hidden(list_q2), "Hide answer hides it again")

    page.locator(f"{paged} .debloat-answer-toggle").click()
    page.wait_for_function(
        "() => document.querySelector('.assessment-question-view > .cell .evaluated-answer')"
        "?.hasAttribute('data-seek-revealed')",
        timeout=5000
    )
    check(shown(paged), "the paged question reveals with its own button")
    check(shown(list_q1),
          "the same question number is revealed in the list view too")
    check(hidden(list_q2), "a different question stays hidden")
    page.close()


def check_start_collapsed(context, popup, page):
    print("\nStart collapsed")

    def unit_open(target, number):
        return target.evaluate(
            f"() => document.querySelector('#unit-{number}').classList.contains('is-open')"
        )

    opened = context.new_page()
    opened.on("pageerror", lambda error: page_errors.append(f"outline: {error}"))
    opened.goto("https://seek.study.iitm.ac.in/courses/outline-start", wait_until="domcontentloaded")
    opened.wait_for_function(
        "() => !document.querySelector('#unit-0').classList.contains('is-open')", timeout=5000
    )
    check(not unit_open(opened, 0), "the default first week starts collapsed")
    check(opened.locator(".child-row.is-selected").count() == 1,
          "the first lesson stays selected")
    opened.locator("#unit-0 .unit-header").click()
    check(unit_open(opened, 0), "the collapsed week can still be opened by hand")
    opened.close()

    resumed = context.new_page()
    resumed.goto("https://seek.study.iitm.ac.in/courses/outline-resume", wait_until="domcontentloaded")
    resumed.wait_for_function(
        "() => document.documentElement.getAttribute('data-seek-start-collapsed') === 'on'", timeout=5000
    )
    resumed.wait_for_timeout(800)
    check(unit_open(resumed, 2), "a course that resumes in a later week keeps that week open")
    check(not unit_open(resumed, 0), "the first week stays closed when resuming")
    resumed.close()

    set_toggle(popup, page, "startCollapsed", False)
    plain = context.new_page()
    plain.goto("https://seek.study.iitm.ac.in/courses/outline-start", wait_until="domcontentloaded")
    plain.wait_for_function(
        "() => document.documentElement.getAttribute('data-seek-start-collapsed') === 'off'", timeout=5000
    )
    plain.wait_for_timeout(800)
    check(unit_open(plain, 0), "with the option off the first week stays open")
    plain.close()
    set_toggle(popup, page, "startCollapsed", True)


def check_popup_groups(context, extension_id, popup):
    print("\nCollapsible cleanup groups")

    def is_open(target, group):
        return target.evaluate(f"() => document.querySelector('details[data-group={group}]').open")

    def count(target, group):
        return target.locator(f"[data-count-for={group}]").inner_text()

    check(is_open(popup, "default") and is_open(popup, "optional"), "both groups start open")
    check(count(popup, "default") == "9 of 9 on", f"default count shows what is on ({count(popup, 'default')})")
    check(count(popup, "optional") == "0 of 5 on", f"optional count shows what is on ({count(popup, 'optional')})")

    popup.locator("details[data-group=default] > summary").click()
    check(not is_open(popup, "default"), "clicking the header collapses the group")
    check(not popup.locator('input[data-setting="unitNav"]').is_visible(), "collapsed options are hidden")
    check(popup.locator('input[data-setting="forum"]').is_visible(), "the other group stays open")
    check(count(popup, "default") == "9 of 9 on", "a collapsed header still shows its count")

    reopened = open_popup(context, extension_id)
    check(not is_open(reopened, "default") and is_open(reopened, "optional"),
          "the open or closed choice is remembered when the popup reopens")
    reopened.locator("details[data-group=default] > summary").click()
    check(reopened.locator('input[data-setting="unitNav"]').is_visible(), "expanding shows the options again")

    reopened.locator('input[data-setting="forum"]').click(force=True)
    reopened.wait_for_function(
        "() => document.querySelector('#status')?.textContent.startsWith('Saved')", timeout=5000
    )
    check(count(reopened, "optional") == "1 of 5 on", "the count updates when an option changes")
    reopened.locator('input[data-setting="forum"]').click(force=True)
    reopened.wait_for_function(
        "() => document.querySelector('#status')?.textContent.startsWith('Saved')", timeout=5000
    )
    check(count(reopened, "optional") == "0 of 5 on", "and goes back down")

    reopened.keyboard.press("Tab")
    reopened.close()
    popup.locator("details[data-group=default] > summary").click()
    check(is_open(popup, "default"), "the group can be reopened")


def get_popup_states(popup):
    return popup.eval_on_selector_all(
        "input[data-setting]",
        """elements => Object.fromEntries(
            elements.map(element => [element.dataset.setting, element.checked])
        )"""
    )


def get_popup_theme(popup):
    return popup.eval_on_selector(
        '[data-theme-option][aria-checked="true"]',
        "element => element.dataset.themeOption"
    )


def open_popup(context, extension_id):
    popup = context.new_page()
    popup.on("pageerror", lambda error: page_errors.append(f"popup: {error}"))
    popup.goto(f"chrome-extension://{extension_id}/popup.html", wait_until="domcontentloaded")
    popup.wait_for_function(
        "() => document.querySelector('#status')?.textContent.includes('Settings loaded')",
        timeout=5000
    )
    return popup


def set_toggle(popup, page, key, enabled):
    input_locator = popup.locator(f'input[data-setting="{key}"]')

    if input_locator.is_checked() != enabled:
        input_locator.click(force=True)

    page.wait_for_function(
        """([name, value]) => document.documentElement.getAttribute(name) === value""",
        arg=[ATTRIBUTES[key], "on" if enabled else "off"],
        timeout=5000
    )

    popup.wait_for_function(
        "() => !document.querySelector('#status')?.textContent.startsWith('Saving')",
        timeout=5000
    )

    status = popup.locator("#status").inner_text()
    check(status.startswith("Saved"), f"{key} toggle saved (status: {status})")


def set_theme(popup, page, theme):
    button = popup.locator(f'[data-theme-option="{theme}"]')
    changed = button.get_attribute("aria-checked") != "true"

    if changed:
        button.click()

    page.wait_for_function(
        "(theme) => document.documentElement.getAttribute('data-seek-theme-setting') === theme",
        arg=theme,
        timeout=5000
    )

    expected_resolved = page.evaluate(
        """(theme) => theme === 'system'
            ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
            : theme""",
        theme
    )

    page.wait_for_function(
        """([theme, resolved]) => {
            const root = document.documentElement;
            return root.getAttribute('data-seek-theme-setting') === theme
                && root.getAttribute('data-seek-theme') === resolved
                && root.getAttribute('data-theme') === (resolved === 'light' ? 'light' : 'dark');
        }""",
        arg=[theme, expected_resolved],
        timeout=5000
    )

    if changed:
        popup.wait_for_function(
            "() => document.querySelector('#status')?.textContent.startsWith('Saved')",
            timeout=5000
        )
        status = popup.locator("#status").inner_text()
        check(status.startswith("Saved"), f"{theme} theme saved (status: {status})")

    check(button.get_attribute("aria-checked") == "true", f"{theme} theme is selected in the popup")
    check_theme(page, theme)


def get_stored_settings(popup):
    result = popup.evaluate(
        "async (key) => await chrome.storage.sync.get(key)",
        STORAGE_KEY
    )
    payload = result.get(STORAGE_KEY)

    if not payload:
        return None

    return payload.get("settings")


def get_extension_id(context):
    for _ in range(50):
        if context.service_workers:
            return context.service_workers[0].url.split("/")[2]
        time.sleep(0.1)

    return None


def main():
    chrome = find_chrome()

    if not chrome:
        print("SKIP: no Chrome for Testing binary found.", file=sys.stderr)
        print("Install one with: npx --yes @puppeteer/browsers install chrome@stable --path /tmp/opencode/browsers",
              file=sys.stderr)
        return 0

    print(f"Using browser: {chrome}")

    with tempfile.TemporaryDirectory(prefix="debloat-seek-") as user_data:
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data,
                headless=True,
                executable_path=chrome,
                args=[
                    f"--disable-extensions-except={ROOT}",
                    f"--load-extension={ROOT}",
                    "--no-first-run",
                    "--no-default-browser-check"
                ]
            )

            try:
                extension_id = get_extension_id(context)
                check(extension_id is not None, "extension service worker loaded")

                if not extension_id:
                    return 1

                for pattern in SEEK_PATTERNS:
                    context.route(pattern, route_handler)

                page = context.new_page()
                page.on("pageerror", lambda error: page_errors.append(f"page: {error}"))
                page.emulate_media(color_scheme="light")
                page.goto("https://seek.study.iitm.ac.in/courses/test", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)

                print("\nInitial defaults")
                check_default_page(page)

                print("\nStock lesson page")
                check_stock_lesson(page)

                print("\nWorkspace redesign")
                check_workspace_redesign(page)

                print("\nSidebar stability")
                page.goto(
                    "https://seek.study.iitm.ac.in/courses/test?tab=outline&id=42",
                    wait_until="domcontentloaded"
                )
                wait_for_root(page, BOOLEAN_SETTINGS)
                check_sidebar_stability(page)

                page.goto("https://seek.study.iitm.ac.in/courses/overview", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)
                check_overview_redesign(page)

                page.goto("https://seek.study.iitm.ac.in/courses/assessment", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)
                check_assessment_redesign(page)

                print("\nShow all questions")
                check_show_all_questions(context, extension_id)

                page.goto("https://seek.study.iitm.ac.in/courses/test", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)

                print("\nAngular-style rerender and in-app navigation")
                page.evaluate(
                    """() => {
                        const selectors = [
                            'nav.unit-nav[aria-label="Previous and next unit"]',
                            'app-sidebar nav.sidebar > .sidebar-header',
                            'app-lesson-view aside.transcript-panel',
                            'nav.actions app-button[data-announcements-trigger]',
                            'nav.actions app-button[label="Forum"]',
                            'nav.actions app-button[label="Calculator"]',
                            'app-title-bar app-lesson-status',
                            'app-canvas app-bar.canvas-bar'
                        ];

                        for (const selector of selectors) {
                            const element = document.querySelector(selector);
                            if (element) {
                                element.replaceWith(element.cloneNode(true));
                            }
                        }

                        history.pushState({}, '', '/courses/rerendered');
                    }"""
                )
                check_default_page(page)

                print("\nPopup defaults and storage")
                popup = open_popup(context, extension_id)
                popup.wait_for_function(
                    """async (key) => {
                        const result = await chrome.storage.sync.get(key);
                        return Boolean(result[key]);
                    }""",
                    arg=STORAGE_KEY,
                    timeout=5000
                )

                check(get_popup_states(popup) == BOOLEAN_SETTINGS, "popup starts with safe boolean defaults")
                check(popup.locator("#summary").inner_text() == "9 on · 6 off",
                      "popup summary reports nine on and six off")
                check(popup.locator("a.source-link").get_attribute("href")
                      == "https://github.com/aloktripathi1/debloat-seek",
                      "popup links to the public source repository")
                check(get_popup_theme(popup) == "system", "popup starts in System theme")
                check(get_stored_settings(popup) == DEFAULT_SETTINGS, "defaults are persisted in chrome.storage.sync")

                check_popup_groups(context, extension_id, popup)

                print("\nTheme modes")
                popup_system_surface = expected_popup_surface(popup)

                set_theme(popup, page, "dark")
                check(theme_surface(page) == expected_theme_surface("dark"),
                      "SEEK uses the soft dark surface")
                check(popup_surface(popup) == popup_system_surface,
                      "extension panel keeps its own system theme")
                check(popup.evaluate("() => document.documentElement.getAttribute('data-theme')") == "system",
                      "extension panel is not recolored by the SEEK theme")

                set_theme(popup, page, "black")
                check(theme_surface(page) == "#000000", "SEEK uses a true black surface")
                check(popup_surface(popup) == popup_system_surface,
                      "extension panel stays unchanged in Black mode")

                set_theme(popup, page, "light")
                check(theme_surface(page) == "#ffffff", "SEEK uses the light surface")
                check(popup_surface(popup) == popup_system_surface,
                      "extension panel stays unchanged in Light mode")

                set_theme(popup, page, "system")
                resolved_system = page.evaluate(
                    "() => matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'"
                )
                check(theme_surface(page) == expected_theme_surface(resolved_system),
                      f"SEEK follows system theme ({resolved_system})")
                check(popup_surface(popup) == popup_system_surface,
                      "extension panel still follows the operating system")

                print("\nOptional toggles are independent")
                set_toggle(popup, page, "transcript", True)
                check_hidden(page, TARGETS["transcript"], True, "transcript panel after enabling")
                check_hidden(page, TARGETS["announcements"], False, "announcements unaffected by transcript")
                check_hidden(page, TARGETS["forum"], False, "forum unaffected by transcript")
                check_hidden(page, TARGETS["unitNav"], True, "unit navigation unaffected by transcript")

                set_toggle(popup, page, "objectives", True)
                check_hidden(page, TARGETS["objectives"], True, "objectives panel after enabling")
                check_hidden(page, TARGETS["objectivesTab"], True, "objectives tab after enabling")
                check_hidden(page, TARGETS["objectivesOnlyBar"], True,
                             "objectives-only tab bar after enabling")
                check_hidden(page, "#decoy-objectives", False, "unrelated objectives panel unaffected")
                check_hidden(page, TARGETS["announcements"], False, "announcements unaffected by objectives")
                check_hidden(page, TARGETS["forum"], False, "forum unaffected by objectives")

                set_toggle(popup, page, "objectives", False)
                check_hidden(page, TARGETS["objectives"], False, "objectives panel restored")
                check_hidden(page, TARGETS["objectivesTab"], False, "objectives tab restored")

                set_toggle(popup, page, "announcements", True)
                check_hidden(page, TARGETS["announcements"], True, "announcements after enabling")
                check_hidden(page, TARGETS["transcript"], True, "transcript remains hidden")
                check_hidden(page, TARGETS["forum"], False, "forum unaffected by announcements")

                print("\nAnnouncements badge fallback")
                page.evaluate(
                    """() => {
                        const host = document.querySelector('nav.actions app-button[data-announcements-trigger]');
                        const button = host.querySelector('button');
                        host.removeAttribute('data-announcements-trigger');
                        host.removeAttribute('label');
                        button.setAttribute('aria-label', 'Announcements, 7');
                    }"""
                )
                check_hidden(page, 'nav.actions app-button:has(button[aria-label^="Announcements"])', True,
                             "announcements badge variant with a changed count")

                print("\nCalculator and lesson status toggles")
                set_toggle(popup, page, "calculator", True)
                check_hidden(page, TARGETS["calculator"], True, "calculator after enabling")
                check_hidden(page, TARGETS["lessonStatus"], True, "lesson status unaffected by calculator")
                check_hidden(page, TARGETS["forum"], False, "forum unaffected by calculator")
                check_hidden(page, "#decoy-calculator", False, "unrelated calculator button")

                set_toggle(popup, page, "lessonStatus", False)
                check_hidden(page, TARGETS["lessonStatus"], False, "lesson status after disabling")
                check_hidden(page, TARGETS["unitNav"], True, "unit navigation unaffected by lesson status")
                check_hidden(page, TARGETS["transcript"], True, "transcript unaffected by lesson status")

                set_toggle(popup, page, "lessonStatus", True)
                check_hidden(page, TARGETS["lessonStatus"], True, "lesson status restored")
                check_hidden(page, "#progress-icon", True, "status dropdown toggle leaves sidebar icons to their own toggle")
                check_hidden(page, TARGETS["calculator"], True, "calculator remains hidden")
                check_hidden(page, "#decoy-lesson-status", False, "unrelated lesson status")
                check_hidden(page, "#decoy-progress-icon", False, "unrelated in-progress icon")

                set_toggle(popup, page, "courseTabs", False)
                check_hidden(page, TARGETS["courseTabs"], False, "Contents | Grades tabs after disabling")
                check_hidden(page, TARGETS["courseTabsDivider"], False, "tab divider after disabling")
                set_toggle(popup, page, "courseTabs", True)
                check_hidden(page, TARGETS["courseTabs"], True, "Contents | Grades tabs restored")
                check_hidden(page, "app-lesson-view app-tab-bar", False, "lesson tab bar unaffected by course tabs")

                set_toggle(popup, page, "statusIcons", False)
                for icon in ("#progress-icon", "#done-icon", "#todo-icon", "#unit-done-icon"):
                    check_hidden(page, icon, False, f"sidebar icon {icon} after disabling")
                check_hidden(page, "#decoy-progress-icon", False, "icon outside the sidebar")
                set_toggle(popup, page, "statusIcons", True)
                for icon in ("#progress-icon", "#done-icon", "#todo-icon", "#unit-done-icon"):
                    check_hidden(page, icon, True, f"sidebar icon {icon} restored")
                check_hidden(page, "#unit-count", False, "week progress count stays visible")

                set_toggle(popup, page, "outlineRail", False)
                check_hidden(page, TARGETS["outlineRail"], False, "icon rail after disabling")
                check_hidden(page, "#decoy-outline-rail", False, "unrelated icon rail stays visible")
                set_toggle(popup, page, "outlineRail", True)
                check_hidden(page, TARGETS["outlineRail"], True, "icon rail restored")

                set_toggle(popup, page, "outlineLine", False)
                check(computed_style(page, TARGETS["outlineLine"], "border-left-color") != "rgba(0, 0, 0, 0)",
                      "the open week line returns after disabling")
                set_toggle(popup, page, "outlineLine", True)
                check(computed_style(page, TARGETS["outlineLine"], "border-left-color") == "rgba(0, 0, 0, 0)",
                      "the open week line is hidden again")

                check_start_collapsed(context, popup, page)

                set_toggle(popup, page, "header", False)
                check_hidden(page, TARGETS["header"], False, "top header bar after disabling")
                check_hidden(page, TARGETS["unitNav"], True, "unit navigation unaffected by header")
                check_hidden(page, "#decoy-app-bar", False, "unrelated app bar")
                set_toggle(popup, page, "header", True)
                check_hidden(page, TARGETS["header"], True, "top header bar restored")

                set_toggle(popup, page, "calculator", False)
                check_hidden(page, TARGETS["calculator"], False, "calculator restored")

                print("\nAssignment answer practice mode")
                page.goto("https://seek.study.iitm.ac.in/courses/assignment", wait_until="domcontentloaded")
                page.wait_for_function(
                    """() => document.documentElement.getAttribute('data-seek-cleaner') === 'active'
                        && document.documentElement.getAttribute('data-seek-answers') === 'off'""",
                    timeout=5000
                )
                check_assignment_review(page, False)
                set_toggle(popup, page, "answers", True)
                check_assignment_review(page, True)

                fresh_assignment = context.new_page()
                fresh_assignment.on("pageerror", lambda error: page_errors.append(f"fresh assignment: {error}"))
                fresh_assignment.emulate_media(color_scheme="light")
                fresh_assignment.goto(
                    "https://seek.study.iitm.ac.in/courses/assignment",
                    wait_until="domcontentloaded"
                )
                fresh_assignment.wait_for_function(
                    """() => document.documentElement.getAttribute('data-seek-cleaner') === 'active'
                        && document.documentElement.getAttribute('data-seek-answers') === 'on'""",
                    timeout=5000
                )
                check_assignment_review(fresh_assignment, True)
                check_answer_reveal(fresh_assignment)
                fresh_assignment.close()
                check_answer_reveal_current_layout(context)

                set_toggle(popup, page, "answers", False)
                check_assignment_review(page, False)
                check(page.locator('.debloat-answer-bar').count() == 0,
                      "Show answer buttons are removed when the option is off")

                page.goto("https://seek.study.iitm.ac.in/courses/test", wait_until="domcontentloaded")
                wait_for_root(page, {
                    **BOOLEAN_SETTINGS,
                    "transcript": True,
                    "announcements": True
                })

                print("\nPersistence after reload")
                set_toggle(popup, page, "calculator", True)
                set_toggle(popup, page, "lessonStatus", False)
                page.reload(wait_until="domcontentloaded")
                wait_for_root(page, {
                    **DEFAULT_SETTINGS,
                    "transcript": True,
                    "announcements": True,
                    "calculator": True,
                    "lessonStatus": False
                })
                check_hidden(page, TARGETS["lessonStatus"], False, "lesson status off persists after reload")
                check_hidden(page, TARGETS["calculator"], True, "calculator persists after reload")
                set_toggle(popup, page, "calculator", False)
                check_hidden(page, TARGETS["calculator"], False, "calculator restored after reload")
                check_hidden(page, TARGETS["transcript"], True, "transcript persists after reload")
                check_hidden(page, TARGETS["announcements"], True, "announcements persists after reload")
                check_hidden(page, TARGETS["forum"], False, "forum still visible after reload")

                set_toggle(popup, page, "forum", True)
                check_hidden(page, TARGETS["forum"], True, "forum after enabling")
                check_hidden(page, TARGETS["transcript"], True, "transcript remains hidden")
                check_hidden(page, TARGETS["announcements"], True, "announcements remains hidden")

                print("\nDisabling optional toggles restores elements")
                set_toggle(popup, page, "transcript", False)
                check_hidden(page, TARGETS["transcript"], False, "transcript restored")
                check_hidden(page, TARGETS["announcements"], True, "announcements still hidden")
                check_hidden(page, TARGETS["forum"], True, "forum still hidden")

                set_toggle(popup, page, "announcements", False)
                check_hidden(page, TARGETS["announcements"], False, "announcements restored")
                check_hidden(page, TARGETS["forum"], True, "forum still hidden")

                set_toggle(popup, page, "forum", False)
                check_hidden(page, TARGETS["forum"], False, "forum restored")

                print("\nDefault toggles are independent")
                set_toggle(popup, page, "unitNav", False)
                check_hidden(page, TARGETS["unitNav"], False, "unit navigation restored")
                check_hidden(page, TARGETS["backToCourse"], True, "Back to course still hidden")

                set_toggle(popup, page, "backToCourse", False)
                set_toggle(popup, page, "header", False)
                set_toggle(popup, page, "courseTabs", False)
                set_toggle(popup, page, "statusIcons", False)
                set_toggle(popup, page, "outlineRail", False)
                set_toggle(popup, page, "outlineLine", False)
                set_toggle(popup, page, "startCollapsed", False)
                check_hidden(page, TARGETS["header"], False, "top header bar restored")
                check_hidden(page, TARGETS["backToCourse"], False, "Back to course restored")
                check_hidden(page, TARGETS["backToCourseDivider"], False, "Back to course divider restored")

                print("\nAll-off persistence and Restore defaults")
                page.reload(wait_until="domcontentloaded")
                all_off = {key: False for key in BOOLEAN_SETTINGS}
                wait_for_root(page, all_off)
                check_hidden(page, TARGETS["unitNav"], False, "unit navigation visible after all-off reload")
                check_hidden(page, TARGETS["backToCourse"], False, "Back to course visible after all-off reload")
                check_hidden(page, TARGETS["calculator"], False, "calculator visible after all-off reload")
                check_hidden(page, TARGETS["lessonStatus"], False, "lesson status visible after all-off reload")
                check_hidden(page, TARGETS["header"], False, "top header bar visible after all-off reload")
                check_theme(page, "system")

                fresh = context.new_page()
                fresh.on("pageerror", lambda error: page_errors.append(f"fresh: {error}"))
                fresh.emulate_media(color_scheme="light")
                fresh.goto("https://seek.study.iitm.ac.in/courses/test", wait_until="domcontentloaded")
                wait_for_root(fresh, all_off)
                check_hidden(fresh, TARGETS["unitNav"], False,
                             "saved settings apply on a newly opened course tab")
                check_hidden(fresh, TARGETS["backToCourse"], False,
                             "saved cleanup settings apply without opening the popup")
                check_theme(fresh, "system")
                fresh.close()

                popup.close()
                popup = open_popup(context, extension_id)
                check(get_popup_states(popup) == all_off,
                      "popup restores the all-off state")

                popup.locator("#restore-defaults").click()
                wait_for_root(page, BOOLEAN_SETTINGS)
                popup.wait_for_function(
                    "() => !document.querySelector('#status')?.textContent.startsWith('Saving')",
                    timeout=5000
                )

                check(get_popup_states(popup) == BOOLEAN_SETTINGS, "Restore defaults resets every toggle")
                check(get_popup_theme(popup) == "system", "Restore defaults resets the theme")
                check(get_stored_settings(popup) == DEFAULT_SETTINGS, "Restore defaults is persisted")
                check_default_page(page)

                print("\nMissing elements and origin coverage")
                page.goto("https://seek.study.iitm.ac.in/courses/empty", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)
                check(page.locator(TARGETS["unitNav"]).count() == 0, "minimal SEEK course page has no target elements")

                page.goto("https://seek.onlinedegree.iitm.ac.in/courses/test", wait_until="domcontentloaded")
                wait_for_root(page, BOOLEAN_SETTINGS)
                check_default_page(page)

                context.route(
                    "https://example.com/**",
                    lambda route: route.fulfill(
                        status=200,
                        content_type="text/html; charset=utf-8",
                        body=MINIMAL
                    )
                )
                other = context.new_page()
                other.goto("https://example.com/", wait_until="domcontentloaded")
                other.wait_for_timeout(400)
                check(other.evaluate("document.documentElement.hasAttribute('data-seek-cleaner')") is False,
                      "content script does not run on non-SEEK origins")

                print("\nRuntime errors")
                check(len(page_errors) == 0, f"no page errors were reported ({page_errors})")

            finally:
                context.close()

    if failures:
        print(f"\n{len(failures)} browser check(s) failed.")
        return 1

    print("\nAll browser checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
