"""ChromaCraft native Krita Python plugin."""

__version__ = "1.0.0"

_instance = None


def register():
    global _instance
    try:
        from krita import Krita
    except ImportError:
        return None
    if _instance is None:
        from .chromacraft_extension import ChromaCraftExtension

        app = Krita.instance()
        _instance = ChromaCraftExtension(app)
        app.addExtension(_instance)
    return _instance


def unregister():
    global _instance
    if _instance is not None:
        try:
            _instance.stop()
        except Exception:
            pass
        _instance = None


_instance = register()
