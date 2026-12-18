"""Assembles the graph: one node (activate_role), one conditional-edge router
that fans out to every currently-activatable role via Send and loops back to
itself, terminating only when nothing is activatable. No checkpointer — the
run directory's files are the durable state (see plan doc, Part A)."""
from langgraph.graph import END, START, StateGraph

from nodes import activate_role
from router import route
from state import SwarmState


def build_graph():
    g = StateGraph(SwarmState)
    g.add_node("activate_role", activate_role)
    g.add_conditional_edges(START, route)
    g.add_conditional_edges("activate_role", route)
    return g.compile()
