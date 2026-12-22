"""Explicit FrontReviewer-facing entry points for the shared engine."""
from principia import evaluate_packet, propose_review, validate_hypothesis, preview_packet
from .reasoning import RULES

def review_packet(packet, root, rules=RULES):
    return evaluate_packet(packet,rules,root,rule_order="declared")

def propose_review_principle(review,references,root,cases,*,rules=RULES):
    candidate=propose_review(review,references,root)
    receipt=validate_hypothesis(candidate,rules,cases,rule_order="declared")
    return candidate,receipt

def preview_review_principle(packet,candidate,receipt,context,root,*,rules=RULES):
    return preview_packet(packet,candidate,receipt,rules,context,root,rule_order="declared")
