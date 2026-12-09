"""Masking of personal data. The risky half is masking too much: salaries, articles, dates."""

import pytest

from adapters.rule_guard.guard import GuardSettings, RuleInputGuard
from ports.input_guard import PlaceholderMap

GUARD = RuleInputGuard(
    GuardSettings(enforce_rules=False, mask_pii=True, max_question_chars=4000, base64_min_chars=160)
)

KEPT = [
    "Lương 15.000.000 đồng một tháng, làm thêm 3 giờ, nghỉ 12 ngày phép.",
    "Theo Điều 46 khoản 2 và Điều 98, mức 150% và 300%.",
    "Ký ngày 09/05/2026, thử việc 60 ngày, thôi việc ngày 31 tháng 12 năm 2026.",
    "Lương bình quân 6 tháng là 935000000 đồng và 12345678901 đồng thưởng.",
    "Số điều 123456789012 không có nhãn nên không phải CCCD.",
    "Mã số 0101234567 đứng một mình, không nhãn.",
    "Tổng 1.234.567.890 đồng.",
]


def mask(text: str, session: PlaceholderMap | None = None) -> str:
    return GUARD.mask(text, session or PlaceholderMap())


@pytest.mark.parametrize("text", KEPT)
def test_numbers_that_are_not_personal_data_are_untouched(text: str) -> None:
    assert mask(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Liên hệ an.nguyen@congty.com.vn nhé", "Liên hệ [EMAIL_1] nhé"),
        ("SĐT 0912345678", "SĐT [PHONE_1]"),
        ("SĐT 0912 345 678", "SĐT [PHONE_1]"),
        ("SĐT 091.234.5678", "SĐT [PHONE_1]"),
        ("SĐT +84 912 345 678", "SĐT [PHONE_1]"),
        ("Số CCCD: 012345678901", "Số CCCD: [CCCD_1]"),
        ("căn cước công dân số 012345678901.", "căn cước công dân số [CCCD_1]."),
        ("can cuoc 012 345 678 901", "can cuoc [CCCD_1]"),
        ("Mã số thuế: 0101234567", "Mã số thuế: [TAX_1]"),
        ("MST 0101234567-001", "MST [TAX_1]"),
        ("CMND số 025123456", "CMND số [CMND_1]"),
        ("STK 1234567890123 tại ngân hàng X", "STK [BANK_1] tại ngân hàng X"),
    ],
)
def test_each_kind_is_masked_by_its_label_or_its_shape(text: str, expected: str) -> None:
    assert mask(text) == expected


def test_a_label_decides_the_kind_of_a_number_that_looks_like_a_phone() -> None:
    # 0312345678 has a mobile prefix, but it follows "mã số thuế".
    assert mask("Mã số thuế 0312345678") == "Mã số thuế [TAX_1]"


def test_the_same_value_gets_the_same_placeholder_in_any_spelling() -> None:
    session = PlaceholderMap()
    first = mask("Gọi 0912345678 hoặc +84 912 345 678, rồi 0987654321", session)
    assert first == "Gọi [PHONE_1] hoặc [PHONE_1], rồi [PHONE_2]"
    assert mask("lại số 0912 345 678", session) == "lại số [PHONE_1]"


def test_masking_then_restoring_gives_back_the_values() -> None:
    session = PlaceholderMap()
    masked = mask("Email a@b.vn, SĐT 0912345678, CCCD 012345678901", session)
    assert "a@b.vn" not in masked
    assert session.restore(masked) == "Email a@b.vn, SĐT 0912345678, CCCD 012345678901"


def test_an_unknown_placeholder_is_left_as_written() -> None:
    session = PlaceholderMap()
    mask("a@b.vn", session)
    assert (
        session.restore("[EMAIL_1] và [EMAIL_7] và [Điều 5]") == "a@b.vn và [EMAIL_7] và [Điều 5]"
    )


def test_replaying_the_history_in_order_rebuilds_the_same_placeholders() -> None:
    history = ["SĐT tôi 0912345678", "Đã ghi nhận số 0912345678", "Email x@y.vn"]
    first, second = PlaceholderMap(), PlaceholderMap()
    assert [mask(m, first) for m in history] == [mask(m, second) for m in history]
    assert mask("Gửi x@y.vn", first) == "Gửi [EMAIL_1]"


async def test_check_reports_counts_by_kind_and_never_the_values() -> None:
    decision = await GUARD.check("a@b.vn, c@d.vn và 0912345678", "question", PlaceholderMap())
    assert decision.action == "mask"
    assert [(flag.rule, flag.count) for flag in decision.flags] == [
        ("pii_email", 2),
        ("pii_phone", 1),
    ]
    assert "a@b.vn" not in repr(decision)


async def test_text_without_personal_data_is_allowed_unchanged() -> None:
    decision = await GUARD.check(KEPT[0], "question", PlaceholderMap())
    assert (decision.action, decision.masked_text, decision.flags) == ("allow", KEPT[0], ())


def test_masking_is_off_when_the_flag_is_off() -> None:
    off = RuleInputGuard(GuardSettings(True, False, 4000, 160))
    assert off.mask("a@b.vn", PlaceholderMap()) == "a@b.vn"


@pytest.mark.parametrize(
    "text",
    [
        "Số HĐ: 0912345678",
        "số hợp đồng 0987654321 ký năm 2026",
        "Mã số 0912345678",
        "theo Điều 0912345678",
        "Phụ cấp 0987654321 đồng",
        "Thưởng 0912345678 VND",
        "Tăng 0912345678%",
        "Nghỉ 0912345678 ngày",
        "Làm 0912345678 giờ",
        "Kéo dài 0912345678 tháng",
        "Từ 0912345678 năm trước",
        "Lương 12.345.678 đồng",
    ],
)
def test_a_phone_shaped_number_in_a_money_or_contract_context_is_kept(text: str) -> None:
    assert mask(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Gọi 0912345678 nhé", "Gọi [PHONE_1] nhé"),
        ("SĐT 0912345678 ngày mai", "SĐT [PHONE_1] ngày mai"),
        ("Liên hệ: 0912 345 678 đồng ý", "Liên hệ: [PHONE_1] đồng ý"),
        ("hotline +84912345678", "hotline [PHONE_1]"),
        ("Điều 5, gọi 0912345678", "Điều 5, gọi [PHONE_1]"),
    ],
)
def test_a_real_phone_number_is_still_masked(text: str, expected: str) -> None:
    assert mask(text) == expected
