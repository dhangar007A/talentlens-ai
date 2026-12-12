---
name: add-graph-node
description: Adds or modifies a LangGraph node, router or state field in the Talent Market Scout Agent consistently across state, builder, routing, tests and docs. Use when creating a new node, changing edges or routing, adding a state field, or adding an interrupt (human-in-the-loop pause).
---

# Add or change a graph node

Copy this checklist and tick it as you go:

```
- [ ] 1. Design: classify node (LLM | interrupt | deterministic | Send worker)
- [ ] 2. Schemas: Pydantic models for anything the node reads/writes
- [ ] 3. State: new fields + reducers in state.py
- [ ] 4. Node: src/scout/graph/nodes/<name>.py
- [ ] 5. Routing: router function in routing.py (if the node branches)
- [ ] 6. Builder: add_node / add_edge / add_conditional_edges in builder.py
- [ ] 7. Tests: node unit test + router table test + graph path test
- [ ] 8. Docs: ARCHITECTURE.md (§2 diagram, §3 state, §4 nodes, §5 routers) + DECISIONS.md if non-obvious
```

## 1. Design
Decide the single kind of the node. If it would both call the LLM and interrupt, split it into two nodes
(LLM node prepares data in state; interrupt node only displays it). See DECISIONS D4.

## 3. State
- New field -> add to `ScoutState` with the right reducer:
  - overwrite (default) for single values
  - `operator.add` for lists appended by parallel/looping nodes
  - custom reducer for dedupe/merge semantics
- Add a row to `docs/ARCHITECTURE.md` §3 (field, type, reducer, writer, why).

## 4. Node template
```python
def my_node(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    """One sentence: what this node decides or produces."""
    try:
        result = ...  # single responsibility
    except SomeExpectedError as e:
        return {"warnings": [f"my_node: {e}"]}  # never crash the run
    return {"field": result}  # only changed keys
```
Interrupt node: no I/O or LLM before `interrupt()`; validate the resume value with Pydantic.

## 5-6. Routing and builder
Routers are pure, return `Literal[...]` names (or `list[Send]`), and use loop-bound constants from `config.py`.
All edges live in `build_graph()`. After editing, print the graph to confirm the edges:
```powershell
uv run python -c "from scout.graph.builder import build_graph; print(build_graph().get_graph().draw_mermaid())"
```

## 7. Tests
- Node: call with a minimal state dict + fake context; assert returned keys.
- Router: parametrised table of (state -> expected route), including boundary values (rounds == max).
- Path: compile with `InMemorySaver`, fake LLM + fixture Adzuna, assert the node sequence via `stream_mode="updates"`.

Run `uv run pytest -q` and `uv run ruff check .` before finishing.
