from uuid import UUID
from pydantic import BaseModel, EmailStr
from datetime import datetime, date
from typing import List, Optional

#Esquema de registro de padres
class PadresRegister(BaseModel):
    nombre: str
    apellido: str
    email: EmailStr
    password: str

#Esquema de login de padres
class PadresLogin(BaseModel):
    email: EmailStr
    password: str

#Esquema para actualizar perfil del padre
class PadresUpdate(BaseModel):
    nombre: Optional[str] = None
    apellido: Optional[str] = None

#Esquema de respuesta de un hijo
class HijoResponse(BaseModel):
    id: UUID
    nombre: str
    apellido: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    avatar_id: Optional[str] = None

    class Config:
        from_attributes = True

#Esquema de respuesta de padres
class PadresResponse(BaseModel):
    id: UUID
    nombre: str
    apellido: str
    email: EmailStr
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

#Esquema de respuesta de padres con hijos (para /me)
class PadresConHijosResponse(PadresResponse):
    hijos: List[HijoResponse] = []

#Esquema de respuesta de tokens
class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    padre: PadresResponse
