"""The calculators as agent tools."""

from collections.abc import Callable

from pydantic import ValidationError

from agent.calc.arguments import CalcArgs, LeaveArgs, OvertimeArgs, SeveranceArgs
from agent.calc.assumed import ASSUMED_MODELS
from agent.tools import ToolContext, ToolRequest, ToolResult
from events.step_labels import CALC_NAMES
from ports.llm_client import ToolSpec
from retrieval.search import RetrievedArticle

ArticleLookup = Callable[[int], RetrievedArticle | None]


class CalcTool:
    def __init__(self, args_model: type[CalcArgs], lookup: ArticleLookup) -> None:
        self._args_model = args_model
        self._lookup = lookup
        self.spec = ToolSpec(
            name=args_model.name,
            description=args_model.description,
            parameters=args_model.model_json_schema(),
        )

    def _validate(self, arguments: str) -> CalcArgs | None:
        try:
            return self._args_model.model_validate_json(arguments)
        except ValidationError:
            return None

    def parse(self, arguments: str) -> ToolRequest | None:
        if self._validate(arguments) is None:
            return None
        return ToolRequest(self._args_model.name, CALC_NAMES[self._args_model.name], arguments)

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        args = self._validate(request.argument)
        if args is None:
            raise ValueError("run() needs a request that parse() accepted")
        result = args.calculate_for(ctx.user_texts)
        found = (self._lookup(number) for number in result.articles)
        return ToolResult(
            articles=tuple(article for article in found if article),
            calculation=result.render(),
        )


def build_calc_tools(lookup: ArticleLookup, *, assumptions: bool = False) -> dict[str, CalcTool]:
    models: tuple[type[CalcArgs], ...] = (SeveranceArgs, OvertimeArgs, LeaveArgs)
    if assumptions:
        models = ASSUMED_MODELS
    return {model.name: CalcTool(model, lookup) for model in models}
