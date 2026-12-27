"""The scene language: a small, checked subset of Python that describes a scene.

A script is a list of calls such as ``ripples(on="beats")`` or
``flash(at=drop)``. It never runs as Python: it is parsed, checked against a
whitelist, and walked by our own interpreter, which turns it into a
SceneSpec (plain data) for the renderer.
"""
