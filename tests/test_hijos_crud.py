from datetime import date, datetime, timezone

from tests.test_actividad import CHILD, PARENT, headers


def hijo(**changes):
    return {'id': CHILD, 'parent_id': PARENT, 'nombre': 'Hijo', 'apellido': 'Perez',
            'genero': 'M', 'fecha_nacimiento': date(2016, 5, 20),
            'created_at': datetime.now(timezone.utc), 'llaves_disponibles': 0,
            'avatar_id': None, 'codigo_auth_hash': 'hash-del-codigo',
            'code_expires_at': datetime.now(timezone.utc), **changes}


def test_crear_hijo_devuelve_codigo_y_crea_politica(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [hijo()]
    response = client.post('/hijos/', json={'nombre': 'Hijo', 'apellido': 'Perez', 'genero': 'M'}, headers=headers(padre_token))
    assert response.status_code == 201
    data = response.json()
    assert data['estado_vinculacion'] == 'pendiente'
    assert data['codigo_vinculacion']
    insert_children, params = fake_conn.cursor_obj.queries[0]
    assert 'INSERT INTO children' in insert_children
    assert params[0] == PARENT
    assert params[1] == 'Hijo'
    insert_policy, params = fake_conn.cursor_obj.queries[1]
    assert 'INSERT INTO device_policies' in insert_policy
    assert params[0] == CHILD
    assert fake_conn.committed


def test_listar_hijos_marca_estado_segun_codigo_auth(client, fake_conn, padre_token):
    otro_id = '33333333-3333-3333-3333-333333333333'
    fake_conn.cursor_obj._results = [[hijo(), hijo(id=otro_id, codigo_auth_hash=None, code_expires_at=None)]]
    response = client.get('/hijos/', headers=headers(padre_token))
    assert response.status_code == 200
    data = response.json()
    assert [h['estado_vinculacion'] for h in data] == ['pendiente', 'vinculado']
    # El codigo nunca se expone en el listado
    assert all(h['codigo_vinculacion'] is None for h in data)


def test_obtener_hijo_propio(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [hijo(codigo_auth_hash=None)]
    response = client.get(f'/hijos/{CHILD}', headers=headers(padre_token))
    assert response.status_code == 200
    data = response.json()
    assert data['id'] == CHILD
    assert data['estado_vinculacion'] == 'vinculado'


def test_obtener_hijo_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.get(f'/hijos/{CHILD}', headers=headers(padre_token))
    assert response.status_code == 404


def test_editar_hijo_actualiza_solo_los_campos_enviados(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}, hijo(nombre='Nuevo Nombre')]
    response = client.put(f'/hijos/{CHILD}', json={'nombre': 'Nuevo Nombre'}, headers=headers(padre_token))
    assert response.status_code == 200
    assert response.json()['nombre'] == 'Nuevo Nombre'
    update, params = fake_conn.cursor_obj.queries[-1]
    assert 'UPDATE children' in update
    assert 'nombre = %s' in update
    assert 'apellido' not in update
    assert params == ('Nuevo Nombre', CHILD, PARENT)
    assert fake_conn.committed


def test_editar_hijo_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.put(f'/hijos/{CHILD}', json={'nombre': 'X'}, headers=headers(padre_token))
    assert response.status_code == 404


def test_editar_hijo_sin_campos_da_400(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}]
    response = client.put(f'/hijos/{CHILD}', json={}, headers=headers(padre_token))
    assert response.status_code == 400


def test_eliminar_hijo_devuelve_204(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}]
    response = client.delete(f'/hijos/{CHILD}', headers=headers(padre_token))
    assert response.status_code == 204
    delete, params = fake_conn.cursor_obj.queries[0]
    assert 'DELETE FROM children' in delete
    assert params == (CHILD, PARENT)
    assert fake_conn.committed


def test_eliminar_hijo_inexistente_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.delete(f'/hijos/{CHILD}', headers=headers(padre_token))
    assert response.status_code == 404


def test_generar_codigo_devuelve_codigo_y_expiracion(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': CHILD}]
    response = client.post(f'/hijos/{CHILD}/codigo', headers=headers(padre_token))
    assert response.status_code == 200
    data = response.json()
    assert data['hijo_id'] == CHILD
    assert data['codigo']
    assert data['expira_en']
    update, params = fake_conn.cursor_obj.queries[-1]
    assert 'codigo_auth_hash = %s' in update
    assert fake_conn.committed


def test_generar_codigo_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.post(f'/hijos/{CHILD}/codigo', headers=headers(padre_token))
    assert response.status_code == 404


def test_crear_hijo_rechaza_token_de_hijo(client, fake_conn, child_token):
    response = client.post('/hijos/', json={'nombre': 'H'}, headers=headers(child_token))
    assert response.status_code == 403
    assert not fake_conn.cursor_obj.queries
