from tests.test_actividad import CHILD, PARENT, headers
from tests.test_policies_persistence import policy


def test_mi_politica_devuelve_politica_con_estado_y_paquetes(client, fake_conn, child_token):
    p = policy(restricted_apps=['1', '8'], available_screen_time_minutes=30, blocked_now=True)
    fake_conn.cursor_obj._results = [{'id': CHILD}, p]
    response = client.get('/actividad/mi-politica', headers=headers(child_token))
    assert response.status_code == 200
    data = response.json()
    assert data['blocked_now'] is True
    assert data['sin_minutos'] is False
    paquetes = {a['package'] for a in data['apps_bloqueadas']}
    assert paquetes == {'com.google.android.youtube', 'com.roblox.client'}
    assert 'FOR UPDATE' in fake_conn.cursor_obj.queries[0][0]
    assert fake_conn.committed


def test_mi_politica_marca_sin_minutos_cuando_saldo_es_cero(client, fake_conn, child_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(available_screen_time_minutes=0)]
    data = client.get('/actividad/mi-politica', headers=headers(child_token)).json()
    assert data['sin_minutos'] is True
    assert data['blocked_now'] is False
    assert data['apps_bloqueadas'] == []


def test_consumo_debita_saldo_atomicamente(client, fake_conn, child_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, {'id': 'evt-1'}, {'available_screen_time_minutes': 15}]
    response = client.post('/actividad/consumo', json={'event_id': 'evt-1', 'minutes': 5}, headers=headers(child_token))
    assert response.status_code == 200
    assert response.json() == {'saldo_minutos': 15, 'sin_minutos': False, 'duplicado': False}
    update_query, update_params = fake_conn.cursor_obj.queries[-1]
    assert 'GREATEST(0' in update_query
    assert update_params == (5, CHILD)
    insert_query, insert_params = fake_conn.cursor_obj.queries[-2]
    assert 'ON CONFLICT (event_id) DO NOTHING' in insert_query
    assert insert_params == (CHILD, 'evt-1', 5)
    assert 'FOR UPDATE' in fake_conn.cursor_obj.queries[0][0]
    assert fake_conn.committed


def test_consumo_con_evento_duplicado_no_vuelve_a_debitar(client, fake_conn, child_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, None, {'available_screen_time_minutes': 15}]
    response = client.post('/actividad/consumo', json={'event_id': 'evt-1', 'minutes': 5}, headers=headers(child_token))
    assert response.status_code == 200
    data = response.json()
    assert data['duplicado'] is True
    assert data['saldo_minutos'] == 15
    assert not any('UPDATE device_policies' in query for query, _ in fake_conn.cursor_obj.queries)


def test_consumo_rechaza_padre_y_minutos_invalidos(client, fake_conn, padre_token, child_token):
    assert client.post('/actividad/consumo', json={'event_id': 'e', 'minutes': 5}, headers=headers(padre_token)).status_code == 403
    assert client.post('/actividad/consumo', json={'event_id': 'e', 'minutes': 0}, headers=headers(child_token)).status_code == 422
    assert not fake_conn.cursor_obj.queries


def test_mi_politica_rechaza_token_de_padre(client, padre_token):
    assert client.get('/actividad/mi-politica', headers=headers(padre_token)).status_code == 403


def test_bloqueo_padre_actualiza_flag(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(blocked_now=True)]
    response = client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(padre_token))
    assert response.status_code == 200
    assert response.json()['blocked_now'] is True
    update, params = fake_conn.cursor_obj.queries[-1]
    assert 'blocked_now = %s' in update
    assert params == (True, CHILD)
    assert fake_conn.committed


def test_bloqueo_rechaza_token_de_hijo(client, fake_conn, child_token):
    assert client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(child_token)).status_code == 403
    assert not fake_conn.cursor_obj.queries


def test_bloqueo_de_otra_familia_es_prohibido(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    assert client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(padre_token)).status_code == 403


def test_mi_politica_tolera_restricted_apps_como_json_string(client, fake_conn, child_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(restricted_apps='["1"]')]
    data = client.get('/actividad/mi-politica', headers=headers(child_token)).json()
    assert [a['id'] for a in data['apps_bloqueadas']] == ['1']


def test_mi_politica_filtra_ids_que_no_estan_en_el_catalogo(client, fake_conn, child_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(restricted_apps=['999'])]
    data = client.get('/actividad/mi-politica', headers=headers(child_token)).json()
    assert data['apps_bloqueadas'] == []


def test_consumo_requiere_event_id_no_vacio(client, fake_conn, child_token):
    assert client.post('/actividad/consumo', json={'minutes': 5}, headers=headers(child_token)).status_code == 422
    assert client.post('/actividad/consumo', json={'event_id': '', 'minutes': 5}, headers=headers(child_token)).status_code == 422
    assert not fake_conn.cursor_obj.queries


def test_bloqueo_crea_la_politica_si_el_hijo_no_tenia(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, policy(blocked_now=True)]
    client.put(f'/policies/{CHILD}/bloqueo', json={'blocked_now': True}, headers=headers(padre_token))
    assert 'INSERT INTO device_policies' in fake_conn.cursor_obj.queries[1][0]
