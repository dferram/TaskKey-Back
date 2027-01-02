import json
import logging
from uuid import UUID
from typing import Optional, Dict, Any, List
import requests
import time
import urllib.parse
import hmac
import hashlib
import base64
from app.database import get_connection, release_connection
from app.config import settings

logger = logging.getLogger(__name__)

def registrar_device_token(usuario_id: UUID, token: str, plataforma: str):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO device_tokens (usuario_id, token, plataforma) VALUES (%s, %s, %s) ON CONFLICT (usuario_id, token) DO UPDATE SET fecha_registro = CURRENT_TIMESTAMP",
                (str(usuario_id), token, plataforma)
            )
            conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Error al guardar device token: {e}")
        raise e
    finally:
        release_connection(conn)

def _generar_sas_token(uri: str, key_name: str, key_value: str) -> str:
    target_uri = urllib.parse.quote_plus(uri).encode('utf-8')
    sas_key = key_value.encode('utf-8')
    
    # Token válido por 1 hora
    expiry = str(int(time.time() + 3600))
    string_to_sign = target_uri + b'\n' + expiry.encode('utf-8')
    
    signature = base64.b64encode(hmac.new(sas_key, string_to_sign, hashlib.sha256).digest())
    signature_url_encoded = urllib.parse.quote(signature)
    
    return f"SharedAccessSignature sr={urllib.parse.quote_plus(uri)}&sig={signature_url_encoded}&se={expiry}&skn={key_name}"

def _parsear_connection_string(conn_str: str):
    parts = dict(part.split('=', 1) for part in conn_str.split(';') if '=' in part)
    endpoint = parts.get("Endpoint", "").replace("sb://", "https://")
    if not endpoint.endswith("/"):
        endpoint += "/"
    return endpoint, parts.get("SharedAccessKeyName", ""), parts.get("SharedAccessKey", "")

def _post_expo(messages: list):
    EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
    try:
        response = requests.post(
            EXPO_PUSH_URL,
            json=messages,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            timeout=(3, 10)
        )
        if response.status_code == 200:
            results = response.json().get("data", [])
            for i, result in enumerate(results):
                token = messages[i].get("to", "?")
                if result.get("status") == "ok":
                    logger.info(f"Expo Push enviada a {token[:20]}...")
                else:
                    logger.error(f"Expo Push rechazada para {token[:20]}...: {result}")
        else:
            logger.error(f"Error Expo Push API ({response.status_code}): {response.text}")
    except Exception as e:
        logger.error(f"Error HTTP comunicando con Expo Push: {e}")

def _enviar_expo_push(tokens: list, titulo: str, mensaje: str, tipo: str, data_extra: Optional[Dict[str, Any]] = None):
    _post_expo([
        {
            "to": token,
            "title": titulo,
            "body": mensaje,
            "sound": "default",
            "data": {
                "tipo": tipo,
                **(data_extra or {})
            }
        }
        for token in tokens
    ])

def _enviar_expo_push_data(tokens: list, tipo: str, data_extra: Optional[Dict[str, Any]] = None):
    # Data-only: sin title/body/sound. priority=high para que FCM intente
    # despertar la app en background (aun asi Expo no es confiable ahi; el
    # canal nativo con plataforma='android' es el camino robusto).
    _post_expo([
        {
            "to": token,
            "priority": "high",
            "data": {
                "tipo": tipo,
                **(data_extra or {})
            }
        }
        for token in tokens
    ])

def _payload_nativo(plataforma: str, tipo: str, titulo: Optional[str], mensaje: Optional[str], data_extra: Optional[Dict[str, Any]]):
    if plataforma == 'android':
        data = {"tipo": tipo, "extra": data_extra}
        if titulo is not None:
            data.update({"title": titulo, "body": mensaje})
        return {"data": data}
    if plataforma == 'ios':
        if titulo is not None:
            return {"aps": {"alert": {"title": titulo, "body": mensaje}}, "tipo": tipo, "extra": data_extra}
        return {"aps": {"content-available": 1}, "tipo": tipo, "extra": data_extra}
    return None

def _enviar_azure_nh(native_tokens: list, tipo: str, titulo: Optional[str], mensaje: Optional[str], data_extra: Optional[Dict[str, Any]]):
    # Azure Notification Hubs → FCM (Android) / APNs (iOS)
    # Configuración externa en el portal de Azure NH (sin cambios de código):
    #   Android → Firebase Console → Project Settings → Cloud Messaging → Server Key → Azure NH
    #   iOS     → developer.apple.com → Keys → APNs Key (.p8) → Azure NH
    hub_name = settings.AZURE_NH_NAME
    conn_str = settings.AZURE_NH_CONNECTION_STRING
    if not (conn_str and hub_name and "sb://" in conn_str):
        return
    endpoint, key_name, key_value = _parsear_connection_string(conn_str)
    url = f"{endpoint}{hub_name}/messages/?direct&api-version=2015-01"
    auth_token = _generar_sas_token(endpoint, key_name, key_value)
    for device in native_tokens:
        plataforma = device['plataforma']
        token = device['token']
        payload = _payload_nativo(plataforma, tipo, titulo, mensaje, data_extra)
        if payload is None:
            continue
        headers = {
            "Authorization": auth_token,
            "Content-Type": "application/json;charset=utf-8",
            "ServiceBusNotification-DeviceHandle": token,
            "ServiceBusNotification-Format": "gcm" if plataforma == 'android' else "apple"
        }
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=(3, 10))
            if response.status_code in (200, 201):
                logger.info(f"Push Azure NH enviada a {plataforma} ({token[:10]}...)")
            else:
                logger.error(f"Fallo Push Azure NH ({response.status_code}): {response.text}")
        except Exception as e:
            logger.error(f"Error HTTP con Azure NH: {e}")

def _tokens_de_usuario(usuario_id: UUID) -> list:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT token, plataforma FROM device_tokens WHERE usuario_id = %s", (str(usuario_id),))
            return [{"token": dict(row)['token'], "plataforma": dict(row)['plataforma']} for row in cur.fetchall()]
    finally:
        release_connection(conn)


def enviar_notificacion(
    usuario_id: UUID, 
    tipo: str, 
    titulo: str, 
    mensaje: str, 
    data_extra: Optional[Dict[str, Any]] = None
):
    conn = get_connection()
    # Guardar en Base de Datos
    try:
        with conn.cursor() as cur:
            data_json = json.dumps(data_extra) if data_extra else None
            cur.execute("INSERT INTO notificaciones (usuario_id, tipo, titulo, mensaje, data_extra) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (str(usuario_id), tipo, titulo, mensaje, data_json)
            )
            cur.fetchone()
            conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Error al guardar notificación: {e}")
        return False
    finally:
        release_connection(conn)

    try:
        tokens_dispositivos = _tokens_de_usuario(usuario_id)
    except Exception as e:
        logger.error(f"Error leyendo device tokens: {e}")
        return False

    _enviar_push(tokens_dispositivos, tipo, titulo, mensaje, data_extra)
    return True


def _enviar_push(tokens_dispositivos: list, tipo: str, titulo: Optional[str], mensaje: Optional[str], data_extra: Optional[Dict[str, Any]]):
    # ── Separar tokens por plataforma ────────────────────────────────────────
    expo_tokens   = [d['token'] for d in tokens_dispositivos if d['plataforma'] == 'expo']
    native_tokens = [d for d in tokens_dispositivos if d['plataforma'] in ('android', 'ios')]

    # ── Canal 1: Expo Push Service ────────────────────────────────────────────
    # Funciona sin configuración adicional (Expo Go, builds de desarrollo).
    if expo_tokens:
        if titulo is None:
            _enviar_expo_push_data(expo_tokens, tipo, data_extra)
        else:
            _enviar_expo_push(expo_tokens, titulo, mensaje, tipo, data_extra)

    # ── Canal 2: Azure Notification Hubs → FCM (Android) / APNs (iOS) ────────
    if native_tokens:
        _enviar_azure_nh(native_tokens, tipo, titulo, mensaje, data_extra)


def enviar_push_data(usuario_id: UUID, tipo: str, data_extra: Optional[Dict[str, Any]] = None):
    """Push data-only: señal de sincronización para el agente del dispositivo
    (p.ej. 'policy_changed'). No genera notificación visible ni fila en el
    historial de notificaciones.
    """
    try:
        tokens_dispositivos = _tokens_de_usuario(usuario_id)
    except Exception as e:
        logger.error(f"Error leyendo device tokens: {e}")
        return False
    _enviar_push(tokens_dispositivos, tipo, None, None, data_extra)
    return True

def obtener_historial_notificaciones(usuario_id: UUID):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM notificaciones WHERE usuario_id = %s ORDER BY fecha_creacion DESC", 
                (str(usuario_id),)
            )
            # Convertimos a dict para que FastAPI pueda serializar correctamente con response_model
            return [dict(row) for row in cur.fetchall()]
    finally:
        release_connection(conn)

def marcar_como_leidas(notificacion_ids: List[UUID], usuario_id: UUID):
    if not notificacion_ids: return
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # Cast a UUID str
            ids_str = tuple(str(uid) for uid in notificacion_ids)
            cur.execute(
                "UPDATE notificaciones SET leida = TRUE WHERE id IN %s AND usuario_id = %s",
                (ids_str, str(usuario_id))
            )
            conn.commit()
    finally:
        release_connection(conn)
