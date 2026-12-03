"""Compatibility import; this module is now `foureditions.verification.visual_criterion`."""
import importlib, sys
if __name__ == "__main__":
    import runpy
    runpy.run_module("foureditions.verification.visual_criterion", run_name="__main__", alter_sys=True)
else:
    sys.modules[__name__] = importlib.import_module("foureditions.verification.visual_criterion")
