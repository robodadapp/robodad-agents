"""Growth Analyst: reads social metrics and designs next week's experiment.

Pattern shown: *the model reasons, code does the maths*. The agent never
estimates a number in its head. It asks for grouped stats from a tool, then
writes a one-variable experiment brief that a validator checks for rigour.
"""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from pathlib import Path

from ..core import Agent, Tool, ToolError
from ..core.llm import last_tool_results, text, tool_use
from ._common import DATA, output_dir

DEFAULT_CSV = DATA / "sample_tiktok_metrics.csv"

SYSTEM = """You are RoboDad's growth analyst. RoboDad posts short videos and carousels daily
on TikTok and wants more teens (13+) and their parents to find the app.

How you work:
1. load_metrics to see what data exists.
2. Use group_stats to compare formats, hooks and posting times. Never calculate numbers yourself.
   Be honest about small samples: under 5 posts per group is a hint, not proof.
3. Design ONE experiment for next week that changes ONE variable and keeps the rest fixed.
4. Finish with save_brief. If it rejects the brief, fix it and save again.
Plain English. Short. No hype.
"""

METRICS = ("engagement_rate", "views", "follows_per_1k_views", "shares_per_1k_views")


def _rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("post_hour", "views", "likes", "comments", "shares", "saves", "follows"):
            r[k] = int(r[k])
        r["time_slot"] = "morning" if r["post_hour"] < 11 else "midday" if r["post_hour"] < 17 else "evening"
    return rows


def make_tools(csv_path: Path):
    rows = _rows(csv_path)

    def load_metrics() -> dict:
        return {
            "file": csv_path.name,
            "posts": len(rows),
            "from": rows[0]["date"],
            "to": rows[-1]["date"],
            "group_by_options": ["format", "hook_type", "weekday", "time_slot"],
            "metric_options": list(METRICS),
        }

    def group_stats(group_by: str, metric: str = "engagement_rate") -> dict:
        if group_by not in ("format", "hook_type", "weekday", "time_slot"):
            raise ToolError(f"can't group by {group_by}")
        if metric not in METRICS:
            raise ToolError(f"unknown metric {metric}; use one of {METRICS}")
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            groups[r[group_by]].append(r)
        out = []
        for g, rs in groups.items():
            views = sum(r["views"] for r in rs)
            eng = sum(r["likes"] + r["comments"] + r["shares"] + r["saves"] for r in rs)
            vals = {
                "engagement_rate": round(100 * eng / views, 2),
                "views": round(views / len(rs)),
                "follows_per_1k_views": round(1000 * sum(r["follows"] for r in rs) / views, 2),
                "shares_per_1k_views": round(1000 * sum(r["shares"] for r in rs) / views, 2),
            }
            out.append({group_by: g, "posts": len(rs), metric: vals[metric],
                        "small_sample": len(rs) < 5})
        out.sort(key=lambda x: x[metric], reverse=True)
        unit = "%" if metric == "engagement_rate" else ("avg per post" if metric == "views" else "")
        return {"group_by": group_by, "metric": metric, "unit": unit, "ranked": out}

    def save_brief(title: str, finding: str, hypothesis: str, change: str,
                   keep_fixed: list[str], success_metric: str, target: str, schedule: list[str]) -> dict:
        problems = []
        if len(keep_fixed) < 2:
            problems.append("list at least 2 things kept fixed, so the result means something")
        if success_metric not in METRICS:
            problems.append(f"success_metric must be one of {METRICS}")
        if len(schedule) < 5:
            problems.append("schedule at least 5 posts so there's enough data")
        if " and " in change.lower() and "," in change:
            problems.append("change looks like more than one variable; change one thing only")
        if problems:
            raise ToolError("; ".join(problems))
        md = (f"# {title}\n\n**What the data says:** {finding}\n\n**Hypothesis:** {hypothesis}\n\n"
              f"**Change (one variable):** {change}\n\n**Keep fixed:** " + ", ".join(keep_fixed) +
              f"\n\n**Success metric:** {success_metric}, target {target}\n\n**Schedule:**\n" +
              "\n".join(f"- {s}" for s in schedule) + "\n")
        path = output_dir() / "experiment-brief.md"
        path.write_text(md)
        return {"saved": str(path)}

    str_ = {"type": "string"}
    arr = {"type": "array", "items": {"type": "string"}}
    return [
        Tool("load_metrics", "Describe the metrics file: how many posts, dates, and what you can group by.",
             {"type": "object", "properties": {}}, load_metrics),
        Tool("group_stats", "Rank groups of posts by a metric. Computed in code from the CSV.",
             {"type": "object", "properties": {
                 "group_by": {"type": "string", "enum": ["format", "hook_type", "weekday", "time_slot"]},
                 "metric": {"type": "string", "enum": list(METRICS)}}, "required": ["group_by"]},
             group_stats),
        Tool("save_brief", "Validate and save next week's one-variable experiment brief.",
             {"type": "object", "properties": {
                 "title": str_, "finding": str_, "hypothesis": str_, "change": str_,
                 "keep_fixed": arr, "success_metric": {"type": "string", "enum": list(METRICS)},
                 "target": str_, "schedule": arr},
              "required": ["title", "finding", "hypothesis", "change", "keep_fixed",
                           "success_metric", "target", "schedule"]},
             save_brief),
    ]


def build(client, model, trace=None, live=False, csv_path: Path | None = None) -> Agent:
    path = Path(csv_path or os.environ.get("ROBODAD_METRICS_CSV", DEFAULT_CSV))
    return Agent("growth-analyst", SYSTEM, make_tools(path), client, model, trace=trace)


DEFAULT_PROMPT = "Look at the last four weeks of TikTok posts and plan next week's experiment."


# ------------------------------------------------------------- offline script
def _brief_from_results(msgs):
    """Write the brief from the numbers the tools actually returned."""
    fmt, slot = (json.loads(r) for r in last_tool_results(msgs))
    best, second = fmt["ranked"][0], fmt["ranked"][1]
    best_slot = slot["ranked"][0]
    alt = second["format"]
    per_week = round(best["posts"] / 4)
    finding = (f"{best['format']} leads on follows ({best['follows_per_1k_views']} per 1k views, "
               f"{best['posts']} posts) ahead of {second['format']} ({second['follows_per_1k_views']}). "
               f"{best_slot['time_slot'].capitalize()} posts get the most views "
               f"({best_slot['views']} on average). Four weeks of data, so treat this as a strong hint.")
    return [text("The numbers point one way. Writing the brief."), tool_use(
        "save_brief",
        title=f"Week of 14 Dec: more {best['format']}, same time slot",
        finding=finding,
        hypothesis=(f"Posting {best['format']} 5 times a week instead of about {per_week} "
                    "raises follows per 1k views across the week."),
        change=f"Swap the format mix to 5x {best['format']} out of 7 posts",
        keep_fixed=[f"posting time ({best_slot['time_slot']})", "hook style (question)", "hashtags", "length"],
        success_metric="follows_per_1k_views",
        target=f"at least {round(best['follows_per_1k_views'] * 0.9, 2)} across the week",
        schedule=[f"{d}: {best['format'] if d not in ('Wed', 'Sat') else alt}"
                  for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")],
    )]


def offline_script():
    return [
        [tool_use("load_metrics")],
        [text("28 posts over four weeks. Comparing formats on follows, and time slots on views."),
         tool_use("group_stats", group_by="format", metric="follows_per_1k_views"),
         tool_use("group_stats", group_by="time_slot", metric="views")],
        _brief_from_results,
        lambda msgs: [text("Brief saved to " + json.loads(last_tool_results(msgs)[0])["saved"] +
                           ". One change next week, everything else held still, judged on follows per 1k views.")],
    ]
