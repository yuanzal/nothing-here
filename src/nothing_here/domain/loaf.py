"""摸鱼计时的今日累计。不读文件，不访问网络，不排版。"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Mapping, Optional

from chinese_calendar import is_workday

CURRENCIES: tuple[str, ...] = ("CNY", "USD", "EUR", "JPY", "KRW", "SGD", "VND")
CURRENCY_LABELS: tuple[tuple[str, str], ...] = (
    ("CNY", "人民币"),
    ("USD", "美元"),
    ("EUR", "欧元"),
    ("JPY", "日元"),
    ("KRW", "韩元"),
    ("SGD", "新加坡元"),
    ("VND", "越南盾"),
)
SYMBOLS: dict[str, str] = {
    "CNY": "￥",
    "USD": "$",
    "EUR": "€",
    "JPY": "円",
    "KRW": "₩",
    "SGD": "S$",
    "VND": "₫",
}
ZERO_DECIMAL = frozenset({"JPY", "KRW", "VND"})
MONTHLY_DAYS = Decimal("21.75")
_AMOUNT_MAX = Decimal("999999999999")


@dataclass(frozen=True)
class PaySettings:
    pay_mode: str
    daily_amount: Decimal
    monthly_amount: Decimal
    unit: str
    display: str
    work_start: Optional[int]
    work_end: Optional[int]
    lunch_start: Optional[int]
    lunch_end: Optional[int]
    payday: Optional[int] = None


@dataclass(frozen=True)
class Good:
    key: str
    name: str
    price: Decimal
    unit_label: str
    shown: bool = False


DEFAULT_GOODS: tuple[Good, ...] = (
    Good("coffee", "咖啡", Decimal("25"), "杯", True),
    Good("tea", "奶茶", Decimal("18"), "杯", False),
    Good("meal", "盒饭", Decimal("30"), "份", False),
)


@dataclass(frozen=True)
class WorkCommit:
    """确定工作窗口后的四个时刻。ok 为假时调用方保持原值并留在窗口里。"""

    ok: bool
    work_start: Optional[int] = None
    work_end: Optional[int] = None
    lunch_start: Optional[int] = None
    lunch_end: Optional[int] = None


@dataclass(frozen=True)
class LoafWatch:
    """今日已显示卡片的可计秒数。last_open 是上次仍在显示时的当日秒；藏起则为 None。"""

    day: str
    loafed_seconds: int = 0
    last_open: Optional[int] = None


def parse_clock(text: str) -> Optional[int]:
    """「时:分」变成从本地零点起的分钟。对不上则返回 None。"""
    raw = text.strip()
    hour_text, sep, minute_text = raw.partition(":")
    if not sep or not hour_text.isdigit() or not minute_text.isdigit():
        return None
    if len(minute_text) != 2 or len(hour_text) > 2:
        return None
    hour = int(hour_text)
    minute = int(minute_text)
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def format_clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def parse_amount(text: str, currency: str) -> Optional[Decimal]:
    """非负金额。日元、韩元和越南盾只要整数，其余最多到分。"""
    raw = text.strip().replace(",", "")
    if not raw or currency not in CURRENCIES:
        return None
    try:
        amount = Decimal(raw)
    except InvalidOperation:
        return None
    if amount < 0 or amount > _AMOUNT_MAX:
        return None
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int):
        return None
    if currency in ZERO_DECIMAL:
        if exponent < 0:
            return None
        return amount
    if exponent < -2:
        return None
    return amount


def commit_work_times(
    start_text: str,
    end_text: str,
    lunch_start_text: str,
    lunch_end_text: str,
) -> WorkCommit:
    """工作时段不成立则整单不保存。午休不成立则工作时段照常保存，午休视为没设。"""
    start = parse_clock(start_text)
    end = parse_clock(end_text)
    if start is None or end is None or start >= end:
        return WorkCommit(False)
    lunch = _accepted_lunch(start, end, lunch_start_text, lunch_end_text)
    if lunch is None:
        return WorkCommit(True, start, end, None, None)
    return WorkCommit(True, start, end, lunch[0], lunch[1])


def strip_text(
    settings: PaySettings,
    moment: datetime,
    per_eur: Optional[Mapping[str, Decimal]] = None,
) -> str:
    """薪条上的一行。午休期间是「休息中」，其余是「你已工作」加三字码、符号和金额。

    金额按上班时钟走过的可计时间，不按卡片实际显示的秒数。
    """
    if _resting(settings, moment):
        return "休息中"
    amount = accrued(settings, moment)
    shown, currency = project(amount, settings.unit, settings.display, per_eur)
    return f"你已工作 {currency}{SYMBOLS[currency]}{_format_amount(shown, currency)}"


def format_duration(seconds: int) -> str:
    """可计秒数写成时、分、秒。不足一小时不写小时，不足一分钟不写分。"""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}小时{minutes:02d}分{secs:02d}秒"
    if minutes:
        return f"{minutes}分{secs:02d}秒"
    return f"{secs}秒"


def accrued(
    settings: PaySettings,
    moment: datetime,
    loafed_seconds: Optional[int] = None,
) -> Decimal:
    """货币单位下的今日累计，不换算、不舍入。

    传入 loafed_seconds 时按卡片实际显示的可计秒数算；不传则按上班时钟走过的可计时间。
    """
    total = _payable_seconds(settings)
    daily = daily_pay(settings)
    if total <= 0 or daily <= 0:
        return Decimal(0)
    if loafed_seconds is None:
        elapsed = min(_elapsed_payable(settings, moment), total)
    else:
        elapsed = min(max(0, int(loafed_seconds)), total)
    if elapsed <= 0:
        return Decimal(0)
    if elapsed >= total:
        return daily
    return daily * Decimal(elapsed) / Decimal(total)


def advance_watch(
    watch: LoafWatch,
    settings: PaySettings,
    moment: datetime,
    watching: bool,
) -> LoafWatch:
    """把上次采样到现在这段可计秒数记上。watching 为假时暂停，再显示不补藏起的那段。"""
    day = moment.date().isoformat()
    now = _second(moment)
    loafed = watch.loafed_seconds
    last = watch.last_open
    if watch.day != day:
        loafed = 0
        last = None
    if last is not None:
        loafed += _payable_between(settings, last, now)
    total = _payable_seconds(settings)
    loafed = min(max(0, loafed), total) if total > 0 else 0
    if watching:
        return LoafWatch(day, loafed, now)
    return LoafWatch(day, loafed, None)


def project(
    amount: Decimal,
    unit: str,
    display: str,
    per_eur: Optional[Mapping[str, Decimal]],
) -> tuple[Decimal, str]:
    """换成货币显示。牌价不够时退回货币单位。"""
    if display == unit or display not in CURRENCIES or unit not in CURRENCIES:
        return amount, unit if unit in CURRENCIES else "CNY"
    unit_per = _per_eur(unit, per_eur)
    display_per = _per_eur(display, per_eur)
    if unit_per is None or display_per is None:
        return amount, unit
    return amount * display_per / unit_per, display


def daily_pay(settings: PaySettings) -> Decimal:
    if settings.pay_mode == "monthly":
        return settings.monthly_amount / MONTHLY_DAYS
    return settings.daily_amount


def parse_payday(text: str) -> Optional[int]:
    raw = text.strip()
    if not raw:
        return None
    if not raw.isdigit():
        return None
    day = int(raw)
    if day < 1 or day > 31:
        return None
    return day


def days_until_payday(moment: datetime, payday: Optional[int]) -> Optional[int]:
    if payday is None:
        return None
    today = moment.date()
    this = _payday_on(today.year, today.month, payday)
    if today <= this:
        return (this - today).days
    if today.month == 12:
        year, month = today.year + 1, 1
    else:
        year, month = today.year, today.month + 1
    nxt = _payday_on(year, month, payday)
    return (nxt - today).days


def month_accrued(
    settings: PaySettings,
    moment: datetime,
    closes: Mapping[str, Decimal],
    loafed_seconds: Optional[int] = None,
) -> Decimal:
    today = moment.date().isoformat()
    prefix = moment.strftime("%Y-%m-")
    total = Decimal(0)
    for day, amount in closes.items():
        if day.startswith(prefix) and day != today:
            total += amount
    return total + accrued(settings, moment, loafed_seconds)


def month_span_seconds(
    moment: datetime,
    spans: Mapping[str, int],
    today_seconds: int,
) -> int:
    """本月已冻住的摸鱼秒数，加上今天正在计的秒数。今天的存档不重复加。"""
    today = moment.date().isoformat()
    prefix = moment.strftime("%Y-%m-")
    total = 0
    for day, seconds in spans.items():
        if day.startswith(prefix) and day != today:
            total += max(0, int(seconds))
    return total + max(0, int(today_seconds))


def month_bars(
    moment: datetime,
    daily: Decimal,
    today_work: Decimal,
    today_loaf: Decimal,
    closes: Mapping[str, Decimal],
    loaf_amounts: Mapping[str, Decimal],
) -> tuple[dict[str, object], ...]:
    """本月每一天的柱高，按当前日薪折成比例。今天用现算，之后的日子是空的。"""
    today = moment.date()
    prefix = today.strftime("%Y-%m-")
    rows: list[dict[str, object]] = []
    for day in range(1, month_days(moment) + 1):
        current = date(today.year, today.month, day)
        future = current > today
        if future:
            work, loaf = Decimal(0), Decimal(0)
        elif current == today:
            work, loaf = today_work, today_loaf
        else:
            key = f"{prefix}{day:02d}"
            work = closes.get(key, Decimal(0))
            loaf = loaf_amounts.get(key, Decimal(0))
        rows.append(
            {
                "day": day,
                "work": _fraction(work, daily),
                "loaf": _fraction(loaf, daily),
                "future": future,
                "today": current == today,
            }
        )
    return tuple(rows)


def month_span_pay(
    settings: PaySettings,
    moment: datetime,
    amounts: Mapping[str, Decimal],
    today_seconds: int,
) -> Decimal:
    """本月已冻住的摸鱼金额，加上今天按卡片显示秒数现算的一笔。"""
    today = moment.date().isoformat()
    prefix = moment.strftime("%Y-%m-")
    total = Decimal(0)
    for day, amount in amounts.items():
        if day.startswith(prefix) and day != today:
            total += amount
    return total + accrued(settings, moment, today_seconds)


def cn_workday(day: date) -> bool:
    """Mainland China workday: weekdays minus holidays, plus 调休."""
    try:
        return bool(is_workday(day))
    except NotImplementedError:
        return day.weekday() < 5


def remaining_workdays(moment: datetime) -> int:
    last = calendar.monthrange(moment.year, moment.month)[1]
    return sum(
        1
        for day in range(moment.day + 1, last + 1)
        if cn_workday(date(moment.year, moment.month, day))
    )


def month_remaining(
    settings: PaySettings,
    moment: datetime,
    loafed_seconds: Optional[int] = None,
) -> Decimal:
    daily = daily_pay(settings)
    unfinished = Decimal(0)
    if cn_workday(moment.date()):
        unfinished = daily - accrued(settings, moment, loafed_seconds)
        if unfinished < 0:
            unfinished = Decimal(0)
    return unfinished + daily * remaining_workdays(moment)


def month_days(moment: datetime) -> int:
    return calendar.monthrange(moment.year, moment.month)[1]


def month_elapsed_days(settings: PaySettings, moment: datetime) -> Decimal:
    prior = Decimal(moment.day - 1)
    total = _payable_seconds(settings)
    if total <= 0:
        return prior
    return prior + Decimal(_elapsed_payable(settings, moment)) / Decimal(total)


def work_progress(settings: PaySettings, moment: datetime) -> Decimal:
    total = _payable_seconds(settings)
    if total <= 0:
        return Decimal(0)
    elapsed = _elapsed_payable(settings, moment)
    if elapsed >= total:
        return Decimal(1)
    return Decimal(elapsed) / Decimal(total)


def shift_phase(settings: PaySettings, moment: datetime) -> str:
    work = _work(settings)
    if work is None:
        return "idle"
    now = _second(moment)
    if now < work[0] * 60:
        return "before"
    if now >= work[1] * 60:
        return "after"
    if _resting(settings, moment):
        return "lunch"
    return "work"


def seconds_until_off(settings: PaySettings, moment: datetime) -> int:
    work = _work(settings)
    if work is None:
        return 0
    return max(0, work[1] * 60 - _second(moment))


def work_hours(settings: PaySettings) -> Decimal:
    total = _payable_seconds(settings)
    if total <= 0:
        return Decimal(0)
    return Decimal(total) / Decimal(3600)


def per_minute(settings: PaySettings) -> Decimal:
    daily = daily_pay(settings)
    seconds = _payable_seconds(settings)
    if daily <= 0 or seconds <= 0:
        return Decimal(0)
    return daily * Decimal(60) / Decimal(seconds)


def per_second(settings: PaySettings) -> Decimal:
    daily = daily_pay(settings)
    seconds = _payable_seconds(settings)
    if daily <= 0 or seconds <= 0:
        return Decimal(0)
    return daily / Decimal(seconds)


def buyable(amount: Decimal, price: Decimal) -> Decimal:
    if price <= 0:
        return Decimal(0)
    return amount / price


def format_buyable(count: Decimal) -> str:
    """Cups of coffee keep two decimals; a Horch keeps enough digits to stay visible."""
    if count <= 0:
        return "0"
    if count >= Decimal("0.01"):
        quantized = count.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        quantized = count.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
        if quantized == 0:
            return "<0.00000001"
    text = format(quantized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def minutes_for_price(settings: PaySettings, price: Decimal) -> Decimal:
    daily = daily_pay(settings)
    seconds = _payable_seconds(settings)
    if daily <= 0 or seconds <= 0 or price <= 0:
        return Decimal(0)
    return price / daily * Decimal(seconds) / Decimal(60)


def shown_good(goods: tuple[Good, ...]) -> Optional[Good]:
    for item in goods:
        if item.shown:
            return item
    return None


def parse_good(
    key: str,
    name: str,
    price_text: str,
    unit_label: str,
    currency: str,
    shown: bool,
) -> Optional[Good]:
    title = name.strip()
    label = unit_label.strip()
    if not key.strip() or not title or not label:
        return None
    price = parse_amount(price_text, currency)
    if price is None or price <= 0:
        return None
    return Good(key.strip(), title, price, label, shown)


def format_amount(amount: Decimal, currency: str) -> str:
    return _format_amount(amount, currency)


def money_label(
    amount: Decimal,
    unit: str,
    display: str,
    per_eur: Optional[Mapping[str, Decimal]] = None,
) -> str:
    shown, currency = project(amount, unit, display, per_eur)
    return f"{SYMBOLS[currency]}{format_amount(shown, currency)}"


def needs_rates(
    unit: str,
    display: str,
    per_eur: Optional[Mapping[str, Decimal]],
) -> bool:
    """货币显示还缺对欧元的牌价。"""
    if display == unit or display not in CURRENCIES or unit not in CURRENCIES:
        return False
    return _per_eur(unit, per_eur) is None or _per_eur(display, per_eur) is None


def _payday_on(year: int, month: int, payday: int) -> date:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(payday, last))


def _work(settings: PaySettings) -> Optional[tuple[int, int]]:
    start = settings.work_start
    end = settings.work_end
    if start is None or end is None or start >= end:
        return None
    return start, end


def _lunch(settings: PaySettings) -> Optional[tuple[int, int]]:
    work = _work(settings)
    if work is None:
        return None
    start = settings.lunch_start
    end = settings.lunch_end
    if start is None or end is None or start >= end:
        return None
    if start < work[0] or end > work[1]:
        return None
    return start, end


def _payable_seconds(settings: PaySettings) -> int:
    work = _work(settings)
    if work is None:
        return 0
    span = (work[1] - work[0]) * 60
    lunch = _lunch(settings)
    if lunch is None:
        return span
    return span - (lunch[1] - lunch[0]) * 60


def _elapsed_payable(settings: PaySettings, moment: datetime) -> int:
    return _elapsed_at(settings, _second(moment))


def _elapsed_at(settings: PaySettings, now: int) -> int:
    work = _work(settings)
    if work is None:
        return 0
    start = work[0] * 60
    end = work[1] * 60
    if now <= start:
        return 0
    elapsed = min(now, end) - start
    lunch = _lunch(settings)
    if lunch is not None:
        lunch_start = lunch[0] * 60
        cut = min(now, end, lunch[1] * 60)
        if cut > lunch_start:
            elapsed -= cut - lunch_start
    return max(0, elapsed)


def _payable_between(settings: PaySettings, start: int, end: int) -> int:
    if end <= start:
        return 0
    return max(0, _elapsed_at(settings, end) - _elapsed_at(settings, start))


def _resting(settings: PaySettings, moment: datetime) -> bool:
    work = _work(settings)
    lunch = _lunch(settings)
    if work is None or lunch is None:
        return False
    now = _second(moment)
    if now < work[0] * 60 or now >= work[1] * 60:
        return False
    return lunch[0] * 60 <= now < lunch[1] * 60


def _accepted_lunch(
    work_start: int,
    work_end: int,
    start_text: str,
    end_text: str,
) -> Optional[tuple[int, int]]:
    if not start_text.strip() and not end_text.strip():
        return None
    start = parse_clock(start_text)
    end = parse_clock(end_text)
    if start is None or end is None or start >= end:
        return None
    if start < work_start or end > work_end:
        return None
    return start, end


def _per_eur(currency: str, per_eur: Optional[Mapping[str, Decimal]]) -> Optional[Decimal]:
    if currency == "EUR":
        return Decimal(1)
    if not per_eur or currency not in per_eur:
        return None
    rate = per_eur[currency]
    if rate <= 0:
        return None
    return rate


def _format_amount(amount: Decimal, currency: str) -> str:
    quantum = Decimal(1) if currency in ZERO_DECIMAL else Decimal("0.01")
    rounded = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    if currency in ZERO_DECIMAL:
        return str(int(rounded))
    return f"{rounded:.2f}"


def _fraction(amount: Decimal, daily: Decimal) -> float:
    if daily <= 0 or amount <= 0:
        return 0.0
    return float(amount / daily)


def _second(moment: datetime) -> int:
    return moment.hour * 3600 + moment.minute * 60 + moment.second
