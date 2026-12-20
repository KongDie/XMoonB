"""XMoonB 3.0. Native plug-in ABI 2."""
from .host import Host
from .objects import (ObjectStore, Node, ObjectError, Rejected, public_field, public_method,
                      VOID, BOOL, INT, NUMBER, TEXT, VEC3)
__version__ = "3.0.0"
from .app import Application
