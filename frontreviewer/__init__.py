"""Principle-driven interface inference, independent of UI framework and product."""
from .core import derive, synthesize, verify, load_model, ModelError

__version__ = "1.0.0rc1"
__all__ = ["derive", "synthesize", "verify", "load_model", "ModelError"]
from .reasoning import infer, audit, Rule, compose_rules
__all__ += ["infer", "audit", "Rule", "compose_rules"]

from .reference import compare_reference
__all__ += ["compare_reference"]
from .reference import compare_topology, compare_spatial_relationships
__all__ += ["compare_topology", "compare_spatial_relationships"]

from .value_validation import validate_context_values, collection_sum
__all__ += ["validate_context_values", "collection_sum"]

from .reference import compare_action_affordances
__all__ += ["compare_action_affordances"]
from .principia_adapter import review_packet, propose_review_principle, preview_review_principle
__all__ += ["review_packet", "propose_review_principle", "preview_review_principle"]

from .html_extractor import extract_html
__all__ += ["extract_html"]

from .task_semantics import make_task_semantic_task, extract_task_semantics
__all__ += ["make_task_semantic_task", "extract_task_semantics"]

from .functional_closure import derive_functional_closure
__all__ += ["derive_functional_closure"]

from .counterexample_discovery import discover_counterexamples
from .counterexample_design_projection import make_design_projection_task, review_design_projection
__all__ += ["discover_counterexamples", "make_design_projection_task", "review_design_projection"]

from .applicability import make_applicability_task, decide_applicability
__all__ += ["make_applicability_task", "decide_applicability"]

from .evidence_resolution import read_project_corpus, resolve_evidence
__all__ += ["read_project_corpus", "resolve_evidence"]

from .autonomous_refinement import prepare_refinement, next_refinement_request, submit_refinement, run_refinement, refinement_result
from .refinement_suite import make_refinement_suite
__all__ += ["prepare_refinement", "next_refinement_request", "submit_refinement", "run_refinement", "refinement_result", "make_refinement_suite"]

from .sparse_goal import make_sparse_goal_task, resolve_sparse_goals
from .role_acceptance import make_role_suite, make_role_binding_task, evaluate_role_suite
from .qualification import qualification_report
__all__ += ["make_sparse_goal_task", "resolve_sparse_goals", "make_role_suite", "make_role_binding_task", "evaluate_role_suite", "qualification_report"]

from .browser_qualification import browser_doctor, browser_scope_report, recheck_browser
__all__ += ["browser_doctor", "browser_scope_report", "recheck_browser"]
