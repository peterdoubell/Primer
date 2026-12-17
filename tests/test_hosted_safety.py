"""Hosted deployment safeguards that do not depend on live infrastructure."""

import pytest
from fastapi.testclient import TestClient

import primer.server as srv
from primer.learner import LearnerStore
from primer.wiki import WikiService


@pytest.fixture(autouse=True)
def isolated_stores(tmp_path, monkeypatch):
    """Never let an app lifespan in this module touch the reader's real DB."""
    db_path = str(tmp_path / "primer.db")
    monkeypatch.setattr(srv, "learner", LearnerStore(db_path))
    monkeypatch.setattr(srv, "wiki", WikiService(db_path))
    monkeypatch.setattr(srv, "BACKUP_DIR", str(tmp_path / "backups"))
    # Capture a no-op as the thread target.  Merely swapping the stores is not
    # enough: the real maintenance thread can outlive fixture teardown and
    # look the module globals up again after they have been restored.
    monkeypatch.setattr(srv, "_maintenance_loop", lambda *_args: None)
    yield


def test_vercel_fails_closed_without_an_access_password(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)

    with TestClient(srv.app) as client:
        assert client.get("/healthz").status_code == 200
        response = client.get("/")

    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"


def test_brand_assets_are_public_without_opening_the_private_app(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")

    expected_types = {
        "/app/favicon.ico": "image/",
        "/app/favicon-32x32.png": "image/png",
        "/app/apple-touch-icon.png": "image/png",
        "/app/icon-192.png": "image/png",
        "/app/icon-512.png": "image/png",
        "/app/icon-1024.png": "image/png",
    }
    with TestClient(srv.app) as client:
        assets = {path: client.get(path) for path in expected_types}
        manifest = client.get("/app/manifest.webmanifest")
        private_script = client.get("/app/app.js")

    for path, response in assets.items():
        assert response.status_code == 200, path
        assert response.headers["content-type"].startswith(expected_types[path])
    assert manifest.status_code == 200
    assert manifest.json()["short_name"] == "Primer"
    assert {icon["sizes"] for icon in manifest.json()["icons"]} == {
        "192x192", "512x512",
    }
    assert private_script.status_code == 401


def test_health_exemption_cannot_be_forged_with_host_header(monkeypatch):
    """CVE-2026-48710 must not turn a protected raw path into /healthz."""
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)

    with TestClient(srv.app) as client:
        response = client.get(
            "/api/state", headers={"host": "example.com/healthz?ignored="})

    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"


def test_hosted_access_password_protects_html_and_api(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, "reader")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "correct horse battery staple")

    with TestClient(srv.app) as client:
        challenge = client.get("/api/state")
        wrong = client.get("/api/state", auth=("reader", "wrong"))
        allowed = client.get(
            "/api/state", auth=("reader", "correct horse battery staple"))

    assert challenge.status_code == 401
    assert wrong.status_code == 401
    assert allowed.status_code == 200
    assert allowed.headers["vary"] == "Authorization, Cookie"


def test_mathematics_illustration_dashboard_stays_behind_the_hosted_gate(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, "reader")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")
    path = "/api/curriculum/mathematics/illustrations"

    with TestClient(srv.app) as client:
        denied = client.get(path)
        allowed = client.get(path, auth=("reader", "secret"))

    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.json()["count"] == 59
    assert allowed.headers["vary"] == "Authorization, Cookie"


def test_curriculum_visual_gallery_stays_behind_the_hosted_gate(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, "reader")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")
    path = "/api/curriculum/visuals"

    with TestClient(srv.app) as client:
        denied = client.get(path)
        allowed = client.get(path, auth=("reader", "secret"))

    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.json()["counts"] == {
        "lessons": 558, "illustrations": 561,
        "models": 854, "items": 1415,  # Includes the computational-linguistics studio.
    }
    assert [(item['lesson_id'], item['media_id']) for item in allowed.json()['items']
            if item.get('renderer') == 'fluids-concept-lab'] == [
        ('phys.4.fluids', 'explore-fluid-forces-and-flow')]
    assert [(item['lesson_id'], item['media_id']) for item in allowed.json()['items']
            if item.get('renderer') == 'linear-algebra-lab'] == [
        ('math.4.linalg', 'explore-linear-maps-and-kernels')]
    assert [(item['lesson_id'], item['media_id']) for item in allowed.json()['items']
            if item.get('renderer') == 'math-systems-lab'] == [
        ('math.3.systems', 'math.3.systems.general-form.model')]
    assert allowed.headers["vary"] == "Authorization, Cookie"


def test_challenge_never_asks_the_browser_to_draw_its_own_dialog(monkeypatch):
    """WWW-Authenticate is what summons the unstyleable native credential box."""
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")

    with TestClient(srv.app) as client:
        api = client.get("/api/state")
        page = client.get("/", headers={"accept": "text/html"},
                          follow_redirects=False)

    assert "www-authenticate" not in api.headers
    assert "www-authenticate" not in page.headers


def test_a_locked_out_reader_is_sent_to_the_books_own_sign_in(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")

    with TestClient(srv.app) as client:
        redirect = client.get("/api/curriculum", headers={"accept": "text/html"},
                              follow_redirects=False)
        page = client.get(srv.SIGN_IN_PATH)

    assert redirect.status_code == 303
    assert redirect.headers["location"] == "/sign-in?next=/api/curriculum"
    assert page.status_code == 200
    assert "The Primer" in page.text
    assert "Who is reading?" in page.text

def test_a_forged_cookie_does_not_open_the_book(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")

    with TestClient(srv.app) as client:
        client.cookies.set(srv.ACCESS_COOKIE, "0" * 64)
        client.cookies.set(srv.READER_COOKIE, "0" * 32)
        response = client.get("/api/state")

    assert response.status_code == 401

def test_hosted_access_rejects_non_ascii_credentials_without_crashing(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, "reader")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "secret")

    with TestClient(srv.app) as client:
        response = client.get("/api/state", auth=("réader", "secret"))

    assert response.status_code == 401


def test_local_install_remains_password_free(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)

    with TestClient(srv.app) as client:
        assert client.get("/api/state").status_code == 200


def test_turso_reports_managed_remote_backup_status(monkeypatch):
    monkeypatch.setenv(srv.store.URL_ENV, "libsql://example.turso.io")

    status = srv.backup_status()

    assert status["mode"] == "managed_remote"
    assert status["off_disk"] is True
    assert status["dir"] is None
    assert "Turso" in status["advice"]


def test_remote_maintenance_skips_local_online_backup(monkeypatch):
    calls = []

    class Learner:
        def get_profile(self):
            return {"id": 1}

        def backup(self, *_args, **_kwargs):
            calls.append("backup")

        def prune(self):
            calls.append("prune")

    monkeypatch.setattr(srv, "learner", Learner())
    monkeypatch.setattr(srv.store, "using_turso", lambda: True)

    srv._run_maintenance_once()

    assert calls == ["prune"]


def test_safe_next_is_constructed_not_checked():
    """The bounce target is rebuilt from an allowlist, character by character.

    Checking a string and passing the original through leaves everything the
    check forgot; a constructed value contains nothing but what the allowlist
    admits, in any context it is later pasted into — the form's hidden field,
    the redirect header, or anywhere a future refactor moves it. This is also
    what lets static analysis see the sanitisation instead of being asked to
    take html.escape on faith (CodeQL flagged both sinks on the checked-and-
    passed-through version).
    """
    from primer.server import _safe_next

    # Hostile shapes are refused outright — never laundered into a cleaned
    # residue that still half-honours the attacker's aim.
    assert _safe_next("//evil.com") == "/"
    assert _safe_next("https://evil.com") == "/"
    assert _safe_next("/a b\"<script>alert(1)</script>") == "/"
    assert _safe_next("/x\r\nSet-Cookie: a=b") == "/"
    assert _safe_next("/\\/evil.com") == "/"
    assert _safe_next("///nested") == "/"
    # Everything a legitimate deep link needs survives.
    assert _safe_next("/#atlas") == "/#atlas"
    assert _safe_next("/api/today?x=1&y=2") == "/api/today?x=1&y=2"
    assert _safe_next("/%23atlas") == "/%23atlas"
    # No output ever carries a quote, an angle bracket, a control character,
    # a backslash, or a colon — by construction.
    for raw in ("/'\"<>&;:\\\x00\x1f", "/ok:8080/x", "/java\tscript:alert(1)"):
        out = _safe_next(raw)
        assert not any(c in out for c in "'\"<>:\\\r\n\t\x00"), (raw, out)

def test_another_origins_page_cannot_drive_this_book(tmp_path):
    """The book answers its own pages, not whatever else the reader has open.

    Every state-changing route here is a plain same-site call with no token —
    right for a local book, and it means any page in another tab could drive
    this API through the reader's own browser: read the whole profile from
    GET /api/state, re-open a settled placement with recheck=true, spend quiz
    items. On 127.0.0.1 the way in is DNS rebinding; on the hosted copy it is
    an ordinary cross-origin page. Nothing looked at where a request came from.

    An absent header still passes: curl, this test client and older browsers
    send none, and a guard that cannot tell them from an attacker must not
    pretend otherwise.
    """
    import primer.server as srv
    from primer.learner import LearnerStore
    from primer.wiki import WikiService
    from fastapi.testclient import TestClient

    orig = srv.learner, srv.wiki, srv.BACKUP_DIR
    try:
        db = str(tmp_path / "test.db")
        srv.learner = LearnerStore(db)
        srv.wiki = WikiService(db)
        srv.BACKUP_DIR = str(tmp_path / "backups")
        with TestClient(srv.app) as c:
            c.post("/api/profile", json={
                "name": "Ada", "age": 11, "hours_per_week": 6,
                "breadth": "balanced", "domains": ["math"]})

            assert c.get("/api/state").status_code == 200, "no header must still work"
            for site in ("same-origin", "none"):
                r = c.get("/api/state", headers={"Sec-Fetch-Site": site})
                assert r.status_code == 200, "%s is the book talking to itself" % site
            for site in ("cross-site", "same-site"):
                r = c.get("/api/state", headers={"Sec-Fetch-Site": site})
                assert r.status_code == 403, "%s reached the record" % site
                w = c.post("/api/profile/settings", json={"theme": "dark"},
                           headers={"Sec-Fetch-Site": site})
                assert w.status_code == 403, "%s wrote to the record" % site

            # The book's own pages are not API routes and must keep loading.
            assert c.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200
    finally:
        srv.learner, srv.wiki, srv.BACKUP_DIR = orig

def test_hosted_source_media_redirects_only_after_access_gate(monkeypatch):
    monkeypatch.setenv('VERCEL', '1')
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, 'reader')
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, 'secret')
    paths = [
        '/app/anatomy/msk-atlas/meshes/example.bin',
        '/app/anatomy/msk-mri-knee/example.bin.gz',
        '/app/anatomy/liu-lumbosacral-sub03/cord-open-envelope.bin.gz',
        '/app/anatomy/verse521/verse521-t1.bin.gz',
        '/app/anatomy/hvsmr2-pat7/hvsmr2-pat7-label7.bin.gz',
        '/app/anatomy/verse521/ct-reference.html',
        '/app/anatomy/ispy1-expert1002/mri-reference.html',
        '/app/anatomy/ispy1-expert1002/ispy1-expert1002-expert-structural-tumour.bin.gz',
        '/app/anatomy/prostate-biopsy0001/mri-reference.html',
        '/app/anatomy/prostate-biopsy0001/prostate-biopsy0001-prostate.bin.gz',
        '/app/anatomy/totalseg-v3-esophagus-s0358/ct-reference.html',
        '/app/anatomy/totalseg-v3-esophagus-s0358/totalseg-v3-esophagus-s0358-esophagus.bin.gz',
        '/app/reference-media/prenatal-development/prenatal-development.gif',
        '/app/reference-media/prenatal-development/day-005.webp',
    ]
    with TestClient(srv.app, follow_redirects=False) as client:
        for path in paths:
            assert client.get(path).status_code == 401
            response = client.get(path, auth=('reader', 'secret'))
            assert response.status_code == 307
            assert response.headers['location'] == path.replace('/app/', '/source-media/', 1)
            assert client.head(path, auth=('reader', 'secret')).status_code == 307
        assert client.get('/app/anatomy/msk-atlas/manifest.json', auth=('reader', 'secret')).status_code == 200
        assert client.get('/app/anatomy/unregistered/missing.bin', auth=('reader', 'secret')).status_code == 404


def test_local_source_media_remains_served_without_cdn(monkeypatch):
    monkeypatch.delenv('VERCEL', raising=False)
    with TestClient(srv.app) as client:
        response = client.get('/app/anatomy/bodyparts3d/FJ1394.bin')
    assert response.status_code == 200
    assert response.content[:4] == b'BP3D'


@pytest.mark.parametrize('method', ['get', 'head'])
@pytest.mark.parametrize('query', [
    'level=T12',
    'level=L5&note=left%26right%3Dvalue&tag=a&tag=b&note=%0D%0ALocation%3A%20https%3A%2F%2Fexample.com',
])
def test_hosted_source_ct_redirect_preserves_encoded_selection(monkeypatch, method, query):
    from urllib.parse import parse_qsl, urlsplit

    monkeypatch.setenv('VERCEL', '1')
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, 'reader')
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, 'secret')
    with TestClient(srv.app, follow_redirects=False) as client:
        response = getattr(client, method)(
            '/app/anatomy/verse521/ct-reference.html?' + query,
            auth=('reader', 'secret'))

    assert response.status_code == 307
    location = response.headers['location']
    target = urlsplit(location)
    assert target.scheme == target.netloc == target.fragment == ''
    assert target.path == '/source-media/anatomy/verse521/ct-reference.html'
    assert parse_qsl(target.query) == parse_qsl(query)
    assert '\r' not in location and '\n' not in location


def test_prenatal_cdn_frames_preserve_local_bytes_manifest_and_query(monkeypatch):
    from pathlib import Path
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, 'reader')
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, 'secret')
    path = '/app/reference-media/prenatal-development/day-005.webp'
    with TestClient(srv.app, follow_redirects=False) as client:
        monkeypatch.delenv('VERCEL', raising=False)
        local = client.get(path, auth=('reader', 'secret'))
        assert local.status_code == 200
        assert local.content == (Path(srv.WEB_DIR) / 'reference-media/prenatal-development/day-005.webp').read_bytes()
        monkeypatch.setenv('VERCEL', '1')
        redirected = client.get(path + '?v=original', auth=('reader', 'secret'))
        assert redirected.status_code == 307
        assert redirected.headers['location'] == '/source-media/reference-media/prenatal-development/day-005.webp?v=original'
        assert client.get('/app/reference-media/prenatal-development/sequence.json', auth=('reader', 'secret')).status_code == 200
        assert client.get('/app/reference-media/prenatal-development/unknown.webp', auth=('reader', 'secret')).status_code == 404


def test_hosted_bundle_excludes_only_cdn_meshes_and_offline_fidelity_files():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / 'vercel.json').read_text())
    excluded = config['builds'][0]['config']['excludeFiles']
    for atlas in ['liu-lumbosacral-sub03', 'verse521']:
        assert atlas in excluded
        assert atlas in config['builds'][1]['src']
    assert 'web/reference-media/prenatal-development/day-*.webp' in excluded
    assert any(b['src'] == 'web/reference-media/prenatal-development/day-*.webp' and b['use'] == '@vercel/static' for b in config['builds'])
    rules = (root / '.vercelignore').read_text().splitlines()
    for name in ['msk-asset-evidence.json', 'msk-structure-requirements.json', 'non-msk-structure-requirements.json', 'radiology-asset-evidence.json']:
        assert 'data/radiology/' + name in rules
    assert 'data/radiology/radiology-open-images.json' not in rules
    assert 'data/radiology/source-anatomy-references.json' not in rules


def test_registered_radiology_images_keep_access_gate_and_exact_local_bytes(monkeypatch):
    import json
    from pathlib import Path
    registry = json.loads((Path(srv.ROOT) / 'data/radiology/radiology-open-images.json').read_text())
    path = registry['ra.ct-cardiovascular-pearls'][0]['src']
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV, 'reader')
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, 'secret')
    with TestClient(srv.app, follow_redirects=False) as client:
        monkeypatch.delenv('VERCEL', raising=False)
        response = client.get(path, auth=('reader', 'secret'))
        assert response.status_code == 200
        assert response.content == (Path(srv.WEB_DIR) / path.removeprefix('/app/')).read_bytes()
        monkeypatch.setenv('VERCEL', '1')
        assert client.get(path).status_code == 401
        response = client.get(path + '?v=original', auth=('reader', 'secret'))
        assert response.status_code == 307
        assert response.headers['location'] == path.replace('/app/', '/source-media/', 1) + '?v=original'
        assert client.get('/app/reference-media/radiology-open/unknown.jpg', auth=('reader', 'secret')).status_code == 404
    config = json.loads((Path(srv.ROOT) / 'vercel.json').read_text())
    assert 'web/reference-media/radiology-open/**/*.{jpg,jpeg,png,webp,gif,pdf}' in config['builds'][0]['config']['excludeFiles']
    assert {'src': 'web/reference-media/radiology-open/**', 'use': '@vercel/static'} in config['builds']


def test_registered_motion_keeps_reader_gate_ranges_and_CDN_contract(monkeypatch):
    import json
    from pathlib import Path
    row=json.loads((Path(srv.ROOT)/'data/radiology/source-motion-references.json').read_text())['ra.swallowing'][0]
    monkeypatch.setenv(srv.ACCESS_USERNAME_ENV,'reader');monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV,'secret')
    with TestClient(srv.app,follow_redirects=False) as client:
        monkeypatch.delenv('VERCEL',raising=False)
        assert client.get(row['src']).status_code==401
        response=client.get(row['src'],auth=('reader','secret'),headers={'Range':'bytes=0-127'})
        assert response.status_code==206
        assert response.content==(Path(srv.WEB_DIR)/row['src'].removeprefix('/app/')).read_bytes()[:128]
        monkeypatch.setenv('VERCEL','1')
        response=client.get(row['src']+'?v=reviewed',auth=('reader','secret'))
        assert response.status_code==307 and response.headers['location']==row['src'].replace('/app/','/source-media/',1)+'?v=reviewed'
        assert client.get('/app/reference-media/radiology-motion/unknown.webm',auth=('reader','secret')).status_code==404
    config=json.loads((Path(srv.ROOT)/'vercel.json').read_text())
    assert {'src':'web/reference-media/radiology-motion/**','use':'@vercel/static'} in config['builds']
