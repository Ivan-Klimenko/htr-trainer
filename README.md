# ghtr — Georgian handwriting recognition (new project, being built)

What "done" means is in [GOAL.md](GOAL.md), the owner-approved definition. Nothing else defines it.
State today: an empty repository with its first two tests. There is no package code yet; the requirements list comes first.

Set up a fresh copy:

    uv sync                                   # creates .venv with the test tools
    git config core.hooksPath .githooks       # the tests run before every commit
    uv run pytest -q                          # every test, no server data needed

## Setting up a machine

    uv sync                              # the package and its pinned libraries (uv.lock)
    uv run playwright install chromium   # the headless browser the render tests run the desk page in (see SOURCES.md)

The render tests fail, never skip, when the browser is missing.

