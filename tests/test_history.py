import json
import sqlite3
import sys

import pytest

from aura_mind.cli.main import main
from aura_mind.history import History
from aura_mind.mcp.server import history_server


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "sample.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript("""
        create table chats(id,source,title);
        insert into chats values ('a','fiction','Ink'),('b','fiction','Hidden');
        create table messages(chat,mid,role,at,phase,text);
        create view transcripts as select rowid seq,* from messages;
        insert into messages values ('b','2','user','2020','main','hidden');
        """)
        db.execute(
            "insert into messages values ('a','1','user','2020','main',?)",
            ("ink" * 5000,),
        )
    db.close()
    scope = tmp_path / "ids.json"
    scope.write_text('["a"]')
    return path, scope


def test_history_scope(sample):
    h = History(*sample)
    assert h.search("hidden") == {"hits": []}
    with pytest.raises(ValueError):
        h.read("b")
    with pytest.raises(sqlite3.OperationalError):
        h._open().execute("create table bad(x)")
    first = h.read("a")
    last = h.read(**first["next"])
    assert last["next"] is None
    assert first["messages"][0]["text"] + last["messages"][0]["text"] == "ink" * 5000
    for bad in [[], ["a", "a"], ["missing"], list(map(str, range(21)))]:
        sample[1].write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            History(*sample)


@pytest.mark.asyncio
async def test_history_interfaces(sample, monkeypatch, capsys):
    server = history_server(History(*sample))
    assert {t.name for t in await server.list_tools()} == {
        "history_search",
        "history_read",
        "history_list",
    }
    for action, args, kwargs in [
        ("search", ["ink"], {"query": "ink"}),
        ("list", [], {}),
        ("read", ["a"], {"chat": "a"}),
    ]:
        monkeypatch.setattr(
            sys, "argv", ["aura", "history", *map(str, sample), action, *args]
        )
        main()
        cli = json.loads(capsys.readouterr().out)
        _, result = await server.call_tool("history_" + action, kwargs)
        assert cli == result
