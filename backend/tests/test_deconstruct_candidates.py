"""Examples are found from chapter text without any model request."""

from app.deconstruct_candidates import find_candidates, selection_on_page


def test_finds_code_shell_and_worked_examples_in_reading_order():
    pages = [
        {
            "page": 2,
            "markdown": (
                "Intro\n```python\nprint(1 + 2)\n```\n"
                ">>> print(3)\n3\n\nExample 2: Add two values\nThe result is 3.\n"
            ),
        },
        {"page": 3, "markdown": "Example 3: Excluded", "included": False},
    ]
    found = find_candidates(pages, {2})
    assert [(item["kind"], item["page"]) for item in found] == [("code", 2), ("shell", 2), ("worked", 2)]
    assert all("Excluded" not in item["text"] for item in found)


def test_numbered_worked_lines_and_no_candidates():
    pages = [{"page": 1, "markdown": "1. Substitute x = 2 into f(x)\n2. Add 2 + 3 = 5"}]
    assert [item["kind"] for item in find_candidates(pages, {1})] == ["worked", "worked"]
    assert find_candidates([{"page": 1, "markdown": "1. Introduction\n2. Scope"}], {1}) == []
    assert find_candidates([{"page": 1, "markdown": "Plain explanation only."}], {1}) == []


def test_selection_must_match_the_included_page_text():
    markdown = "```python\nprint('Hello')\n```"
    assert selection_on_page("print('Hello')", markdown)
    assert not selection_on_page("A different example", markdown)
    assert not selection_on_page("print(1 ** 2)", "```python\nprint(1 * 2)\n```")
    assert selection_on_page("An important result", "**An important result**")
