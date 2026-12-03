"""Compatibility import; this module is now `foureditions.alignment.references`."""
import importlib, sys
if __name__ == "__main__":
    import runpy
    runpy.run_module("foureditions.alignment.references", run_name="__main__", alter_sys=True)
else:
    sys.modules[__name__] = importlib.import_module("foureditions.alignment.references")
