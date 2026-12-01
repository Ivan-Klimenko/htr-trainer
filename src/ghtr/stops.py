"""The catalogue's one refusal (spec catalogue): a build that cannot be explained stops and names what."""


class BuildStopped(Exception):
    pass


class CatalogueError(BuildStopped):
    """A catalogue input names something the build does not hold (for example an old-test line a layout lacks)."""
