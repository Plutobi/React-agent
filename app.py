import streamlit as st
import anthropic
import requests
import math
import re
import json
from datetime import datetime

# ── Page config ───────────────────────────────────────────────
st.set_page_config(
    page_title="ReAct Agent",
    page_icon="🧠",
    layout="centered"
)

st.markdown("""
<style>
    .block-container { padding-top: 2rem; max-width: 820px; }

    .thought-box {
        background: #F5F3FF;
        border-left: 4px solid #7C3AED;
        border-radius: 0 8px 8px 0;
        padding: 0.8rem 1rem;
        margin: 0.5rem 0;
        font-size: 0.9rem;
    }
    .action-box {
        background: #EFF6FF;
        border-left: 4px solid #2563EB;
        border-radius: 0 8px 8px 0;
        padding: 0.8rem 1rem;
        margin: 0.5rem 0;
        font-size: 0.9rem;
        font-family: monospace;
    }
    .observation-box {
        background: #F0FDF4;
        border-left: 4px solid #16A34A;
        border-radius: 0 8px 8px 0;
        padding: 0.8rem 1rem;
        margin: 0.5rem 0;
        font-size: 0.9rem;
    }
    .final-box {
        background: #FFF7ED;
        border: 2px solid #F59E0B;
        border-radius: 8px;
        padding: 1rem 1.2rem;
        margin: 1rem 0;
        font-size: 1rem;
    }
    .step-label {
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        margin-bottom: 4px;
    }
    .thought-label     { color: #7C3AED; }
    .action-label      { color: #2563EB; }
    .observation-label { color: #16A34A; }
    .final-label       { color: #D97706; }

    .stButton > button {
        background: #7C3AED; color: white; border: none;
        border-radius: 8px; font-weight: 600; width: 100%; padding: 0.6rem;
    }
    .stButton > button:hover { background: #6D28D9; color: white; }

    .tool-pill {
        display: inline-block;
        background: #E0E7FF;
        color: #3730A3;
        border-radius: 20px;
        padding: 2px 10px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 4px;
    }
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────
st.title("🧠 ReAct Agent")
st.caption("A Reasoning + Acting agent built from scratch — no frameworks. Watch it think step by step.")
st.divider()

# ── API key ───────────────────────────────────────────────────
api_key = ""
if hasattr(st, "secrets"):
    api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
if not api_key:
    api_key = st.sidebar.text_input("🔑 Anthropic API Key", type="password")

# ── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")
    model    = st.selectbox("Model", ["claude-haiku-4-5-20251001", "claude-sonnet-4-6"])
    max_steps = st.slider("Max reasoning steps", 3, 10, 6)
    st.divider()
    st.markdown("**Available Tools**")
    st.markdown('<span class="tool-pill">🔢 calculator</span>', unsafe_allow_html=True)
    st.markdown('<span class="tool-pill">🌐 web_search</span>', unsafe_allow_html=True)
    st.markdown('<span class="tool-pill">📖 wikipedia</span>', unsafe_allow_html=True)
    st.markdown('<span class="tool-pill">📅 get_date</span>', unsafe_allow_html=True)
    st.divider()
    st.markdown("**Try these questions:**")
    samples = [
        "What is 15% of 8500, and what country has a population close to that number in millions?",
        "Who is the current Secretary-General of the United Nations and when did they take office?",
        "What is the square root of 144 multiplied by the number of planets in our solar system?",
        "What is Nigeria's GDP and how does it compare to South Africa's?"
    ]
    for s in samples:
        if st.button(s[:55]+"...", key=s):
            st.session_state["question"] = s

# ── Tools ─────────────────────────────────────────────────────
def tool_calculator(expression: str) -> str:
    """Safely evaluate a math expression."""
    try:
        allowed = set("0123456789+-*/().** ")
        expr = expression.replace("^", "**")
        if not all(c in allowed for c in expr):
            return f"Error: invalid characters in expression"
        result = eval(expr, {"__builtins__": {}}, {
            "sqrt": math.sqrt, "pi": math.pi, "e": math.e,
            "sin": math.sin, "cos": math.cos, "log": math.log,
            "abs": abs, "round": round, "pow": pow
        })
        return str(round(result, 6))
    except Exception as ex:
        return f"Error: {ex}"

def tool_web_search(query: str) -> str:
    """Search DuckDuckGo Instant Answer API (no key needed)."""
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
            timeout=8
        )
        data = r.json()
        abstract = data.get("AbstractText", "")
        answer   = data.get("Answer", "")
        related  = [t.get("Text","") for t in data.get("RelatedTopics", [])[:3] if "Text" in t]

        parts = []
        if answer:   parts.append(f"Answer: {answer}")
        if abstract: parts.append(f"Summary: {abstract}")
        if related:  parts.append("Related: " + " | ".join(related))
        return "\n".join(parts) if parts else "No results found. Try rephrasing the query."
    except Exception as ex:
        return f"Search error: {ex}"

def tool_wikipedia(topic: str) -> str:
    """Fetch a Wikipedia summary."""
    try:
        r = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{topic.replace(' ','_')}",
            timeout=8
        )
        if r.status_code == 200:
            data = r.json()
            extract = data.get("extract", "")
            return extract[:600] + "..." if len(extract) > 600 else extract
        return f"Wikipedia article not found for '{topic}'. Try a different search term."
    except Exception as ex:
        return f"Wikipedia error: {ex}"

def tool_get_date(_: str = "") -> str:
    return datetime.now().strftime("Today is %A, %d %B %Y.")

TOOLS = {
    "calculator": tool_calculator,
    "web_search":  tool_web_search,
    "wikipedia":   tool_wikipedia,
    "get_date":    tool_get_date,
}

TOOL_DESCRIPTIONS = """You have access to these tools:

1. calculator(expression) — evaluate math: e.g. calculator("sqrt(144) * 8")
2. web_search(query)      — search the web for current facts: e.g. web_search("Nigeria GDP 2024")
3. wikipedia(topic)       — get a Wikipedia summary: e.g. wikipedia("United Nations")
4. get_date("")           — get today's date

To use a tool, output EXACTLY this format (one tool per step):
Action: tool_name("input")

To give your final answer, output EXACTLY:
Final Answer: <your complete answer here>

Rules:
- Always start with a Thought explaining your reasoning
- Use one tool at a time
- After seeing an Observation, continue with another Thought
- When you have enough information, give your Final Answer
- Never make up facts — use tools to verify"""

# ── ReAct loop ────────────────────────────────────────────────
def run_react_agent(question: str, model: str, max_steps: int):
    """Run the ReAct loop and yield (step_type, content) tuples."""
    client = anthropic.Anthropic(api_key=api_key)

    system_prompt = f"""You are a helpful AI agent that solves problems step by step using tools.

{TOOL_DESCRIPTIONS}

Be concise in your Thoughts. Use tools whenever you need real data."""

    messages = [{"role": "user", "content": question}]
    steps = []

    for step in range(max_steps):
        response = client.messages.create(
            model=model,
            max_tokens=512,
            system=system_prompt,
            messages=messages
        )
        text = response.content[0].text.strip()
        messages.append({"role": "assistant", "content": text})

        # Parse thought
        thought_match = re.search(r'Thought:\s*(.+?)(?=Action:|Final Answer:|$)', text, re.DOTALL)
        action_match  = re.search(r'Action:\s*(\w+)\("([^"]*)"\)', text)
        final_match   = re.search(r'Final Answer:\s*(.+)', text, re.DOTALL)

        if thought_match:
            thought = thought_match.group(1).strip()
            yield ("thought", thought)
            steps.append(("thought", thought))

        if final_match:
            final = final_match.group(1).strip()
            yield ("final", final)
            return

        if action_match:
            tool_name = action_match.group(1).strip()
            tool_input = action_match.group(2).strip()
            yield ("action", f'{tool_name}("{tool_input}")')

            # Execute tool
            if tool_name in TOOLS:
                observation = TOOLS[tool_name](tool_input)
            else:
                observation = f"Unknown tool: {tool_name}. Available: {list(TOOLS.keys())}"

            yield ("observation", observation)
            messages.append({"role": "user", "content": f"Observation: {observation}"})
        else:
            # No action and no final answer — push agent to conclude
            messages.append({"role": "user", "content": "Please provide your Final Answer now."})

    yield ("final", "Max steps reached. Please try rephrasing your question.")

# ── Main UI ───────────────────────────────────────────────────
default_q = st.session_state.get("question", "")
question  = st.text_input(
    "Ask the agent anything:",
    value=default_q,
    placeholder="e.g. What is 15% of 8500, and which country has that population in millions?"
)

if question and api_key:
    if st.button("🚀 Run Agent"):
        st.divider()
        st.markdown("### 🔍 Agent Reasoning")

        step_num = 0
        final_answer = ""

        for step_type, content in run_react_agent(question, model, max_steps):
            if step_type == "thought":
                step_num += 1
                st.markdown(
                    f'<div class="thought-box">'
                    f'<div class="step-label thought-label">💭 Thought {step_num}</div>'
                    f'{content}</div>',
                    unsafe_allow_html=True
                )
            elif step_type == "action":
                st.markdown(
                    f'<div class="action-box">'
                    f'<div class="step-label action-label">⚡ Action</div>'
                    f'{content}</div>',
                    unsafe_allow_html=True
                )
            elif step_type == "observation":
                st.markdown(
                    f'<div class="observation-box">'
                    f'<div class="step-label observation-label">👁️ Observation</div>'
                    f'{content}</div>',
                    unsafe_allow_html=True
                )
            elif step_type == "final":
                final_answer = content
                st.markdown(
                    f'<div class="final-box">'
                    f'<div class="step-label final-label">✅ Final Answer</div>'
                    f'{content}</div>',
                    unsafe_allow_html=True
                )

elif question and not api_key:
    st.warning("Add your Anthropic API key in the sidebar.")
else:
    st.markdown("""
    <div style='text-align:center; padding:2.5rem 1rem; color:#9CA3AF;'>
        <div style='font-size:2.5rem;'>🧠</div>
        <div style='font-size:1rem;margin-top:0.4rem;'>Ask a question and watch the agent reason step by step</div>
        <div style='font-size:0.85rem;margin-top:0.2rem;'>Uses Thought → Action → Observation loops to reach its answer</div>
    </div>
    """, unsafe_allow_html=True)

# ── Footer ────────────────────────────────────────────────────
st.divider()
st.caption("Built with Claude AI · Day 6 of 15-Day AI Automation Sprint · ReAct pattern: Yao et al., 2022")
