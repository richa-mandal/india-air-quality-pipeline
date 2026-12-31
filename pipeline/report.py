"""Step 4: turn the finished tables into two charts and a short summary."""

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import config

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
CITIES = {"Delhi": BLUE, "Indore": ORANGE, "Bengaluru": AQUA}
CREDIT = "Data: CPCB, collected by github.com/Vonter/india-cpcb-aqi (ODbL)"


def new_chart(title, ylabel):
    figure, axis = plt.subplots(figsize=(8, 4.2), dpi=150)
    axis.set_title(title, loc="left", fontsize=11.5, color=INK, pad=12)
    axis.set_ylabel(ylabel, color=MUTED)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.grid(axis="y", color=GRID, linewidth=0.8)
    axis.tick_params(colors=MUTED, length=0)
    axis.set_axisbelow(True)
    return figure, axis


def save(figure, name):
    figure.text(0.01, 0.01, CREDIT, fontsize=7, color=MUTED)
    figure.tight_layout(rect=(0, 0.03, 1, 1))
    figure.savefig(config.RESULTS / name)
    plt.close(figure)


def trend_chart(trend):
    first, last = trend.iloc[0], trend.iloc[-1]
    lines = {
        f"Same {int(last.same_stations)} stations every year": ("aqi_same_stations", BLUE),
        "All stations": ("aqi_all_stations", ORANGE),
    }
    figure, axis = new_chart("Part of India's AQI improvement comes from adding cleaner places", "Average AQI, Jan-Nov")
    for label, (column, color) in lines.items():
        change = 100 * (last[column] / first[column] - 1)
        axis.plot(trend.year, trend[column], color=color, linewidth=2, marker="o", markersize=5)
        axis.annotate(f"{label}\n{change:+.0f}% since {int(first.year)}", (last.year, last[column]),
                      xytext=(10, 0), textcoords="offset points", va="center", fontsize=8.5, color=INK)
    axis.set_ylim(0)
    axis.set_xlim(first.year - 0.2, last.year + 2.4)
    axis.set_xticks(trend.year)
    save(figure, "trend.png")


def city_chart(months):
    figure, axis = new_chart("Winter peaks: Delhi stays far above Indore and Bengaluru", "Average AQI per month")
    for city, color in CITIES.items():
        part = months[months.city == city]
        if part.empty:
            continue
        axis.plot(part.month, part.aqi_mean, color=color, linewidth=1.8)
        axis.annotate(city, (part.month.iloc[-1], part.aqi_mean.iloc[-1]), xytext=(8, 0),
                      textcoords="offset points", va="center", fontsize=9, color=INK)
    axis.set_ylim(0)
    axis.margins(x=0.09)
    save(figure, "cities.png")


def report():
    """Write results/trend.png, results/cities.png and results/summary.md."""
    config.RESULTS.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(config.WAREHOUSE), read_only=True) as connection:
        table = lambda sql: connection.execute(sql).df()
        trend = table("select * from mart_yearly_trend order by year")
        months = table("select * from mart_city_month where month >= '2019-01-01' order by month")
        quality = table("select quality, count(*) as readings from fct_aqi_hourly group by 1 order by 2 desc")
        health = table("select status, count(*) as stations from mart_station_health group by 1 order by 2 desc")
        size = table(
            """select count(*) as readings, count(distinct station_id) as stations,
                      min(reading_date)::varchar as first, max(reading_date)::varchar as last
               from fct_aqi_hourly"""
        ).iloc[0]
        worst = table(
            """with latest as (select max(month) as m from mart_city_month)
               select city, state, round(avg(aqi_mean))::int as aqi, sum(poor_days)::int as poor_days
               from mart_city_month, latest
               where month > latest.m - interval 12 month
               group by city, state having sum(days_reported) >= 300
               order by avg(aqi_mean) desc limit 5"""
        )

    if len(trend) > 1 and trend.same_stations.iloc[-1] > 0:
        trend_chart(trend)
    city_chart(months)

    def markdown(frame):
        head = "| " + " | ".join(frame.columns) + " |\n|" + "---|" * len(frame.columns) + "\n"
        cells = lambda row: (f"{v:,}" if isinstance(v, int) else str(v) for v in row)
        return head + "\n".join("| " + " | ".join(cells(row)) + " |" for row in frame.itertuples(index=False))

    summary = f"""# Latest run

{int(size.readings):,} hourly readings from {int(size.stations)} stations, {size["first"]} to {size["last"]}.

## Reading quality

{markdown(quality)}

## Station health, last 90 days

{markdown(health)}

## Most polluted cities, last 12 months

{markdown(worst)}

{CREDIT}
"""
    (config.RESULTS / "summary.md").write_text(summary)
    print(f"report: wrote {config.RESULTS}")


if __name__ == "__main__":
    report()
