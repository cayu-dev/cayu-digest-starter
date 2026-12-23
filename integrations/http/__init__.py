"""THE AGENT'S OWN. The Agent's HTTP API, which `cayu serve` serves under /app
([tool.cayu.serve] routers in pyproject.toml), next to Cayu's API at /api and its Developer
dashboard at /cayu/. The web app at / (web/, [tool.cayu.serve] ui) calls only these routes.

- /app/whoami, /app/settings, /app/overview, /app/task-runs and /app/inbox: the routes Cayu's
  project template gives every Agent (integrations/http/generated/), given who this Agent's people
  are (`person` below). The page uses only whoami and task-runs of them.
- /app/task-series: the task series the Agent's task store keeps, which its operators
  read and a role that may change things pauses and resumes
  (integrations/http/generated/task_series.py).
- /app/digests: the last one of each digest, for the Digest page. The Agent's own routes go on `router` below.

Its people are its operators, who sign in as they do to the Developer dashboard: under
`cayu serve --dev` the person running it, on a loopback address only; deployed, through the
auth target `[tool.cayu.serve].auth` names, so Cayu Cloud's operators come with their Cloud
roles (`cayu.server.operator_sign_in`).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from cayu import CayuApp
from cayu.server.app_errors import AppErrorRoute
from cayu.server.etag import tagged_json
from cayu.server.operator_sign_in import operator_person_dependency, operator_roles
from configuration.digest import DIGESTS
from configuration.settings import configured_cloud_application
from integrations.http.generated import Metric, OverviewContext, Person, build_generated_router
from integrations.http.generated.task_runs import operator_tasks
from integrations.http.generated.task_series import router as task_series_router
from operations.digest import last_digest

# The Agent's application in Cayu Cloud when Cloud doesn't say (CAYU_CLOUD_APPLICATION_ID):
# the slug `cayu cloud init` makes from the project's name.
CLOUD_APPLICATION = "cayu-digest-starter"


def build_router(app: CayuApp, *, development: bool, auth: Any = None) -> APIRouter:
    """The routes under /app. `auth` is the auth dependency `cayu serve` resolved (`--auth`
    over `[tool.cayu.serve].auth`), or None under `cayu serve --dev`."""

    # Cayu Cloud's roles, as far as `auth` lets them use the Developer dashboard: every
    # operator reads and decides what waits for a person, admins and developers change
    # things, and under OPERATOR_ONLY_AUTH a `member` is the application's own user, not an
    # operator. With a protected review policy, approvals are decided where the review is
    # shown, on the Developer dashboard, so nobody decides here.
    rule = operator_roles(auth, person=Person, decide=() if app.human_review_purpose is not None else None)
    person = operator_person_dependency(auth, development=development, rule=rule)
    # Raising cayu.server.app_errors.NotFound, Forbidden, Conflict or Invalid answers 404,
    # 403, 409 or 422 with its message; see `cayu guide app-ui`.
    router = APIRouter(prefix="/app", route_class=AppErrorRoute)
    router.include_router(
        build_generated_router(
            app,
            person=person,
            application=cloud_application(),
            overview_metrics=no_metrics,
            # Operators see every task, as on the Developer dashboard.
            read_tasks=operator_tasks,
        )
    )
    # Operators see every task series too, and pause and resume them where their role may
    # change things.
    router.include_router(task_series_router(app, person=person))

    # The Agent's own routes, behind the same sign-in. One that changes the Agent's state takes
    # `Depends(may_change_dependency(person))` (cayu.server.operator_sign_in) instead.
    @router.get("/digests")
    async def digests(request: Request, response: Response, signed_in: Person = Depends(person)) -> Any:
        """The last one of each digest, or null for one that wasn't written yet."""

        found = [{"name": name, "last": await last_digest(app, name)} for name in DIGESTS]
        return tagged_json(request, response, found)

    return router


async def no_metrics(context: OverviewContext) -> list[Metric]:
    """The generated /app/overview wants metrics; this agent has no Overview page to show them on."""

    del context
    return []


def cloud_application() -> str:
    """The application Cayu Cloud runs this Agent as, else the one `cayu cloud init` would create."""

    return configured_cloud_application() or CLOUD_APPLICATION
