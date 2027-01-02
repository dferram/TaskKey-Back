import logging
from fastapi import APIRouter, Depends, HTTPException, status
from app.services.notifications import enviar_notificacion
from app.schemas.tareas import TaskCreate, TaskUpdate, TaskResponse, TaskAssignmentCreate, TaskAssignmentUpdateStatus, TaskAssignmentResponse, TaskWithAssignmentsResponse, ProgresoResponse
from app.database import get_db
from app.services.policies import ensure_device_policy
from app.utils.dependencies import get_current_user, get_current_child
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tareas", tags=["tareas"])

@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def crear_tarea(task: TaskCreate, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    
    query = "INSERT INTO tasks (parent_id, title, description, due_date, due_time, reward_keys, duration_hours, duration_minutes, color, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *"
    values = (
        current_user["id"], task.title, task.description, 
        task.due_date, task.due_time, task.reward_keys, task.duration_hours, task.duration_minutes, task.color,
        datetime.now(timezone.utc), datetime.now(timezone.utc)
    )
    
    cursor.execute(query, values)
    new_task = cursor.fetchone()
    conn.commit()
    cursor.close()
    
    return new_task


@router.get("/", response_model=list[TaskWithAssignmentsResponse])
def listar_tareas(conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    # Obtener todas las tareas del padre
    cursor.execute(
        "SELECT * FROM tasks WHERE parent_id = %s ORDER BY created_at DESC",
        (current_user["id"],)
    )
    tasks = cursor.fetchall()
    
    if not tasks:
        cursor.close()
        return []

    # Obtener las asignaciones para saber cada estado
    task_ids = tuple([t["id"] for t in tasks])
    cursor.execute(
        "SELECT * FROM task_assignments WHERE task_id IN %s",
        (task_ids,)
    )
    assignments = cursor.fetchall()
    cursor.close()

    # Agrupar las asignaciones a cada tarea
    resultado = []
    for t in tasks:
        task_data = dict(t)
        task_data["assignments"] = [a for a in assignments if a["task_id"] == t["id"]]
        resultado.append(task_data)
        
    return resultado


@router.get("/mis-tareas", response_model=list[TaskWithAssignmentsResponse])
def listar_mis_tareas(conn=Depends(get_db), current_child: dict = Depends(get_current_child)):
    """ Endpoint para que el HIJO liste las tareas que le fueron asignadas. """
    cursor = conn.cursor()
    # Obtener solo las tareas que tienen una asignacion para este hijo
    cursor.execute(
        "SELECT t.* FROM tasks t JOIN task_assignments ta ON ta.task_id = t.id WHERE ta.child_id = %s ORDER BY t.due_date ASC NULLS LAST, t.created_at DESC",
        (current_child["id"],)
    )
    tasks = cursor.fetchall()

    if not tasks:
        cursor.close()
        return []

    # Obtener unicamente las asignaciones de este hijo para esas tareas
    task_ids = tuple([t["id"] for t in tasks])
    cursor.execute(
        "SELECT * FROM task_assignments WHERE task_id IN %s AND child_id = %s",
        (task_ids, current_child["id"])
    )
    assignments = cursor.fetchall()
    cursor.close()

    resultado = []
    for t in tasks:
        task_data = dict(t)
        task_data["assignments"] = [a for a in assignments if a["task_id"] == t["id"]]
        resultado.append(task_data)

    return resultado


@router.get("/mi-progreso", response_model=ProgresoResponse)
def obtener_mi_progreso(conn=Depends(get_db), current_child: dict = Depends(get_current_child)):
    """ Progreso y racha del hijo, calculados a partir de sus asignaciones verificadas. """
    cursor = conn.cursor()
    cursor.execute(
        "SELECT completed_at FROM task_assignments WHERE child_id = %s AND status = 'verified' AND completed_at IS NOT NULL ORDER BY completed_at ASC",
        (current_child["id"],)
    )
    rows = cursor.fetchall()
    cursor.close()

    rows = [{"completed_at": row["completed_at"].replace(tzinfo=timezone.utc)
             if row["completed_at"].tzinfo is None else row["completed_at"].astimezone(timezone.utc)} for row in rows]
    # Dias unicos (en UTC) en los que se verifico al menos una tarea
    dias_completados = sorted({r["completed_at"].date() for r in rows})

    total_completadas = len(rows)
    hoy = datetime.now(timezone.utc).date()
    hace_7_dias = hoy - timedelta(days=6)
    completadas_semana = sum(1 for r in rows if hace_7_dias <= r["completed_at"].date() <= hoy)

    # Racha mas larga: dias consecutivos mas largos dentro del historial
    racha_mas_larga = 0
    racha_en_curso = 0
    dia_anterior = None
    for dia in dias_completados:
        if dia_anterior is not None and (dia - dia_anterior).days == 1:
            racha_en_curso += 1
        else:
            racha_en_curso = 1
        racha_mas_larga = max(racha_mas_larga, racha_en_curso)
        dia_anterior = dia

    # Racha actual: solo cuenta si el ultimo dia completado fue hoy o ayer
    racha_actual = 0
    if dias_completados and 0 <= (hoy - dias_completados[-1]).days <= 1:
        racha_actual = 1
        for i in range(len(dias_completados) - 1, 0, -1):
            if (dias_completados[i] - dias_completados[i - 1]).days == 1:
                racha_actual += 1
            else:
                break

    return ProgresoResponse(
        total_completadas=total_completadas,
        completadas_semana=completadas_semana,
        racha_actual=racha_actual,
        racha_mas_larga=racha_mas_larga,
    )


@router.get("/{task_id}", response_model=TaskWithAssignmentsResponse)
def obtener_tarea(task_id: str, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM tasks WHERE id = %s AND parent_id = %s",
        (task_id, current_user["id"])
    )
    task = cursor.fetchone()
    
    if not task:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada")

    cursor.execute("SELECT * FROM task_assignments WHERE task_id = %s", (task_id,))
    assignments = cursor.fetchall()
    cursor.close()

    return {**task, "assignments": assignments}


@router.put("/{task_id}", response_model=TaskResponse)
def actualizar_tarea(task_id: str, data: TaskUpdate, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    
    # Validar propiedad
    cursor.execute("SELECT id FROM tasks WHERE id = %s AND parent_id = %s", (task_id, current_user["id"]))
    if not cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada")

    fields = []
    values = []

    if "color" in data.model_fields_set:
        fields.append("color = %s")
        values.append(data.color)
    if data.title is not None:
        fields.append("title = %s")
        values.append(data.title)
    if "description" in data.model_fields_set:
        fields.append("description = %s")
        values.append(data.description)
    if "due_date" in data.model_fields_set:
        fields.append("due_date = %s")
        values.append(data.due_date)
    if "due_time" in data.model_fields_set:
        fields.append("due_time = %s")
        values.append(data.due_time)
    if data.reward_keys is not None:
        fields.append("reward_keys = %s")
        values.append(data.reward_keys)
    if data.duration_hours is not None:
        fields.append("duration_hours = %s")
        values.append(data.duration_hours)
    if data.duration_minutes is not None:
        fields.append("duration_minutes = %s")
        values.append(data.duration_minutes)

    if not fields:
        cursor.close()
        raise HTTPException(status_code=400, detail="No se enviaron campos para actualizar")

    fields.append("updated_at = %s")
    values.append(datetime.now(timezone.utc))
    values.append(task_id)

    query = f"UPDATE tasks SET {', '.join(fields)} WHERE id = %s RETURNING *"
    cursor.execute(query, tuple(values))
    updated_task = cursor.fetchone()
    conn.commit()
    cursor.close()

    return updated_task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_tarea(task_id: str, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    with conn.cursor() as cursor:
        cursor.execute("SELECT id FROM tasks WHERE id = %s AND parent_id = %s FOR UPDATE", (task_id, current_user["id"]))
        if not cursor.fetchone():
            raise HTTPException(404, "Tarea no encontrada")
        # Bloquear todas las asignaciones, incluidas las que están siendo aprobadas.
        cursor.execute("SELECT id, status FROM task_assignments WHERE task_id = %s ORDER BY id FOR UPDATE", (task_id,))
        if any(row["status"] == "verified" for row in cursor.fetchall()):
            raise HTTPException(409, "No se puede eliminar una tarea con premios acreditados")
        cursor.execute("DELETE FROM task_assignments WHERE task_id = %s", (task_id,))
        cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    conn.commit()
    return None


@router.post("/{task_id}/asignar", response_model=TaskAssignmentResponse, status_code=status.HTTP_201_CREATED)
def asignar_tarea(task_id: str, data: TaskAssignmentCreate, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    
    # Validar que la tarea es del padre
    cursor.execute("SELECT id FROM tasks WHERE id = %s AND parent_id = %s FOR UPDATE", (task_id, current_user["id"]))
    if not cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada")
        
    # Validar que el hijo es del padre
    cursor.execute("SELECT id FROM children WHERE id = %s AND parent_id = %s", (str(data.child_id), current_user["id"]))
    if not cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El hijo no pertenece a tu cuenta")

    # Comprobar que no esté asignado ya
    cursor.execute("SELECT id FROM task_assignments WHERE task_id = %s AND child_id = %s", (task_id, str(data.child_id)))
    if cursor.fetchone():
        cursor.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La tarea ya fue asignada a este hijo")

    # Asignar
    cursor.execute(
        "INSERT INTO task_assignments (task_id, child_id, status, assigned_at) VALUES (%s, %s, %s, %s) RETURNING *",
        (task_id, str(data.child_id), "assigned", datetime.now(timezone.utc))
    )
    assignment = cursor.fetchone()
    conn.commit()
    cursor.close()

    return assignment


@router.delete("/asignaciones/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def desasignar_tarea(assignment_id: str, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    """ Endpoint para que el padre desasigne una tarea de un hijo. """
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT ta.id, ta.status FROM task_assignments ta JOIN tasks t ON ta.task_id = t.id WHERE ta.id = %s AND t.parent_id = %s FOR UPDATE OF ta",
            (assignment_id, current_user["id"]),
        )
        assignment = cursor.fetchone()
        if not assignment:
            raise HTTPException(404, "Asignación no encontrada")
        if assignment["status"] == "verified":
            raise HTTPException(409, "No se puede desasignar una tarea con premios acreditados")
        cursor.execute("DELETE FROM task_assignments WHERE id = %s", (assignment_id,))
    conn.commit()
    return None

@router.put("/asignaciones/{assignment_id}/estado", response_model=TaskAssignmentResponse)
def cambiar_estado_asignacion(assignment_id: str, data: TaskAssignmentUpdateStatus, conn=Depends(get_db), current_user: dict = Depends(get_current_user)):
    cursor = conn.cursor()
    
    # Validar que la asignación existe y pertenece a una tarea del padre actual
    cursor.execute("SELECT ta.* FROM task_assignments ta JOIN tasks t ON ta.task_id = t.id WHERE ta.id = %s AND t.parent_id = %s FOR UPDATE OF ta", (assignment_id, current_user["id"]))
    
    assignment = cursor.fetchone()
    if not assignment:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asignación o Tarea no encontrada")

    estados_validos = ["assigned", "in_progress", "completed", "verified"]
    if data.status not in estados_validos:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Estado inválido. Debe ser uno de {estados_validos}")

    if assignment['status'] == 'verified':
        cursor.close()
        if data.status != 'verified':
            raise HTTPException(409, 'Una tarea verificada no se puede reabrir')
        return assignment
    if data.status == 'verified' and assignment['status'] != 'completed':
        cursor.close()
        raise HTTPException(409, 'El hijo debe completar la tarea antes de verificarla')

    completed_at = datetime.now(timezone.utc) if data.status in ["completed", "verified"] else None

    # Actualizar estado
    cursor.execute(
        "UPDATE task_assignments SET status = %s, completed_at = COALESCE(%s, completed_at) WHERE id = %s RETURNING *",
        (data.status, completed_at, assignment_id)
    )
    updated_assignment = cursor.fetchone()

    if data.status == "verified" and assignment["status"] != "verified":
        cursor.execute("SELECT duration_hours, duration_minutes, reward_keys FROM tasks WHERE id = %s", (assignment["task_id"],))
        task_info = cursor.fetchone()
        if task_info:
            minutos_ganados = (task_info.get("duration_hours") or 0) * 60 + (task_info.get("duration_minutes") or 0)
            if minutos_ganados > 0:
                cursor.execute("SELECT id FROM children WHERE id = %s FOR UPDATE", (str(assignment["child_id"]),))
                ensure_device_policy(cursor, assignment["child_id"])
                cursor.execute(
                    "UPDATE device_policies SET available_screen_time_minutes = available_screen_time_minutes + %s, updated_at = NOW() WHERE child_id = %s",
                    (minutos_ganados, str(assignment["child_id"]))
                )

            llaves_ganadas = task_info.get("reward_keys") or 0
            if llaves_ganadas > 0:
                cursor.execute(
                    "UPDATE children SET llaves_disponibles = llaves_disponibles + %s WHERE id = %s",
                    (llaves_ganadas, str(assignment["child_id"]))
                )

            cursor.execute(
                "UPDATE task_assignments SET earned_keys = %s, earned_minutes = %s WHERE id = %s",
                (llaves_ganadas, minutos_ganados, assignment_id)
            )

    conn.commit()
    cursor.close()

    # La notificación va después del commit: enviar_notificacion hace HTTP a
    # Expo/Azure y no debe mantener los locks FOR UPDATE de la transacción.
    if data.status == "verified" and assignment["status"] != "verified":
        try:
            enviar_notificacion(
                usuario_id=assignment["child_id"],
                tipo="TAREA_CONFIRMADA",
                titulo="¡Misión confirmada!",
                mensaje="Tu padre confirmó que completaste tu misión. ¡Buen trabajo!",
                data_extra={"assignment_id": str(assignment_id)}
            )
        except Exception as e:
            logger.error(f"Error enviando notificacion: {e}")

    return updated_assignment

@router.put("/asignaciones/{assignment_id}/estado/child", response_model=TaskAssignmentResponse)
def cambiar_estado_asignacion_hijo(assignment_id: str, data: TaskAssignmentUpdateStatus, conn=Depends(get_db), current_child: dict = Depends(get_current_child)):
    """ Endpoint para que el HIJO marque su tarea como en progreso o completada. """
    cursor = conn.cursor()
    
    # Validar que la asignación existe y pertenece al hijo
    cursor.execute("SELECT ta.* FROM task_assignments ta WHERE ta.id = %s AND ta.child_id = %s FOR UPDATE", (assignment_id, current_child["id"]))
    assignment = cursor.fetchone()
    
    if not assignment:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asignación no encontrada o no te pertenece")
        
    estados_hijo = ["assigned", "in_progress", "completed"]
    if data.status not in estados_hijo:
        cursor.close()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"El hijo solo puede cambiar a: {estados_hijo}")

    if assignment['status'] == 'verified':
        cursor.close()
        raise HTTPException(409, 'Una tarea verificada no se puede modificar')

    if assignment['status'] == 'completed' and data.status == 'completed':
        cursor.close()
        return assignment

    completed_at = datetime.now(timezone.utc) if data.status == "completed" else None

    # Actualizar estado (y la evidencia de foto, si el hijo mando una)
    cursor.execute(
        "UPDATE task_assignments SET status = %s, completed_at = %s, evidencia_foto = COALESCE(%s, evidencia_foto) WHERE id = %s RETURNING *",
        (data.status, completed_at, data.evidencia_foto, assignment_id)
    )
    updated_assignment = cursor.fetchone()

    # El parent_id se lee dentro de la transacción para poder notificar ya
    # después del commit, sin mantener los locks durante la llamada HTTP.
    parent_id = None
    if data.status == "completed" and assignment["status"] != "completed":
        cursor.execute("SELECT parent_id FROM tasks WHERE id = %s", (assignment["task_id"],))
        task = cursor.fetchone()
        if task:
            parent_id = task["parent_id"]

    conn.commit()
    cursor.close()

    # == INICIO NOTIFICACION AL PADRE ==
    if parent_id is not None:
        try:
            enviar_notificacion(
                usuario_id=parent_id,
                tipo="TAREA_COMPLETADA",
                titulo="Tarea Completada",
                mensaje="Tu hijo ha marcado una tarea como completada. Revisa la evidencia.",
                data_extra={"assignment_id": str(assignment_id)}
            )
        except Exception as e:
            logger.error(f"Error enviando notificacion: {e}")
    # == FIN NOTIFICACION ==

    return updated_assignment
