"""The brain: one LangGraph graph, wrapped by LiveKit's LangChain adapter.

Shape, deliberately small:

    START -> retrieve -> respond -+-> tools -> respond
                                   `-> END

`retrieve` pulls what memory has for this question (pgvector or Zep), `respond` is one
model call with the follow-up tool bound, `tools` executes it and loops back so the
reply can be spoken with the result in hand.

Where a supervisor would go: between START and `retrieve`, routing to a `secretary`
node and a `pm` node (the two souls the hand-rolled loop routes with `personas.Router`).
It is not built here: the brief asks for the transport and the memory, not multi-agent.
"""
from __future__ import annotations

import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

SYSTEM = (
    "You are Red Water, a meeting assistant on a device in a room. You answer only when "
    "called by name. Be brief: one or two sentences, spoken aloud. You can propose a "
    "follow-up task with the create_followup tool; it is proposed, never written, until "
    "the person approves it. If you are asked about something said earlier in this "
    "conversation, use the recalled context; if it is not there, say you do not have it "
    "rather than guessing."
)


class GraphState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    recalled: list[str]


def build(llm, memory, tools, tracer, session_id: str, on_first_token=None):
    """Compile the graph. `llm` is any LangChain chat model with `bind_tools`."""
    model = llm.bind_tools(tools) if tools else llm
    tool_map = {t.name: t for t in tools}

    async def retrieve(state: GraphState) -> dict:
        last_human = next(
            (m for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), None
        )
        if last_human is None or memory is None:
            return {"recalled": []}
        query = str(last_human.content)
        with tracer.span("memory.retrieve", backend=getattr(memory, "name", "?")):
            hits = await memory.retrieve(session_id, query, k=4)
        tracer.event("memory.recall", query=query,
                     hits=[h.as_dict() for h in hits])
        return {"recalled": [f"{h.role}: {h.content}" for h in hits if h.content]}

    async def respond(state: GraphState) -> dict:
        msgs: list[AnyMessage] = [SystemMessage(content=SYSTEM)]
        if state.get("recalled"):
            msgs.append(SystemMessage(
                content="Recalled from earlier in this conversation:\n"
                        + "\n".join(f"- {r}" for r in state["recalled"])))
        msgs += state["messages"]
        t0 = time.perf_counter()
        first_at = None
        acc = None
        # streamed, not awaited whole: this is what gives the framework a first token
        # to speak while the rest of the sentence is still being made
        with tracer.span("graph.respond"):
            async for chunk in model.astream(msgs):
                if first_at is None:
                    first_at = time.perf_counter()
                acc = chunk if acc is None else acc + chunk
        total_ms = (time.perf_counter() - t0) * 1000
        ttft_ms = (first_at - t0) * 1000 if first_at is not None else None
        tracer.event("llm.done", t_epoch=time.time() * 1000,
                     ttft_ms=round(ttft_ms, 2) if ttft_ms is not None else None,
                     total_ms=round(total_ms, 2),
                     tool_calls=len(getattr(acc, "tool_calls", []) or []))
        reply = AIMessage(
            content=(acc.content if acc is not None else "") or "",
            tool_calls=(getattr(acc, "tool_calls", []) or []) if acc is not None else [],
        )
        if on_first_token is not None:
            on_first_token(ttft_ms, total_ms)
        return {"messages": [reply]}

    async def call_tools(state: GraphState) -> dict:
        last = state["messages"][-1]
        out: list[AnyMessage] = []
        for call in getattr(last, "tool_calls", []) or []:
            tool = tool_map.get(call["name"])
            if tool is None:
                out.append(ToolMessage(content=f"unknown tool {call['name']}",
                                       tool_call_id=call["id"]))
                continue
            with tracer.span("graph.tool", tool=call["name"], args=call.get("args")):
                result = await tool.ainvoke(call.get("args") or {})
            tracer.event("tool.result", tool=call["name"], result=str(result)[:400])
            out.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
        return {"messages": out}

    def route(state: GraphState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
            return "tools"
        return END

    g = StateGraph(GraphState)
    g.add_node("retrieve", retrieve)
    g.add_node("respond", respond)
    g.add_node("tools", call_tools)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "respond")
    g.add_conditional_edges("respond", route, {"tools": "tools", END: END})
    g.add_edge("tools", "respond")
    return g.compile()


def build_llm():
    """Groq through its OpenAI-compatible endpoint: the same model the loop uses."""
    import os

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.environ.get("REDWATER_LLM_MODEL", "openai/gpt-oss-120b"),
        base_url="https://api.groq.com/openai/v1",
        api_key=os.environ.get("GROQ_API_KEY"),
        temperature=0.2,
        max_tokens=200,
        streaming=True,
    )
