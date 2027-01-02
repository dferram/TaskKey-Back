from datetime import date, datetime, time, timezone
from uuid import uuid4

from tests.test_actividad import CHILD, PARENT, headers

TASK_ID = '44444444-4444-4444-4444-444444444444'
ASSIGNMENT_ID = '55555555-5555-5555-5555-555555555555'


def tarea(**changes):
    return {'id': TASK_ID, 'parent_id': PARENT, 'title': 'Tender la cama', 'color': '#FF5733',
            'description': 'Antes de desayunar', 'due_date': date(2030, 1, 15),
            'due_time': time(18, 30), 'reward_keys': 5, 'duration_hours': 1,
            'duration_minutes': 30, 'created_at': datetime.now(timezone.utc),
            'updated_at': datetime.now(timezone.utc), **changes}


def asignacion(**changes):
    return {'id': ASSIGNMENT_ID, 'task_id': TASK_ID, 'child_id': CHILD, 'status': 'assigned',
            'assigned_at': datetime.now(timezone.utc), 'completed_at': None,
            'evidencia_foto': None, **changes}


def test_crear_tarea_inserta_y_devuelve_la_fila(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [tarea()]
    response = client.post('/tareas/', json={'title': 'Tender la cama', 'reward_keys': 5,
                                           'duration_hours': 1, 'duration_minutes': 30,
                                           'color': '#FF5733'}, headers=headers(padre_token))
    assert response.status_code == 201
    data = response.json()
    assert data['id'] == TASK_ID
    assert data['title'] == 'Tender la cama'
    insert, params = fake_conn.cursor_obj.queries[0]
    assert 'INSERT INTO tasks' in insert
    assert params[0] == PARENT
    assert params[1] == 'Tender la cama'
    assert params[5] == 5
    assert fake_conn.committed


def test_listar_tareas_vacio(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [[]]
    response = client.get('/tareas/', headers=headers(padre_token))
    assert response.status_code == 200
    assert response.json() == []


def test_listar_tareas_agrupa_asignaciones_por_tarea(client, fake_conn, padre_token):
    otra_id = str(uuid4())
    fake_conn.cursor_obj._results = [
        [tarea(), tarea(id=otra_id, title='Lavar platos')],
        [asignacion(), asignacion(id=str(uuid4()), task_id=otra_id, status='completed')],
    ]
    response = client.get('/tareas/', headers=headers(padre_token))
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert [a['task_id'] for a in data[0]['assignments']] == [TASK_ID]
    assert [a['task_id'] for a in data[1]['assignments']] == [otra_id]


def test_obtener_tarea_con_sus_asignaciones(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [tarea(), [asignacion()]]
    response = client.get(f'/tareas/{TASK_ID}', headers=headers(padre_token))
    assert response.status_code == 200
    data = response.json()
    assert data['id'] == TASK_ID
    assert data['assignments'][0]['id'] == ASSIGNMENT_ID
    assert data['assignments'][0]['child_id'] == CHILD


def test_obtener_tarea_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.get(f'/tareas/{TASK_ID}', headers=headers(padre_token))
    assert response.status_code == 404


def test_actualizar_tarea_con_update_dinamico(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, tarea(title='Nuevo título')]
    response = client.put(f'/tareas/{TASK_ID}', json={'title': 'Nuevo título'}, headers=headers(padre_token))
    assert response.status_code == 200
    assert response.json()['title'] == 'Nuevo título'
    update, params = fake_conn.cursor_obj.queries[-1]
    assert 'UPDATE tasks' in update
    assert 'title = %s' in update
    assert 'updated_at = %s' in update
    assert 'description' not in update
    assert params[0] == 'Nuevo título'
    assert params[-1] == TASK_ID
    assert fake_conn.committed


def test_actualizar_tarea_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.put(f'/tareas/{TASK_ID}', json={'title': 'X'}, headers=headers(padre_token))
    assert response.status_code == 404


def test_actualizar_tarea_sin_campos_da_400(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}]
    response = client.put(f'/tareas/{TASK_ID}', json={}, headers=headers(padre_token))
    assert response.status_code == 400


def test_eliminar_tarea_borra_asignaciones_y_tarea(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, [{'id': ASSIGNMENT_ID, 'status': 'assigned'}]]
    response = client.delete(f'/tareas/{TASK_ID}', headers=headers(padre_token))
    assert response.status_code == 204
    deletes = [q for q, _ in fake_conn.cursor_obj.queries if 'DELETE' in q]
    assert 'DELETE FROM task_assignments' in deletes[0]
    assert 'DELETE FROM tasks' in deletes[1]
    assert fake_conn.committed


def test_eliminar_tarea_inexistente_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.delete(f'/tareas/{TASK_ID}', headers=headers(padre_token))
    assert response.status_code == 404


def test_eliminar_tarea_con_premio_acreditado_da_409(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, [{'id': ASSIGNMENT_ID, 'status': 'verified'}]]
    response = client.delete(f'/tareas/{TASK_ID}', headers=headers(padre_token))
    assert response.status_code == 409


def test_asignar_tarea_crea_la_asignacion(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, {'id': CHILD}, None, asignacion()]
    response = client.post(f'/tareas/{TASK_ID}/asignar', json={'child_id': CHILD}, headers=headers(padre_token))
    assert response.status_code == 201
    data = response.json()
    assert data['task_id'] == TASK_ID
    assert data['child_id'] == CHILD
    assert data['status'] == 'assigned'
    insert, params = fake_conn.cursor_obj.queries[-1]
    assert 'INSERT INTO task_assignments' in insert
    assert params[0] == TASK_ID
    assert params[1] == CHILD
    assert fake_conn.committed


def test_asignar_tarea_de_otro_padre_da_404(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [None]
    response = client.post(f'/tareas/{TASK_ID}/asignar', json={'child_id': CHILD}, headers=headers(padre_token))
    assert response.status_code == 404


def test_asignar_a_hijo_ajeno_da_400(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, None]
    response = client.post(f'/tareas/{TASK_ID}/asignar', json={'child_id': CHILD}, headers=headers(padre_token))
    assert response.status_code == 400


def test_asignar_tarea_ya_asignada_da_400(client, fake_conn, padre_token):
    fake_conn.cursor_obj._results = [{'id': TASK_ID}, {'id': CHILD}, {'id': ASSIGNMENT_ID}]
    response = client.post(f'/tareas/{TASK_ID}/asignar', json={'child_id': CHILD}, headers=headers(padre_token))
    assert response.status_code == 400


def test_crear_tarea_rechaza_token_de_hijo(client, fake_conn, child_token):
    response = client.post('/tareas/', json={'title': 'M'}, headers=headers(child_token))
    assert response.status_code == 403
    assert not fake_conn.cursor_obj.queries
