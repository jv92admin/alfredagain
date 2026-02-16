"""
Alfred FPL -- Fantasy Premier League domain for Alfred.

Importing this package registers the FPL domain with Alfred's core.
"""

from alfred.domain import register_domain


def _register():
    """Register FPL_DOMAIN with core. Called at import time."""
    from alfred_fpl.domain import FPL_DOMAIN
    register_domain(FPL_DOMAIN)


_register()
