def render_markdown(d: dict) -> str:
    s = d["state"]
    idea, v = s.get("idea") or {}, s.get("verdict") or {}
    out = [f"# {idea.get('title', 'Startup evaluation')}", f"_Run {d['run_id']} · status: {d['status']}_", ""]
    out += [f"**Recommendation:** {v.get('recommendation', 'n/a')}",
            f"**Scores:** {v.get('scores', {})}", "", v.get("rationale", ""), ""]
    if s.get("degraded"):
        out += [f"> ⚠️ Missing sections (analysis failed): {', '.join(s['degraded'])}", ""]
    if m := s.get("market"):
        out += ["## Market", f"TAM ${m['tam_usd']:,.0f} · SAM ${m['sam_usd']:,.0f} · SOM ${m['som_usd']:,.0f} "
                f"(confidence: {m['confidence']})", *[f"- {a}" for a in m["assumptions"]], ""]
    if c := s.get("competition"):
        out += ["## Competition", *[f"- {k['name']} ({k['url']}): {k['positioning']}" for k in c["competitors"]],
                f"**Moat:** {c['moat']}", ""]
    if t := s.get("tech"):
        out += ["## Technical", f"Maturity: {t['maturity']} · MVP: {t['mvp_weeks']} weeks",
                *[f"- Risk: {r}" for r in t["risks"]], ""]
    if b := s.get("business"):
        out += ["## Business", f"LTV/CAC {b['ltv_cac_ratio']} · payback {b['payback_months']} months · "
                f"break-even {b['breakeven_customers']} customers", ""]
    out += ["## Assumptions to validate", *[f"- {a}" for a in v.get("assumptions_to_validate", [])]]
    return "\n".join(out)
