from uuid import UUID
from tests.test_actividad import CHILD, PARENT, headers
from tests.test_policies_persistence import policy


def test_catalogo_incluye_package_real_para_el_agente(client, padre_token):
    data = client.get('/policies/catalogo/apps', headers=headers(padre_token)).json()
    assert len(data) == 10
    assert all('package' in app and app['package'].startswith('com.') for app in data)


def test_update_politica_avisa_cambio_al_hijo_despues_del_commit(client, fake_conn, padre_token, monkeypatch):
    calls = []
    monkeypatch.setattr('app.routers.policies.enviar_push_data', lambda *a: calls.append(a))
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(sleep_enabled=False)]

    response = client.put(f'/policies/{CHILD}', json={'sleep_enabled': False}, headers=headers(padre_token))

    assert response.status_code == 200
    assert calls == [(UUID(CHILD), 'policy_changed')]
    # La push va DESPUES del commit: primero el UPDATE, luego el aviso
    assert fake_conn.committed


def test_bloqueo_avisa_cambio_de_politica_al_hijo(client, fake_conn, padre_token, monkeypatch):
    calls = []
    monkeypatch.setattr('app.routers.policies.enviar_push_data', lambda *a: calls.append(a))
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(blocked_now=True)]

    response = client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(padre_token))

    assert response.status_code == 200
    assert calls == [(UUID(CHILD), 'policy_changed')]


def test_push_fallida_no_rompe_el_endpoint_de_bloqueo(client, fake_conn, padre_token, monkeypatch):
    def boom(*a):
        raise RuntimeError('push caido')
    monkeypatch.setattr('app.routers.policies.enviar_push_data', boom)
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(blocked_now=True)]

    response = client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(padre_token))

    assert response.status_code == 200
    assert response.json()['blocked_now'] is True
