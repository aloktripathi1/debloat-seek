#!/usr/bin/env python3
"""Verify Debloat SEEK selectors against the privacy-safe DOM fixture.

Run from the extension directory:
    python3 tests/selector-check.py
"""

from pathlib import Path
import sys

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "seek-fixture.html"
ASSIGNMENT_FIXTURE = ROOT / "tests" / "fixtures" / "assignment-fixture.html"
REVIEW_FIXTURE = ROOT / "tests" / "fixtures" / "assessment-review-fixture.html"
LOCAL_DOM = ROOT / "local" / "seek.html"
REAL_DOM = LOCAL_DOM if LOCAL_DOM.exists() else ROOT / "seek.html"

SELECTORS = {
    "unitNav": 'html[data-seek-unit-nav="on"] nav.unit-nav[aria-label="Previous and next unit"]',
    "backToCourse": (
        'html[data-seek-back-to-course="on"] app-sidebar nav.sidebar > .sidebar-header, '
        'html[data-seek-back-to-course="on"] app-sidebar nav.sidebar > .sidebar-header + .section-divider'
    ),
    "transcript": (
        'html[data-seek-transcript="on"] app-lesson-view aside.transcript-panel.hidden-mobile, '
        'html[data-seek-transcript="on"] app-lesson-view aside.transcript-panel'
    ),
    "objectives": 'html[data-seek-objectives="on"] app-lesson-view .objectives',
    "announcements": (
        'html[data-seek-announcements="on"] app-button[data-announcements-trigger], '
        'html[data-seek-announcements="on"] nav.actions[aria-label="Course actions"] app-button[label="Announcements"], '
        'html[data-seek-announcements="on"] nav.actions[aria-label="Course actions"] app-button:has(button[aria-label^="Announcements"]), '
        'html[data-seek-announcements="on"] nav.actions[aria-label="Course actions"] > button[aria-label^="Announcements"]'
    ),
    "forum": (
        'html[data-seek-forum="on"] nav.actions[aria-label="Course actions"] app-button[label="Forum"], '
        'html[data-seek-forum="on"] nav.actions[aria-label="Course actions"] app-button:has(> button[aria-label="Forum"]), '
        'html[data-seek-forum="on"] nav.actions[aria-label="Course actions"] > button[aria-label="Forum"]'
    ),
    "calculator": (
        'html[data-seek-calculator="on"] nav.actions[aria-label="Course actions"] app-button[label="Calculator"], '
        'html[data-seek-calculator="on"] nav.actions[aria-label="Course actions"] app-button:has(> button[aria-label="Calculator"]), '
        'html[data-seek-calculator="on"] nav.actions[aria-label="Course actions"] > button[aria-label="Calculator"]'
    ),
    "header": 'html[data-seek-top-bar="on"] app-canvas app-bar.canvas-bar',
    "courseTabs": (
        'html[data-seek-course-tabs="on"] app-bar.canvas-bar nav.actions[aria-label="Course actions"] > app-tab-bar, '
        'html[data-seek-course-tabs="on"] app-bar.canvas-bar nav.actions[aria-label="Course actions"] '
        '> app-tab-bar + span.vertical-divider-solid-light-thin'
    ),
    "lessonStatus": 'html[data-seek-lesson-status="on"] app-title-bar app-lesson-status',
    "outlineRail": 'html[data-seek-outline-rail="on"] app-sidebar .outline-rail',
    "outlineLine": 'html[data-seek-outline-line="on"] app-sidebar .unit-container.is-open',
    "statusIcons": (
        'html[data-seek-status-icons="on"] app-sidebar .child-row app-icon.status-icon, '
        'html[data-seek-status-icons="on"] app-sidebar .unit-header app-icon.unit-done'
    ),
}

ATTRIBUTES = {
    "unitNav": "data-seek-unit-nav",
    "backToCourse": "data-seek-back-to-course",
    "header": "data-seek-top-bar",
    "courseTabs": "data-seek-course-tabs",
    "transcript": "data-seek-transcript",
    "objectives": "data-seek-objectives",
    "answers": "data-seek-answers",
    "announcements": "data-seek-announcements",
    "forum": "data-seek-forum",
    "calculator": "data-seek-calculator",
    "lessonStatus": "data-seek-lesson-status",
    "statusIcons": "data-seek-status-icons",
    "outlineRail": "data-seek-outline-rail",
    "outlineLine": "data-seek-outline-line",
}

ASSIGNMENT_SELECTORS = {
    "header": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer > .header',
        2
    ),
    "revealBadges": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .reveal-badge',
        3
    ),
    "choices": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice.is-correct, '
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice.is-expected, '
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice.is-wrong, '
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice.is-selected',
        3
    ),
    "radioDots": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice .radio-dot',
        2
    ),
    "checkboxIcons": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer '
        '.choice .checkbox.is-checked svg',
        1
    ),
    "shortAnswer": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer '
        '.short-answer .answer-label, '
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer '
        '.short-answer .show-submission',
        2
    ),
    "feedback": (
        'html[data-seek-answers="on"] app-assessment-question-view .evaluated-answer .choice-feedback',
        2
    ),
    "chipBadges": (
        'html[data-seek-answers="on"] app-assessment-question-view .chip.correct .badge, '
        'html[data-seek-answers="on"] app-assessment-question-view .chip.incorrect .badge, '
        'html[data-seek-answers="on"] app-assessment-question-view .chip.partial .badge, '
        'html[data-seek-answers="on"] app-assessment-question-view .chip.eval-unanswered .badge',
        4
    ),
    "cellBorders": (
        'html[data-seek-answers="on"] app-assessment-question-view .cell.has-success, '
        'html[data-seek-answers="on"] app-assessment-question-view .cell.has-error, '
        'html[data-seek-answers="on"] app-assessment-question-view .cell.has-warning',
        2
    ),
    "linearHeader": (
        'html[data-seek-answers="on"] app-assessment-question-view '
        'app-assessment-linear-view .linear-view .evaluated-answer .eval-header',
        2
    ),
    "linearText": (
        'html[data-seek-answers="on"] app-assessment-question-view '
        'app-assessment-linear-view .linear-view .evaluated-answer .eval-text',
        2
    ),
    "linearFeedback": (
        'html[data-seek-answers="on"] app-assessment-question-view '
        'app-assessment-linear-view .linear-view .feedback',
        1
    ),
    "evaluatedBorders": (
        'html[data-seek-answers="on"] app-assessment-question-view '
        '.evaluated-answer.correct, '
        'html[data-seek-answers="on"] app-assessment-question-view '
        '.evaluated-answer.incorrect',
        4
    )
}

failures = []


def check(condition, message):
    if condition:
        print(f"  PASS  {message}")
    else:
        print(f"  FAIL  {message}")
        failures.append(message)


def load_fixture():
    return BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "html.parser")


ALL_ON = {key: True for key in ATTRIBUTES if key != "answers"}


def set_states(soup, **states):
    for key, attribute in ATTRIBUTES.items():
        soup.html[attribute] = "on" if states.get(key, False) else "off"


def test_off_states(soup):
    print("\nOff states")
    set_states(soup)
    for key, selector in SELECTORS.items():
        check(len(soup.select(selector)) == 0, f"{key} selector matches nothing when off")


def test_on_states(soup):
    print("\nOn states and target identity")
    set_states(soup, **ALL_ON)

    unit_navs = soup.select(SELECTORS["unitNav"])
    check(len(unit_navs) == 1, "unitNav matches exactly one navigation")
    check(unit_navs[0].get("aria-label") == "Previous and next unit",
          "unitNav target has the expected accessible label")

    back_tiles = soup.select(SELECTORS["backToCourse"])
    check(len(back_tiles) == 2, "backToCourse matches only the sidebar header and its divider")
    check(all(element.find_parent("nav", class_="sidebar") is not None for element in back_tiles),
          "backToCourse is scoped inside the course navigation sidebar")
    check(all("decoy" not in (element.get("id") or "") for element in back_tiles),
          "backToCourse selector does not match unrelated back tiles or dividers")
    check(soup.select_one("#footer-divider") not in back_tiles,
          "backToCourse leaves the divider above the sidebar footer alone")
    check(soup.select_one("nav.sidebar .sidebar-content") not in back_tiles,
          "backToCourse leaves the contents list visible")

    transcripts = soup.select(SELECTORS["transcript"])
    check(len(transcripts) == 1, "transcript matches exactly one panel")
    check(transcripts[0].find_parent("app-lesson-view") is not None,
          "transcript is scoped inside app-lesson-view")
    check(soup.select_one("#decoy-transcript") not in transcripts,
          "transcript selector does not match an unrelated transcript panel")

    objectives = soup.select(SELECTORS["objectives"])
    check(len(objectives) == 1, "objectives matches exactly one panel")
    check(objectives[0].find_parent("app-lesson-view") is not None,
          "objectives panel is scoped inside app-lesson-view")
    check(soup.select_one("#decoy-objectives") not in objectives,
          "objectives selector does not match an unrelated objectives panel")

    announcements = soup.select(SELECTORS["announcements"])
    check(len(announcements) == 1, "announcements matches exactly one trigger")
    check(announcements[0].get("data-announcements-trigger") is not None,
          "announcements target has data-announcements-trigger")
    close_button = soup.select_one('button[aria-label="Close announcements"]')
    check(close_button not in announcements,
          "announcements selector does not match the panel close button")
    check(soup.select_one("#decoy-announcements") not in announcements,
          "announcements selector does not match an unrelated button")

    forums = soup.select(SELECTORS["forum"])
    check(len(forums) == 1, "forum matches exactly one trigger")
    check(forums[0].get("label") == "Forum", "forum target is the Forum component")
    check(soup.select_one("#decoy-forum") not in forums,
          "forum selector does not match an unrelated Forum button")

    calculators = soup.select(SELECTORS["calculator"])
    check(len(calculators) == 1, "calculator matches exactly one trigger")
    check(calculators[0].get("label") == "Calculator",
          "calculator target is the Calculator component")
    check(soup.select_one("#decoy-calculator") not in calculators,
          "calculator selector does not match an unrelated Calculator button")

    headers = soup.select(SELECTORS["header"])
    check(len(headers) == 1, "header matches exactly one top bar")
    check(headers[0].find_parent("app-canvas") is not None,
          "header is scoped inside the course canvas")
    check(soup.select_one("#decoy-app-bar") not in headers,
          "header selector does not match an unrelated app bar")

    tabs = soup.select(SELECTORS["courseTabs"])
    check(len(tabs) == 2, "courseTabs matches the Contents/Grades tab bar and the divider after it")
    check(soup.select_one("#course-tabs") in tabs and soup.select_one("#course-tabs-divider") in tabs,
          "courseTabs target is the course-actions tab bar")
    check(soup.select_one("app-lesson-view app-tab-bar") not in tabs,
          "courseTabs selector does not match the lesson tab bars")
    check(soup.select_one("nav.actions .profile") not in tabs and soup.select_one("nav.actions .divider.in-actions") not in tabs,
          "courseTabs leaves the other course actions alone")

    statuses = soup.select(SELECTORS["lessonStatus"])
    check(len(statuses) == 1, "lessonStatus matches exactly one dropdown")
    check(statuses[0].find_parent("app-title-bar") is not None,
          "lessonStatus is scoped inside the title bar")
    check(soup.select_one("#decoy-lesson-status") not in statuses,
          "lessonStatus selector does not match an unrelated status element")

    rails = soup.select(SELECTORS["outlineRail"])
    check(len(rails) == 1 and rails[0].get("id") == "outline-rail",
          "outlineRail matches the collapsed-sidebar icon rail")
    check(rails[0].find_parent("app-sidebar") is not None,
          "outlineRail is scoped inside the sidebar")
    check(soup.select_one("#decoy-outline-rail") not in rails,
          "outlineRail selector does not match an unrelated rail")

    lines = soup.select(SELECTORS["outlineLine"])
    check(len(lines) == 1 and lines[0].get("id") == "open-unit",
          "outlineLine matches only the open unit in the sidebar")
    check(soup.select_one("#decoy-open-unit") not in lines,
          "outlineLine selector does not match an open unit outside the sidebar")

    icons = soup.select(SELECTORS["statusIcons"])
    check(len(icons) == 4, "statusIcons matches the three lesson icons and the completed-week check")
    check(all(soup.select_one(i) in icons for i in ("#progress-icon", "#done-icon", "#todo-icon", "#unit-done-icon")),
          "statusIcons hides not started, in progress, completed, and completed-week icons")
    check(soup.select_one("#unit-count") not in icons,
          "statusIcons keeps the week progress count")
    check(soup.select_one("#decoy-progress-icon") not in icons
          and soup.select_one("#decoy-unit-done") not in icons,
          "statusIcons selector does not match icons outside the sidebar")


def test_badge_variant():
    print("\nAnnouncements badge variants")
    soup = load_fixture()
    set_states(soup, announcements=True)
    trigger = soup.select_one("nav.actions[aria-label='Course actions'] app-button[data-announcements-trigger]")
    trigger.button["aria-label"] = "Announcements, 1"
    del trigger["data-announcements-trigger"]
    del trigger["label"]

    check(len(soup.select(SELECTORS["announcements"])) == 1,
          "badge label 'Announcements, 1' still matches without the data attribute")

    trigger.button["aria-label"] = "Announcements, 42"
    check(len(soup.select(SELECTORS["announcements"])) == 1,
          "badge label with a different count still matches")

    trigger.button["aria-label"] = "Announcements"
    check(len(soup.select(SELECTORS["announcements"])) == 1,
          "label without a badge still matches")

    trigger.decompose()
    check(len(soup.select(SELECTORS["announcements"])) == 0,
          "missing announcements trigger is handled gracefully")


def test_assignment_answers():
    print("\nAssignment answer practice mode")
    soup = BeautifulSoup(ASSIGNMENT_FIXTURE.read_text(encoding="utf-8"), "html.parser")
    set_states(soup, answers=True)

    for key, (selector, expected) in ASSIGNMENT_SELECTORS.items():
        check(len(soup.select(selector)) == expected,
              f"assignment {key} matches {expected} element(s) when enabled")

    instructions = soup.select_one("app-assessment-question-view .chip.instructions")
    check(instructions is not None, "instructions chip is present in the review fixture")
    check(instructions not in soup.select(ASSIGNMENT_SELECTORS["chipBadges"][0]),
          "correctness badge selector does not match the instructions chip")

    set_states(soup)
    for key, (selector, _) in ASSIGNMENT_SELECTORS.items():
        check(len(soup.select(selector)) == 0,
              f"assignment {key} selector matches nothing when disabled")

    lesson = load_fixture()
    set_states(lesson, answers=True)
    for key, (selector, _) in ASSIGNMENT_SELECTORS.items():
        check(len(lesson.select(selector)) == 0,
              f"assignment {key} selector does not match lesson markup")


def test_assessment_review():
    print("\nAssessment review (current layout)")
    soup = BeautifulSoup(REVIEW_FIXTURE.read_text(encoding="utf-8"), "html.parser")
    prefix = 'html[data-seek-answers="on"] app-assessment-question-view '
    soup.html["data-seek-answers"] = "on"

    hidden = ".evaluated-answer:not([data-seek-revealed])"
    verdicts = soup.select(prefix + hidden + " .eval-header")
    check(len(verdicts) == 3 and all("decoy" not in (v.get("id") or "") for v in verdicts),
          "answers hides the verdict and score header in the paged and list views")

    badges = soup.select(prefix + hidden + " .reveal-badge")
    check(len(badges) == 4, "answers hides the Wrong, Expected, and Correct badges")

    marks = soup.select(prefix + hidden + " .choice .choice-mark")
    check(len(marks) == 3 and soup.select_one("#mark") in marks,
          "answers hides the submitted-choice markers")

    chip_numbers = soup.select(prefix + ".chip.correct .chip-number, " + prefix + ".chip.incorrect .chip-number")
    check(len(chip_numbers) == 2, "answers neutralises the green and red chip numbers")
    check(len(soup.select(prefix + ".chip.correct.is-current")) == 1,
          "answers neutralises the current chip outline")
    check(len(soup.select(prefix + ".chip.correct .badge, " + prefix + ".chip.incorrect .badge")) == 2,
          "answers hides the chip check and cross badges")

    check(soup.select_one("#plain-choice") not in soup.select(prefix + hidden + " .choice.is-wrong, "
          + prefix + hidden + " .choice.is-expected"),
          "answers leaves unmarked options alone")

    # Revealing a question with its Show answer button lifts every hiding rule.
    for evaluated in soup.select(".evaluated-answer"):
        evaluated["data-seek-revealed"] = ""
    check(len(soup.select(prefix + hidden + " .eval-header")) == 0
          and len(soup.select(prefix + hidden + " .reveal-badge")) == 0
          and len(soup.select(prefix + hidden + " .choice .choice-mark")) == 0,
          "a revealed question is no longer matched by the hiding rules")
    for evaluated in soup.select(".evaluated-answer"):
        del evaluated["data-seek-revealed"]

    check(soup.select_one("#decoy-chip .chip-number") not in chip_numbers
          and soup.select_one("#decoy-choice-mark") not in marks,
          "answers selectors do not match markup outside the question view")


def test_missing_elements():
    print("\nMissing elements")
    soup = BeautifulSoup("<html><body><h1>SEEK</h1></body></html>", "html.parser")
    set_states(soup, **ALL_ON)
    for key, selector in SELECTORS.items():
        check(len(soup.select(selector)) == 0, f"{key} selector is safe on a page without targets")


def test_real_dom():
    if not REAL_DOM.exists():
        print("\nReal DOM: skipped (local/seek.html not found)")
        return

    print("\nReal DOM evidence")
    soup = BeautifulSoup(REAL_DOM.read_text(encoding="utf-8"), "html.parser")
    set_states(soup, **ALL_ON)

    # The saved capture predates SEEK's interface update, so only
    # the controls that kept their markup are expected to match it.
    expected = {
        "unitNav": 1,
        "transcript": 1,
        "objectives": 1,
        "announcements": 1,
        "forum": 1,
        "calculator": 1
    }

    for key, count in expected.items():
        check(len(soup.select(SELECTORS[key])) == count,
              f"real DOM: {key} matches {count} element(s)")


def main():
    if not FIXTURE.exists():
        print(f"Fixture not found: {FIXTURE}", file=sys.stderr)
        return 1

    soup = load_fixture()
    test_off_states(soup)
    test_on_states(soup)
    test_badge_variant()
    test_assignment_answers()
    test_assessment_review()
    test_missing_elements()
    test_real_dom()

    if failures:
        print(f"\n{len(failures)} check(s) failed.")
        return 1

    print("\nAll selector checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
