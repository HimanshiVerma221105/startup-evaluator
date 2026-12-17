
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

from crewai import Crew, Task, Process
from crewai.flow.flow import Flow, listen, start
from pydantic import BaseModel, Field

from .schemas import (
    IdeaInput,
    MarketReport,
    CompetitionReport,
    TechReport,
    BusinessReport,
    Verdict,
)
from . import agents as A

log = logging.getLogger("flow")

MAX_STEP_RETRIES = 1
FLOW_TIMEOUT = int(os.getenv("FLOW_TIMEOUT_SECONDS", "300"))

REQUIRED_TOOLS = {
    "market": {"market_size_calculator"},
    "competition": {"web_search"},
    "tech": {"package_lookup"},
    "business": {"unit_economics"},
}


class EvalState(BaseModel):
    run_id: str = ""
    idea: IdeaInput | None = None
    market: MarketReport | None = None
    competition: CompetitionReport | None = None
    tech: TechReport | None = None
    business: BusinessReport | None = None
    verdict: Verdict | None = None
    degraded: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    status: str = "running"


def run_task(state: EvalState, name: str, agent_factory, desc: str, schema):
    """Run one bounded task with a fresh agent on each attempt."""

    for attempt in range(MAX_STEP_RETRIES + 1):
        t0 = time.time()

        try:
            # Create a fresh agent for every attempt.
            agent = agent_factory()

            task = Task(
                description=desc,
                expected_output=f"JSON matching {schema.__name__}",
                agent=agent,
                output_pydantic=schema,
            )

            crew = Crew(
                agents=[agent],
                tasks=[task],
                process=Process.sequential,
                max_rpm=5,
            )

            out = crew.kickoff()

            if out.pydantic is None:
                raise ValueError("No valid structured output")

            used = {
                t.name
                for t in agent.tools
                if getattr(t, "calls", 0) > 0
            }

            missing = REQUIRED_TOOLS.get(name, set()) - used

            if missing:
                state.warnings.append(
                    f"{name}: required tool(s) not used: {sorted(missing)}"
                )

                log.warning(
                    "required_tool_not_used",
                    extra={
                        "run": state.run_id,
                        "step": name,
                        "missing": sorted(missing),
                    },
                )

            log.info(
                "step_ok",
                extra={
                    "run": state.run_id,
                    "step": name,
                    "attempt": attempt,
                    "secs": round(time.time() - t0, 1),
                },
            )

            return out.pydantic

        except Exception as e:
            log.error(
                "step_failed",
                extra={
                    "run": state.run_id,
                    "step": name,
                    "attempt": attempt,
                    "error": f"{type(e).__name__}: {str(e)[:300]}",
                },
            )

    state.degraded.append(name)
    return None


class StartupEvalFlow(Flow[EvalState]):

    @start()
    def intake(self):
        log.info("flow_start", extra={"run": self.state.run_id})

    @listen(intake)
    def evaluate_all(self):
        s = self.state
        idea_json = s.idea.model_dump_json()

        # Step 1: Market analysis
        s.market = run_task(
            s,
            "market",
            lambda: A.market_agent(s.run_id),
            f"Estimate TAM/SAM/SOM. You MUST call market_size_calculator. Idea: {idea_json}",
            MarketReport,
        )

        # Step 2: Competitor analysis
        s.competition = run_task(
            s,
            "competition",
            lambda: A.competitor_agent(s.run_id),
            f"Find 3-6 competitors and gaps. You MUST use web_search. Idea: {idea_json}",
            CompetitionReport,
        )

        # Step 3: Technical analysis
        s.tech = run_task(
            s,
            "tech",
            lambda: A.tech_agent(s.run_id),
            f"Assess technical feasibility. You MUST verify key libraries with package_lookup. Idea: {idea_json}",
            TechReport,
        )

        # Step 4: Business analysis
        s.business = run_task(
            s,
            "business",
            lambda: A.business_agent(s.run_id),
            f"Evaluate unit economics. You MUST call unit_economics. Idea: {idea_json}",
            BusinessReport,
        )

        # Step 5: Final critic
        ctx = s.model_dump_json(
            include={
                "market",
                "competition",
                "tech",
                "business",
                "degraded",
            }
        )

        s.verdict = run_task(
            s,
            "verdict",
            A.critic_agent,
            (
                "Score each dimension from 1-10 and give a recommendation "
                "using ONLY these reports. List degraded sections in "
                f"missing_sections. Reports: {ctx}"
            ),
            Verdict,
        )

        s.status = "awaiting_approval" if s.verdict else "failed"

        log.info(
            "flow_end",
            extra={
                "run": s.run_id,
                "status": s.status,
                "degraded": s.degraded,
            },
        )


def run_flow(idea: IdeaInput, run_id: str) -> EvalState:
    """Run the flow under a wall-clock timeout. Never raises."""

    flow = StartupEvalFlow()
    flow.state.run_id = run_id
    flow.state.idea = idea

    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(flow.kickoff)

    try:
        fut.result(timeout=FLOW_TIMEOUT)

    except FutureTimeout:
        flow.state.status = "failed"
        flow.state.warnings.append(
            f"Flow exceeded {FLOW_TIMEOUT}s"
        )

        log.error("flow_timeout", extra={"run": run_id})

    except Exception as e:
        flow.state.status = "failed"

        log.error(
            "flow_crashed",
            extra={"run": run_id, "error": str(e)[:300]},
        )

    finally:
        pool.shutdown(wait=False)

    return flow.state
