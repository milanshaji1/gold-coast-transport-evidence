"""The MCP server as an assistant sees it: started as a program and asked over stdio."""

import asyncio
import json
import re
import sys
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from transport.client import ALLOWED, call_tools

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "evidence/ai/final-tool-cases.json").read_text())

# What a refusal has to tell the assistant, for every case that should be refused.
REASONS = {
    "T10": "2020–2024",
    "T11": "2020–2024",
    "T12": "2020–2024",
    "T13": "Medical treatment",
    "T14": "end_year",
    "T15": "Medical treatment",
    "T16": "1062_13830",
    "T17": "1062_13830",
    "T18": "top 40",
    "T26": "1–500 characters",
    "T27": "1–500 characters",
    "T28": "1–5",
}


def ask(*calls):
    """The server's answer to each call: its data, or the text of its refusal."""
    batches = [calls[i : i + 6] for i in range(0, len(calls), 6)]

    async def run():
        return await asyncio.gather(*(call_tools(batch) for batch in batches))

    answers = []
    for call in (call for batch in asyncio.run(run()) for call in batch["calls"]):
        response = call["response"]
        text = response["content"][0]["text"]
        answers.append(text if response["is_error"] else json.loads(text))
    return answers


def test_every_refusal_says_why():
    refused = [case for case in CASES if case["expected"].get("error")]
    assert {case["id"] for case in refused} == set(REASONS)
    for case, answer in zip(refused, ask(*(case["request"] for case in refused)), strict=True):
        assert isinstance(answer, str) and REASONS[case["id"]] in answer, (case["id"], answer)


@pytest.fixture(scope="module")
def answers():
    names = {
        "scores": ("shortlist_scores", {}),
        "all": ("shortlist", {}),
        "council": ("shortlist", {"roads": "council"}),
        "state": ("shortlist", {"roads": "state"}),
        "area": ("inspect_area", {"cell_id": "1062_13830"}),
        "top 40": ("shortlist_scores", {"size": 40}),
    }
    calls = [{"name": name, "arguments": arguments} for name, arguments in names.values()]
    return dict(zip(names, ask(*calls), strict=True))


def test_an_assistant_can_get_the_main_result(answers):
    rows = {(row["list"], row["period"]): row for row in answers["scores"]["scores"]}
    main = rows["all", "2024"]
    assert (main["caught"], main["serious_crashes"]) == (55, 695)
    assert (rows["all", "2025"]["caught"], rows["all", "2025"]["serious_crashes"]) == (40, 661)
    # thirteen squares tie for the last two places on the council list
    assert rows["council", "2024"]["caught"] == 40
    assert rows["council", "2024"]["if_ties_broke_differently"] == [37, 43]
    assert "by area" in answers["scores"]["how_to_read"]
    assert "preliminary" in answers["scores"]["how_to_read"]
    assert {row["squares"] for row in answers["top 40"]["scores"]} == {40}


def test_an_assistant_can_list_the_squares(answers):
    squares = answers["all"]["squares"]
    assert [square["rank"] for square in squares] == list(range(1, 21))
    assert squares[0]["cell_id"] == "1062_13830"
    assert squares[0]["main_roads"] == ["Pacific Hwy", "Hope Island Rd"]
    assert squares[0]["road_manager"] == "state"
    assert "Helensvale" in squares[0]["suburbs"]


@pytest.mark.parametrize("roads", ["all", "council", "state"])
def test_the_squares_add_up_to_the_scores(answers, roads):
    caught = {
        row["period"]: row["caught"] for row in answers["scores"]["scores"] if row["list"] == roads
    }
    for year in ("2024", "2025"):
        counts = [square["serious_crashes"][year] for square in answers[roads]["squares"]]
        assert sum(counts) == caught[year]


def test_a_square_does_not_report_the_unused_cluster_count(answers):
    # it is 0 in this ranking, which reads as "no clustered crashes here"
    assert answers["area"]["area"]["serious_count"] == 17
    assert "density_count" not in answers["area"]["area"]


def test_the_configuration_in_the_docs_starts_the_server():
    block = re.search(r"```json\n(.+?)```", (ROOT / "docs/mcp-tools.md").read_text(), re.S)[1]
    (config,) = json.loads(block.replace("/path/to/gold-coast-transport-evidence", str(ROOT)))[
        "mcpServers"
    ].values()
    # the docs use the project's .venv, which is not there on every machine
    assert config["command"] == str(ROOT / ".venv/bin/python")
    server = StdioServerParameters(**config | {"command": sys.executable})

    async def tools():
        async with (
            stdio_client(server) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            return (await session.list_tools()).tools

    offered = {tool.name: tool.input_schema for tool in asyncio.run(tools())}
    assert set(offered) == ALLOWED
    # an assistant can see the choices before it asks
    assert "Hospitalisation" in offered["aggregate_stats"]["properties"]["severity"]["enum"]
    assert offered["shortlist"]["properties"]["roads"]["enum"] == ["all", "council", "state"]
