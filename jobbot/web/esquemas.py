"""Modelos de entrada y salida de la API (de aquí sale el OpenAPI y, en W2, el cliente de Angular: D19)."""
from typing import Literal

from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator

from jobbot.infra.fuentes import adzuna, jooble


class OfertaResumen(BaseModel):
    huella: str
    id: str  # los 8 primeros caracteres de la huella (los que enseña la CLI)
    fecha: str
    empresa: str
    puesto: str
    ubicacion: str
    ciudad: str | None = None
    pais: str | None = None
    lat: float | None = None
    lon: float | None = None
    remoto: bool | None = None
    modalidad: Literal["presencial", "hibrido", "remoto"] | None = None
    url: str
    estado: str
    puntuacion: int | None = None
    encaje_rapido: int | None = None
    analizada: bool | None = None
    info: str | None = None
    fuente: str | None = None
    busqueda_id: int | None = None
    salario_min: float | None = None
    salario_max: float | None = None
    publicada: str | None = None
    encaje_competencias: list[str] = []  # competencias del CV que vio el encaje rápido (D54)
    huecos: list[str] = []  # lo que pide la oferta y el CV no tiene (solo tras preparar)
    tiene_borrador: bool


class OfertaDetalle(OfertaResumen):
    motivo: str
    detalle: str
    descripcion: str | None = None
    avisos: list[str]
    carta: str | None = None
    email_contacto: str | None = None
    idioma: str | None = None
    competencias: list[str]
    adyacentes: list[str]
    cv_id: int | None = None
    seniority: str | None = None
    anios_requeridos: int | str | None = None
    carpeta: str


class PaginaOfertas(BaseModel):
    total: int
    elementos: list[OfertaResumen]


class CiudadContada(BaseModel):
    ciudad: str
    pais: str | None = None
    n: int


class PaisContado(BaseModel):
    pais: str
    n: int


class Punto(BaseModel):
    """Una oferta en el mapa: lo justo para pintarla; la ficha se pide aparte (D57)."""
    id: str
    lat: float
    lon: float
    encaje: int
    nivel: Literal["alto", "medio", "bajo"]
    titulo: str


class Puntos(BaseModel):
    puntos: list[Punto]
    total: int
    truncado: bool  # hay más que el tope: se enseñan las de mejor encaje


class Ubicaciones(BaseModel):
    """Botones de ubicación de la lista: cada número es lo que sale al pulsar solo ese botón (D54)."""
    total: int
    ciudades: list[CiudadContada]
    paises: list[PaisContado]
    remoto: int
    hibrido: int
    sin_ubicacion: int


class OfertaNueva(BaseModel):
    """Una oferta suelta: su URL o su texto."""
    url: str | None = Field(None, max_length=2000)
    texto: str | None = Field(None, max_length=30000)

    @model_validator(mode="after")
    def una_de_dos(self):
        if bool(self.url) == bool(self.texto):
            raise ValueError("Indica la URL o el texto de la oferta (solo uno).")
        if self.url and not self.url.startswith(("http://", "https://")):
            raise ValueError("La URL debe empezar por http:// o https://.")
        return self


class Carta(BaseModel):
    texto: str = Field(min_length=1, max_length=10000)


class CambioEstado(BaseModel):
    accion: Literal["descartar", "recuperar", "enviada_a_mano"]


class Envio(BaseModel):
    # StrictBool: solo vale el booleano true, no "true", 1 ni "si" (D34)
    confirmar: StrictBool


class BusquedaCambio(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=80)
    palabras: str | None = Field(None, min_length=1, max_length=200)
    lugar: str | None = Field(None, max_length=120)
    pais: str | None = None
    radio_km: int | None = Field(None, ge=0, le=200)
    remoto: bool | None = None
    fuentes: list[Literal["adzuna", "jooble"]] | None = Field(None, min_length=1)
    cv_id: int | None = None
    activa: bool | None = None

    @field_validator("pais")
    @classmethod
    def pais_valido(cls, v):
        paises = adzuna.PAISES | set(jooble.paises())
        if v is not None and v.lower() not in paises:
            raise ValueError(f"País no disponible en Adzuna ni con clave de Jooble. Países: {', '.join(sorted(paises))}.")
        return v.lower() if v else v


class BusquedaEntrada(BusquedaCambio):
    nombre: str = Field(min_length=1, max_length=80)
    palabras: str = Field(min_length=1, max_length=200)
    pais: str = "es"
    remoto: bool = False
    fuentes: list[Literal["adzuna", "jooble"]] = Field(["adzuna"], min_length=1)
    activa: bool = True


class Busqueda(BaseModel):
    """Una búsqueda guardada. Las de una empresa (`empresa_id`, D89) pueden no tener palabras (todas sus ofertas) ni
    país (cualquiera), y no van a ninguna fuente: filtran lo que publica esa empresa."""
    id: int
    nombre: str
    palabras: str
    lugar: str | None = None
    pais: str | None = None
    radio_km: int | None = None
    remoto: bool
    fuentes: list[Literal["adzuna", "jooble"]]  # vacía en las de una empresa
    cv_id: int | None = None
    activa: bool
    empresa_id: int | None = None
    ultima_ejecucion: str | None = None
    creada: str


class FiltroEmpresa(BaseModel):
    """La búsqueda propia de una empresa vigilada (D89): sus ofertas entran sin depender de tus búsquedas generales."""
    palabras: str = Field("", max_length=200)  # vacío = todas sus ofertas
    pais: str | None = Field(None, pattern=r"^[A-Za-z]{2}$")  # None = de cualquier país
    remoto: bool = False


class FiltroDeEmpresa(FiltroEmpresa):
    busqueda_id: int
    activa: bool


class EmpresaEntrada(BaseModel):
    """Una empresa a vigilar: la URL de su página de empleo (Greenhouse, Lever, Ashby, Personio o Teamtailor, D61, D88)."""
    url: str = Field(min_length=8, max_length=300)
    nombre: str | None = Field(None, max_length=80)


class EmpresaCambio(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=80)
    activa: bool | None = None


class Empresa(BaseModel):
    id: int
    nombre: str
    ats: Literal["greenhouse", "lever", "ashby", "personio", "teamtailor"]
    token: str
    activa: bool
    ultima_ejecucion: str | None = None
    creada: str
    filtro: FiltroDeEmpresa | None = None  # None = la filtran tus búsquedas activas (D61)


class Ronda(BaseModel):
    """Una ronda Pre-Seed o Seed de Tech.eu Funding Explorer (fase Semilla, D87). `url` es su página en Tech.eu: hay
    que enlazarla al mostrarla (CC BY 4.0)."""
    id: str
    fecha: str
    etapa: str
    importe_eur: int | None = None  # None = no publicado
    importe: int | None = None
    moneda: str | None = None
    inversores: list[str]
    empresa_id: str
    empresa: str
    pais: str | None = None
    ciudad: str | None = None
    sectores: list[str]
    url: str
    empresa_url: str | None = None
    web: str | None = None
    ats: Literal["greenhouse", "lever", "ashby", "personio", "teamtailor"] | None = None
    ats_token: str | None = None
    empleo_buscado: str | None = None  # None = aún no se ha buscado su página de empleo
    estado: Literal["nueva", "descartada"]
    vigilada: bool  # su página de empleo ya está en Empresas vigiladas


class PaginaRondas(BaseModel):
    total: int
    elementos: list[Ronda]


class CambioEstadoRonda(BaseModel):
    accion: Literal["descartar", "recuperar"]


class TareaLanzada(BaseModel):
    tarea_id: int


class Tarea(BaseModel):
    id: int
    tipo: str
    estado: str
    progreso: int
    mensajes: list[str]
    resultado: dict | list | None = None
    error: str | None = None
    creada: str
    actualizada: str


class CvResumen(BaseModel):
    id: int
    nombre: str
    idioma: str
    origen: str
    confirmado: bool
    por_defecto: bool


class CvDetalle(CvResumen):
    datos: dict


class CvEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    idioma: str = Field("es", max_length=5)
    datos: dict


class CvCambio(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=80)
    idioma: str | None = Field(None, max_length=5)
    datos: dict | None = None


class CvTexto(BaseModel):
    nombre: str = Field("CV subido", min_length=1, max_length=80)
    texto: str = Field(min_length=80, max_length=30000)
    idioma: str = Field("es", max_length=5)


class CvImportado(BaseModel):
    cv_id: int
    avisos: list[str]


class AdaptacionRapida(BaseModel):
    """Un CV (uno tuyo confirmado o su texto) y una oferta (texto o URL). No se guarda nada en el radar (D51)."""
    cv_id: int | None = None
    texto_cv: str | None = Field(None, min_length=80, max_length=30000)
    idioma_cv: str = Field("es", max_length=5)
    oferta: str | None = Field(None, max_length=30000)
    url: str | None = Field(None, max_length=2000)
    empresa: str | None = Field(None, max_length=120)
    puesto: str | None = Field(None, max_length=160)

    @model_validator(mode="after")
    def una_de_dos(self):
        if (self.cv_id is None) == (not self.texto_cv):
            raise ValueError("Elige uno de tus CVs o pega el texto de tu CV (solo uno).")
        if bool(self.url) == bool(self.oferta):
            raise ValueError("Indica la URL o el texto de la oferta (solo uno).")
        if self.url and not self.url.startswith(("http://", "https://")):
            raise ValueError("La URL debe empezar por http:// o https://.")
        return self


class ResultadoRapido(BaseModel):
    """El CV adaptado; la carta llega después en la tarea `tarea_carta` (D68), con la forma de `ResultadoCarta`."""
    id: str
    carta: str = ""
    idioma: str
    huecos: list[str]
    avisos: list[str]
    competencias: list[str]
    adyacentes: list[str]
    cv_revisado: bool
    tarea_carta: int | None = None


class ResultadoCarta(BaseModel):
    carta: str
    idioma: str
    avisos: list[str]


class ResultadoPreparar(BaseModel):
    """Preparar (y completar) en la web (D68): el CV ya está en la oferta; la carta se escribe en la tarea
    `tarea_carta`. Al completar, sin `tarea_carta` y con `aviso` si el filtro la habría descartado (D69). Con
    `cerrada` (el motivo), la oferta ya no está publicada y no se ha preparado nada (D71)."""
    tarea_carta: int | None = None
    aviso: str | None = None
    cerrada: str | None = None


class Preparacion(BaseModel):
    cv_id: int | None = None  # sin él, el CV predeterminado
    forzar: bool = False  # prepara aunque la oferta parezca cerrada (D71)


class Zona(BaseModel):
    zona: str
    ofertas: int
    lat: float
    lon: float
    mejor: int | None = None


class ResumenRadar(BaseModel):
    zonas: list[Zona]
    remotas: int


class ConfigWeb(BaseModel):
    """Lo que la interfaz necesita saber al arrancar."""
    mapa_teselas: str
    mapa_atribucion: str
    adzuna_configurada: bool
    proveedor_modelo: str
    demo: bool = False  # la demo pública (D77): datos inventados y solo algunas acciones
    paises_adzuna: list[str]
    paises_jooble: list[str]  # los que tienen clave en JOOBLE_CLAVES
    semilla_paises: list[str] = []  # SEMILLA_PAISES (D87)


class Salud(BaseModel):
    ofertas: int
    proveedor_modelo: str
    adzuna_configurada: bool


class AjusteVista(BaseModel):
    """Un ajuste para la página de Ajustes (D62). Un secreto nunca trae su valor: solo `puesto` y `final`."""
    clave: str
    grupo: Literal["modelo", "ofertas", "fuentes", "gmail", "mapa"]
    tipo: str
    opciones: list[str]
    secreto: bool
    origen: Literal["ajustes", "env", "defecto"]
    valor: str | None  # None si es secreto
    puesto: bool
    final: str | None  # 4 últimos caracteres de un secreto largo
    ilegible: bool  # secreto guardado que ya no se puede descifrar (clave de cifrado cambiada o perdida)
    minimo: int | None = None
    maximo: int | None = None


class CambioAjustes(BaseModel):
    """Claves que cambian; `null` o "" quita el ajuste (vuelve el del .env o el valor por defecto)."""
    cambios: dict[str, str | None] = Field(max_length=50)


class Prueba(BaseModel):
    ok: bool
    mensaje: str


class EstadoGmail(BaseModel):
    configurado: bool  # cuenta y contraseña de aplicación puestas (en Ajustes o en .env)
    cuenta: str | None
    etiqueta: str


class ResultadoGmail(BaseModel):
    """Resultado de la tarea de leer alertas (`/fuentes/gmail/scan`)."""
    correos: int
    procesados: int
    fallidos: int
    ofertas_nuevas: int
    aptas: int


class Paso(BaseModel):
    id: Literal["modelo", "cv", "navegador", "fuente", "busqueda", "ofertas"]
    variante: str  # cuál de los textos del paso toca (la interfaz lo escribe en su idioma, D64)
    valores: dict[str, str]  # lo que va dentro del texto: url, nombre, n
    titulo: str  # en español
    hecho: bool
    detalle: str
    enlace: str  # ruta de la interfaz donde se arregla
    esencial: bool  # sin él no se puede analizar ni preparar


class PrimerosPasos(BaseModel):
    pasos: list[Paso]
    listo: bool  # están hechos los esenciales
