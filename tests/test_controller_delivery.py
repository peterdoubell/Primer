from fastapi.testclient import TestClient
from primer import server


def test_standalone_controller_delivery(monkeypatch):
    monkeypatch.delenv("PRIMER_ACCESS_PASSWORD", raising=False)
    path = "/app/language/spelling-endings/index.html"
    with TestClient(server.app) as client:
        page = client.get(path)
        assert page.status_code == 200
        assert page.content.count(b'/app/gamepad.js') == 1
        assert int(client.head(path).headers['content-length']) == len(page.content)
        sample = client.get(path, headers={'Range': 'bytes=0-9'})
        assert sample.status_code == 206 and sample.content == page.content[:10]
        assert client.get('/').content.count(b'/app/gamepad.js') == 1
        monkeypatch.setenv("PRIMER_ACCESS_PASSWORD", "test-only")
        assert client.get('/app/gamepad.js').status_code == 200
        assert b'/app/gamepad.js' in client.get('/sign-in').content
