"""`calc_assumptions`: the calculators apply the defaults and say where each value came from."""

from decimal import Decimal

import pytest

from adapters.fakes.event_sink import RecordingEventSink
from agent.agentic import AgenticSearch
from agent.calc.assumptions import states_amount, states_working_hours
from agent.calc.tools import CalcTool, build_calc_tools
from agent.context import Recall, SearchContext
from agent.persona import ASSUMPTIONS_ADDENDUM
from agent.prompts import SYSTEM_PROMPT
from agent.tools import ToolContext
from app.composition import build_container
from app.config import Settings
from ports.llm_client import ToolCall
from tests.slice.test_xref_agent import container_for, emitter, tool_texts

SALARY = "Lương 15 triệu một tháng, làm thêm 20 giờ ngày thường."
OVERTIME = '"day_type": "ngay_thuong", "overtime_hours": 20, "monthly_salary_vnd": 15000000'
SEVERANCE = '"kind": "thoi_viec", "months_worked": 63, "average_salary_vnd": 10000000'


def tool(name: str, assumptions: bool = True) -> CalcTool:
    return build_calc_tools(lambda _: None, assumptions=assumptions)[name]


async def computed(name: str, arguments: str, said: str, assumptions: bool = True) -> str:
    calculator = tool(name, assumptions)
    request = calculator.parse("{" + arguments + "}")
    assert request is not None
    result = await calculator.run(request, ToolContext(user_texts=(said,)))
    assert result.calculation is not None
    return result.calculation


def line_of(text: str, name: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f"- {name} = "))


@pytest.mark.parametrize(
    ("extra", "said", "value", "source"),
    [
        ("", SALARY, "208", "mặc định"),
        (', "monthly_working_hours": 208', SALARY, "208", "mặc định"),
        (', "monthly_working_hours": 176', SALARY, "176", "model đặt"),
        (', "monthly_working_hours": 176', f"{SALARY} Mỗi tháng 176 giờ.", "176", "người dùng"),
        (', "monthly_working_hours": 208', f"{SALARY} 26 ngày, 8 giờ/ngày.", "208", "người dùng"),
        # Stated but left out: the default was used, so it is not the user's figure.
        ("", f"{SALARY} Mỗi tháng 176 giờ.", "208", "mặc định"),
    ],
)
async def test_the_monthly_hours_say_where_they_came_from(
    extra: str, said: str, value: str, source: str
) -> None:
    text = await computed("calc_overtime", OVERTIME + extra, said)
    line = line_of(text, "monthly_working_hours")
    assert line.startswith(f"- monthly_working_hours = {value} (nguồn: {source};")
    assert "người dùng cung cấp" not in text


async def test_a_wage_the_model_converted_itself_is_marked() -> None:
    arguments = '"day_type": "ngay_thuong", "overtime_hours": 2, "hourly_wage_vnd": 72115'
    assert "nguồn: model đặt" in line_of(
        await computed("calc_overtime", arguments, SALARY), "hourly_wage_vnd"
    )
    stated = await computed("calc_overtime", arguments, "Lương giờ của tôi là 72.115 đồng")
    assert "hourly_wage_vnd" not in stated


@pytest.mark.parametrize(
    ("extra", "said", "source"),
    [
        ("", "hỏi", "mặc định"),
        (', "months_unemployment_insurance": 0', "hỏi", "mặc định"),
        (', "months_unemployment_insurance": 24', "hỏi", "model đặt"),
        (', "months_unemployment_insurance": 24', "đóng bảo hiểm thất nghiệp 2 năm", "người dùng"),
        (
            ', "months_unemployment_insurance": 0',
            "tôi chưa đóng bảo hiểm thất nghiệp",
            "người dùng",
        ),
    ],
)
async def test_the_insurance_months_say_where_they_came_from(
    extra: str, said: str, source: str
) -> None:
    text = await computed("calc_severance", SEVERANCE + extra, said)
    assert f"nguồn: {source};" in line_of(text, "months_unemployment_insurance")


async def test_only_values_that_change_the_result_are_listed() -> None:
    short = SEVERANCE.replace("63", "8")
    assert "assumptions" not in await computed("calc_severance", short, "hỏi")
    whole_years = SEVERANCE.replace("63", "60")
    assert "partial_year_rule" not in await computed("calc_severance", whole_years, "hỏi")


async def test_days_of_leave_taken() -> None:
    arguments = '"condition": "binh_thuong", "months_worked": 24'
    assert "nguồn: mặc định" in line_of(
        await computed("calc_leave", arguments, "hỏi"), "days_taken"
    )
    taken = await computed("calc_leave", arguments + ', "days_taken": 5', "tôi đã nghỉ 5 ngày")
    assert "nguồn: người dùng" in line_of(taken, "days_taken")


@pytest.mark.parametrize("written", ["50.000 đồng", "50k", "50 nghìn", "50000"])
def test_an_amount_is_recognised_however_it_is_written(written: str) -> None:
    assert states_amount(f"lương giờ {written}", 50_000)
    assert not states_amount(f"lương giờ {written}", 60_000)


def test_overtime_hours_alone_are_not_the_monthly_hours() -> None:
    assert not states_working_hours("làm thêm 20 giờ, 8 giờ ngày nghỉ", Decimal(208))


def test_without_the_flag_the_tools_are_as_they_were() -> None:
    plain, assumed = tool("calc_overtime", False), tool("calc_overtime")
    assert plain.parse("{" + OVERTIME + "}") is None
    assert assumed.parse("{" + OVERTIME + "}") is not None
    for old in build_calc_tools(lambda _: None).values():
        assert "bỏ trống" not in str(old.spec)
    assert "bỏ trống" in assumed.spec.description


async def test_without_the_flag_the_result_has_no_assumptions() -> None:
    arguments = OVERTIME + ', "monthly_working_hours": 208'
    text = await computed("calc_overtime", arguments, SALARY, assumptions=False)
    assert "assumptions" not in text and "người dùng cung cấp" in text


def test_the_addendum_is_only_there_with_the_flag() -> None:
    def prompt(**settings: object) -> str:
        built = Settings.model_validate({"profile": "shipping_v2", **settings})
        return build_container(built, persist_ledger=False).pipeline.system_prompt

    assert prompt().endswith(ASSUMPTIONS_ADDENDUM)
    assert ASSUMPTIONS_ADDENDUM not in prompt(calc_assumptions=False)
    shipping = Settings(profile="shipping")
    assert not shipping.calc_assumptions
    assert build_container(shipping, persist_ledger=False).pipeline.system_prompt == SYSTEM_PROMPT


async def test_the_user_s_earlier_messages_count_and_the_assistant_s_do_not() -> None:
    call = ToolCall("c", "calc_overtime", "{" + OVERTIME + ', "monthly_working_hours": 176}')
    for context, source in (
        (SearchContext((), (), (), Recall(questions=("tôi làm 176 giờ mỗi tháng",))), "người dùng"),
        (SearchContext((), (), (), Recall(last_answer="176 giờ")), "model đặt"),
    ):
        container, llm = await container_for("shipping_v2")
        llm.queue((call,), "xong")
        agent = container.pipeline.agent
        assert isinstance(agent, AgenticSearch)
        await agent.search(SALARY, emitter(RecordingEventSink()), context)
        assert f"nguồn: {source};" in tool_texts(llm.requests[1])[0]
