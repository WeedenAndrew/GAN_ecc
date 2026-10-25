"""The warnings drill's "our code": one planted call per deprecation category."""
import warnings

import fakedep


class CryptographyDeprecationWarning(UserWarning):
    """Same shape as cryptography's own: a UserWarning subclass, not a DeprecationWarning."""


class PytestRemovedIn99Warning(UserWarning):
    """Same naming as pytest's PytestRemovedInXWarning."""


def plant_deprecation():
    warnings.warn("PLANT-1 old_api() is deprecated", DeprecationWarning, stacklevel=1)


def plant_pending():
    warnings.warn("PLANT-2 slated for deprecation", PendingDeprecationWarning, stacklevel=1)


def plant_future():
    warnings.warn("PLANT-3 the default will change", FutureWarning, stacklevel=1)


def plant_userwarning_subclass():
    warnings.warn("PLANT-4 a UserWarning subclass named for deprecation", CryptographyDeprecationWarning, stacklevel=1)


def plant_removed_in():
    warnings.warn("PLANT-5 removed in a future major", PytestRemovedIn99Warning, stacklevel=1)


def plant_dependency():
    fakedep.old()


def plant_from_import_machinery():
    # Python raises some deprecations from its import machinery, with no file
    # of its own (protobuf's "Type google._upb._message.X ..." on 3.13). The
    # owner must come from the module the message names, never "ours".
    warnings.warn_explicit("PLANT-7 Type fakedep.inner.Thing uses a deprecated metaclass", DeprecationWarning,
                           "<frozen importlib._bootstrap>", 488)


def plant_not_a_deprecation():
    warnings.warn("PLANT-X an ordinary UserWarning: must not be recorded", UserWarning, stacklevel=1)
