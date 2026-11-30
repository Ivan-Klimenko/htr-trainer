"""The catalogue's one refusal (spec catalogue): a build that cannot be explained stops and names what."""


class BuildStopped(Exception):
    pass
