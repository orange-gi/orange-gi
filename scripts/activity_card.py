"""Render the published Codex summary and daily activity as standalone SVGs."""

from datetime import date, timedelta
from html import escape

WIDTH = 736
MOBILE_WIDTH = 340
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,PingFang SC,Microsoft YaHei,sans-serif"
LEVELS = ("l1", "l2", "l3", "l4")


def token_count(number):
    for unit, divisor in (("亿", 100_000_000), ("万", 10_000)):
        if number >= divisor:
            return f"{number / divisor:.1f}".rstrip("0").rstrip(".") + unit
    return f"{number:,}"


def duration(seconds):
    parts = []
    for unit, size in (("天", 86_400), ("小时", 3_600), ("分钟", 60), ("秒", 1)):
        count, seconds = divmod(seconds, size)
        if count:
            parts.append(f"{count} {unit}")
    return " ".join(parts[:2]) or "0 秒"


def day_count(number):
    return f"{number:,} 天"


def svg_header(title, description, height, width=WIDTH):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="desc">{escape(description)}</desc>',
    ]


def render_summary(summary, *, mobile=False):
    metrics = (
        ("lifetimeTokens", "累计 Token 数", token_count, "Token"),
        ("peakDailyTokens", "单日 Token 峰值", token_count, "Token"),
        ("longestRunningTurnSec", "最长任务用时", duration, "秒"),
        ("longestStreakDays", "最长连续天数", day_count, "天"),
        ("currentStreakDays", "当前连续天数", day_count, "天"),
    )
    description = "；".join(
        f"{label} {summary[key]:,} {unit}" if key in summary else f"{label}未提供"
        for key, label, _, unit in metrics
    )
    width = MOBILE_WIDTH if mobile else WIDTH
    rows = (metrics[:3], metrics[3:]) if mobile else (metrics,)
    row_height = 63
    height = row_height * len(rows)
    elements = svg_header("Codex 官方使用统计", description, height, width)
    elements.extend([
        f'<style>text{{font-family:{FONT};fill:#1f2328}}.caption{{fill:#63676c}}.frame{{fill:#fff;stroke:#e8e8e8}}.divider{{stroke:#ededed}}',
        '@media(prefers-color-scheme:dark){text{fill:#f0f3f6}.caption{fill:#aab1ba}.frame{fill:#0d1117;stroke:#30363d}.divider{stroke:#262c35}}</style>',
        f'<rect class="frame" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="16"/>',
    ])
    for row_index, row in enumerate(rows):
        top = row_index * row_height
        column = width / len(row)
        if row_index:
            elements.append(f'<path class="divider" d="M13 {top}h{width - 26}"/>')
        for index, (key, label, formatter, unit) in enumerate(row):
            if index:
                divider = index * column
                elements.append(f'<path class="divider" d="M{divider:.1f} {top + 13}v37"/>')
            value = summary.get(key)
            shown = formatter(value) if value is not None else "—"
            detail = f"{label} {value:,} {unit}" if value is not None else f"{label}未提供"
            center = (index + .5) * column
            elements.extend([
                f'<g><title>{escape(detail)}</title>',
                f'<text x="{center:.1f}" y="{top + 27}" text-anchor="middle" font-size="16" font-weight="500">{escape(shown)}</text>',
                f'<text class="caption" x="{center:.1f}" y="{top + 48}" text-anchor="middle" font-size="14">{escape(label)}</text></g>',
            ])
    return "\n".join([*elements, "</svg>"]) + "\n"


def heatmap_start(end, months=12):
    """Find the first day of the earliest displayed month."""
    month_index = end.year * 12 + end.month - months
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def render_grid(days, start, end, week_start, *, width, grid_top, step, peak):
    elements = []
    size = step - 3
    month_y = grid_top + 7 * step + 10
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        value = days.get(day)
        if value is None:
            css, label = "missing", "未报告活动"
        elif value == 0:
            css, label = "zero", "0 Token"
        else:
            css = LEVELS[min(3, value * 4 // peak)]
            label = f"{value:,} Token"
        delta = (day - week_start).days
        x = delta // 7 * step
        y = grid_top + delta % 7 * step
        elements.append(
            f'<rect class="{css}" x="{x:.2f}" y="{y:.2f}" width="{size:.2f}" height="{size:.2f}" rx="3"><title>{day} · {label}</title></rect>'
        )
        if day.day == 1:
            elements.append(
                f'<text class="muted" x="{min(x, width - 26):.2f}" y="{month_y:.2f}" font-size="13">{day.month}月</text>'
            )
    return elements


def render_heatmap(days, end, *, mobile=False):
    """Render official dates in Sunday-start weeks with a shared twelve-month scale."""
    start = heatmap_start(end)
    ranges = [(start, end)]
    if mobile:
        midpoint = heatmap_start(end, months=6)
        ranges = [(start, midpoint - timedelta(days=1)), (midpoint, end)]
    week_starts = [first - timedelta(days=(first.weekday() + 1) % 7) for first, _ in ranges]
    grid_columns = max((last - week).days // 7 + 1 for (_, last), week in zip(ranges, week_starts))
    width = MOBILE_WIDTH if mobile else WIDTH
    step = (width + 3) / grid_columns
    panel_spacing = 7 * step + 30
    month_y = 35 + (len(ranges) - 1) * panel_spacing + 7 * step + 10
    height = int(month_y + 28)
    peak = max((value for day, value in days.items() if start <= day <= end), default=0)
    description = f"{start} 至 {end} 的按日 Token 数。灰格表示未报告活动，带边框的灰格表示官方报告为零。"
    elements = svg_header("Codex Token 活动", description, height, width)
    elements.extend([
        f'<style>text{{font-family:{FONT};fill:#1f2328}}.muted{{fill:#63676c}}.surface{{fill:#fff}}.missing,.zero{{fill:#f0efed}}.zero{{stroke:#a8adb3;stroke-width:1}}',
        '.l1{fill:#c7e3ff}.l2{fill:#68b0fc}.l3{fill:#0580f5}.l4{fill:#034d95}',
        '@media(prefers-color-scheme:dark){text{fill:#f0f3f6}.muted{fill:#aab1ba}.surface{fill:#0d1117}.missing,.zero{fill:#21262d}.zero{stroke:#747d89}.l1{fill:#224a72}.l2{fill:#2775bf}.l3{fill:#3295fa}.l4{fill:#83c4ff}}</style>',
        f'<rect class="surface" width="{width}" height="{height}"/>',
        '<text x="0" y="17" font-size="16" font-weight="600">Token 活动</text>',
        f'<text class="muted" x="{width}" y="17" text-anchor="end" font-size="14">按日</text>',
    ])
    for index, ((first, last), week) in enumerate(zip(ranges, week_starts)):
        elements.extend(render_grid(days, first, last, week, width=width,
                                    grid_top=35 + index * panel_spacing, step=step, peak=peak))
    legend_y = month_y + 22
    elements.extend([
        f'<text class="muted" x="0" y="{legend_y:.2f}" font-size="11">数据截至 {end}</text>',
        f'<text class="muted" x="{width - 101}" y="{legend_y:.2f}" font-size="11">较少</text>',
    ])
    for index, level in enumerate(LEVELS):
        elements.append(
            f'<rect class="{level}" x="{width - 73 + index * 12}" y="{legend_y - 9:.2f}" width="9" height="9" rx="2"/>'
        )
    elements.append(f'<text class="muted" x="{width}" y="{legend_y:.2f}" text-anchor="end" font-size="11">较多</text>')
    return "\n".join([*elements, "</svg>"]) + "\n"
