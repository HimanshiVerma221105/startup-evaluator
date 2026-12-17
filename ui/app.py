import os, time
import gradio as gr
import httpx
import pandas as pd

API = os.getenv("API_URL", "http://localhost:8000")
POLL_LIMIT = 330   # seconds; slightly above the flow timeout

def fmt_errors(r: httpx.Response) -> str:
    try:
        detail = r.json()["detail"]
    except Exception:
        return f"Unexpected server error ({r.status_code})."
    if isinstance(detail, list):   # FastAPI 422
        return "\n".join(f"- **{d['loc'][-1]}**: {d['msg'].removeprefix('Value error, ')}" for d in detail)
    return str(detail)

def bullets(items): return "\n".join(f"- {i}" for i in items) or "_none_"
NA = "_Unavailable: this analysis step failed. Nothing was invented to fill the gap._"

def render(s: dict):
    m, c, t, b, v = (s.get(k) for k in ("market", "competition", "tech", "business", "verdict"))
    market = NA if not m else (
        f"**TAM** ${m['tam_usd']:,.0f} · **SAM** ${m['sam_usd']:,.0f} · **SOM** ${m['som_usd']:,.0f} "
        f"· confidence **{m['confidence']}**\n\n**Assumptions**\n{bullets(m['assumptions'])}\n\n"
        f"**Trends**\n{bullets(m['trends'])}\n\n**Sources**\n{bullets([x['url'] for x in m['sources']])}")
    comp = NA if not c else (
        "| Name | Pricing | Positioning |\n|---|---|---|\n" +
        "\n".join(f"| [{k['name']}]({k['url']}) | {k['pricing']} | {k['positioning']} |" for k in c["competitors"]) +
        f"\n\n**Gaps**\n{bullets(c['gaps'])}\n\n**Moat:** {c['moat']}")
    tech = NA if not t else (
        f"**Maturity:** {t['maturity']} · **MVP effort:** {t['mvp_weeks']} weeks\n\n"
        f"**Components**\n{bullets(t['components'])}\n\n**Risks**\n{bullets(t['risks'])}")
    biz = NA if not b else (
        f"**LTV** ${b['ltv']:,.0f} · **LTV/CAC** {b['ltv_cac_ratio']} · **Payback** {b['payback_months']} mo · "
        f"**Break-even** {b['breakeven_customers']} customers\n\n**Pricing options**\n{bullets(b['pricing_options'])}\n\n{b['notes']}")
    if v:
        verdict = (f"## Recommendation: {v['recommendation'].upper()}\n\n{v['rationale']}\n\n"
                   f"**Assumptions to validate**\n{bullets(v['assumptions_to_validate'])}")
        df = pd.DataFrame({"dimension": list(v["scores"]), "score": list(v["scores"].values())})
    else:
        verdict, df = NA, pd.DataFrame({"dimension": [], "score": []})
    if s.get("degraded"):
        verdict = f"> ⚠️ **Degraded run.** Failed steps: {', '.join(s['degraded'])}\n\n" + verdict
    if s.get("warnings"):
        verdict += f"\n\n_Warnings:_\n{bullets(s['warnings'])}"
    return market, comp, tech, biz, verdict, df

EMPTY = render({})
HIDE, SHOW = gr.update(visible=False), gr.update(visible=True)

def evaluate(title, description, customer, geography):
    payload = {"title": title, "description": description,
               "target_customer": customer, "geography": geography or "Global"}
    try:
        r = httpx.post(f"{API}/evaluations", json=payload, timeout=15)
    except httpx.HTTPError:
        yield ("❌ Cannot reach the server. Please try again shortly.", "", *EMPTY, HIDE); return
    if r.status_code == 422:
        yield (f"❌ Please fix your input:\n{fmt_errors(r)}", "", *EMPTY, HIDE); return
    if r.status_code != 202:
        yield (f"❌ {fmt_errors(r)}", "", *EMPTY, HIDE); return

    run_id, t0 = r.json()["run_id"], time.time()
    while time.time() - t0 < POLL_LIMIT:
        time.sleep(3)
        yield (f"⏳ Agents are working… {int(time.time() - t0)}s (market, competition, technical, business run in parallel)",
               run_id, *EMPTY, HIDE)
        try:
            d = httpx.get(f"{API}/evaluations/{run_id}", timeout=15).json()
        except Exception:
            continue                                   # transient poll failure: keep polling
        if d["status"] != "running":
            break
    else:
        yield ("❌ Timed out waiting for the result.", run_id, *EMPTY, HIDE); return

    s = d["state"]
    if d["status"] == "failed":
        yield (f"❌ The evaluation failed.\n{bullets(s.get('warnings', []))}", run_id, *EMPTY, HIDE); return
    yield ("✅ Analysis complete. **Review it below. Nothing is saved until you approve.**", run_id, *render(s), SHOW)

def decide(run_id, action, reviewer):
    if not run_id:
        return "Run an evaluation first."
    if len((reviewer or "").strip()) < 2:
        return "❌ Enter your name so the decision can be logged."
    try:
        r = httpx.post(f"{API}/evaluations/{run_id}/decision",
                       json={"action": action, "reviewer": reviewer.strip()}, timeout=15)
    except httpx.HTTPError:
        return "❌ Cannot reach the server."
    if r.status_code != 200:
        return f"❌ {fmt_errors(r)}"
    if action == "approve":
        return f"✅ Approved and saved. [Download report]({API}/evaluations/{run_id}/export)"
    return "🛑 Rejected. Nothing was saved."

with gr.Blocks(title="Startup Idea Evaluator") as demo:
    gr.Markdown("# Startup Idea Evaluator\nFour AI agents analyse market, competition, technical feasibility and "
                "business model.\n\n⚠️ **Do not submit confidential ideas or personal data.** Runs are deleted after 30 days.")
    run_id = gr.State("")
    with gr.Row():
        with gr.Column(scale=1):
            title = gr.Textbox(label="Idea title", max_length=100)
            description = gr.Textbox(label="Description (50–3000 characters)", lines=6, max_length=3000)
            customer = gr.Textbox(label="Target customer", max_length=300)
            geography = gr.Textbox(label="Geography", value="Global", max_length=100)
            btn = gr.Button("Evaluate", variant="primary")
        with gr.Column(scale=2):
            status = gr.Markdown()
            with gr.Tabs():
                with gr.Tab("Verdict"):
                    verdict = gr.Markdown()
                    plot = gr.BarPlot(x="dimension", y="score", y_lim=[0, 10], title="Scores (1–10)")
                with gr.Tab("Market"): market = gr.Markdown()
                with gr.Tab("Competition"): comp = gr.Markdown()
                with gr.Tab("Technical"): tech = gr.Markdown()
                with gr.Tab("Business"): biz = gr.Markdown()
            with gr.Column(visible=False) as approval:
                gr.Markdown("### 🔒 Human approval required\nApproving saves the report and competitor data and enables export.")
                reviewer = gr.Textbox(label="Your name (recorded in the audit log)")
                with gr.Row():
                    approve = gr.Button("Approve & save", variant="primary")
                    reject = gr.Button("Reject")
                decision_msg = gr.Markdown()

    btn.click(evaluate, [title, description, customer, geography],
              [status, run_id, market, comp, tech, biz, verdict, plot, approval])
    approve.click(lambda rid, who: decide(rid, "approve", who), [run_id, reviewer], decision_msg)
    reject.click(lambda rid, who: decide(rid, "reject", who), [run_id, reviewer], decision_msg)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))