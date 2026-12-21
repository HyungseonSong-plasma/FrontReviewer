"""Principle-driven interface inference, independent of UI framework and product."""
from .core import derive, synthesize, verify, load_model, ModelError

__version__ = "0.6.0"
__all__ = ["derive", "synthesize", "verify", "load_model", "ModelError"]
from .reasoning import infer, audit, Rule, compose_rules
__all__ += ["infer", "audit", "Rule", "compose_rules"]

from .reference import compare_reference
__all__ += ["compare_reference"]
