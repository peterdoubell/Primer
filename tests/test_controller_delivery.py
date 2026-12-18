from fastapi.testclient import TestClient
from primer import server


def test_standalone_controller_delivery(monkeypatch):
    monkeypatch.delenv("PRIMER_ACCESS_PASSWORD", raising=False)
    path = "/app/language/spelling-endings/index.html"
    with TestClient(server.app) as client:
        source = client.get(path)
        assert b"gamepad.js" not in source.content
        assert {"Authorization", "Cookie", "Sec-Fetch-Dest"} <= set(source.headers["vary"].split(", "))
        navigation = {"Sec-Fetch-Dest": "document"}
        page = client.get(path, headers=navigation)
        assert page.content.startswith(source.content)
        assert client.get(path, headers={"Sec-Fetch-Dest": "iframe"}).content == page.content
        assert page.status_code == 200
        assert page.headers["vary"] == source.headers["vary"]
        assert page.content.count(b'/app/gamepad.js') == 1
        assert int(client.head(path, headers=navigation).headers['content-length']) == len(page.content)
        sample = client.get(path, headers={'Range': 'bytes=0-9'})
        assert sample.status_code == 206 and sample.content == page.content[:10]
        assert client.get('/').content.count(b'/app/gamepad.js') == 1
        monkeypatch.setenv("PRIMER_ACCESS_PASSWORD", "test-only")
        assert client.get('/app/gamepad.js').status_code == 200
        assert b'/app/gamepad.js' in client.get('/sign-in').content
