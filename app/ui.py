"""Interfaz Streamlit: chat para diseñar un mueble de melamina."""
from __future__ import annotations

import streamlit as st

from app import cliente_api

ETIQUETAS = {"conversando": "Conversando", "esperando_aprobacion": "Esperando tu aprobación",
             "finalizado": "Finalizado", "descartado": "Descartado"}
SALUDO = "¡Hola! Contame qué mueble querés armar y lo vamos diseñando juntos."


def _inicializar() -> None:
    st.session_state.setdefault("proyecto_id", None)
    st.session_state.setdefault("mensajes", [])
    st.session_state.setdefault("estado", "conversando")
    st.session_state.setdefault("resumen", None)
    st.session_state.setdefault("planilla", None)
    st.session_state.setdefault("planos", None)


def _nuevo_proyecto() -> None:
    for k in ("proyecto_id", "mensajes", "estado", "resumen", "planilla", "planos", "comentario"):
        st.session_state.pop(k, None)
    _inicializar()


def _aplicar(resp: dict) -> None:
    ss = st.session_state
    ss.proyecto_id = resp["proyecto_id"]
    ss.mensajes.append({"rol": "asistente", "contenido": resp["respuesta"]})
    ss.estado = resp["estado"]
    ss.resumen = resp.get("resumen") or ss.resumen
    if ss.estado != "finalizado":
        ss.planilla = None
        ss.planos = None


def _abrir(proyecto_id: str) -> None:
    try:
        datos = cliente_api.obtener_proyecto(proyecto_id)
    except cliente_api.ErrorAPI as e:
        st.error(str(e))
        return
    _nuevo_proyecto()
    ss = st.session_state
    ss.proyecto_id = datos["id"]
    ss.mensajes = [{"rol": m["rol"], "contenido": m["contenido"]} for m in datos.get("mensajes") or []]
    ss.estado = datos.get("estado") or "conversando"
    ss.resumen = datos.get("resumen")
    st.rerun()


def _mis_proyectos() -> None:
    try:
        proyectos = cliente_api.listar_proyectos()
    except cliente_api.ErrorAPI:
        st.caption("No pude cargar tus proyectos guardados.")
        return
    if not proyectos:
        st.caption("Todavía no hay proyectos guardados.")
        return
    nombres = {p["id"]: f"{p['nombre']} · {ETIQUETAS.get(p['estado'], p['estado'])}"
               for p in proyectos}
    elegido = st.selectbox("Mis proyectos", list(nombres), format_func=nombres.get, index=None,
                           placeholder="Elegí un proyecto guardado", key="proyecto_elegido")
    if st.button("Abrir proyecto", disabled=elegido is None, width="stretch"):
        _abrir(elegido)


def _panel() -> None:
    ss = st.session_state
    with st.sidebar:
        st.header("Tu proyecto")
        st.button("Nuevo proyecto", on_click=_nuevo_proyecto, width="stretch")
        _mis_proyectos()
        st.markdown(f"**Estado:** :blue-badge[{ETIQUETAS.get(ss.estado, ss.estado)}]")
        r = ss.resumen
        if not r:
            st.caption("Todavía no hay un despiece. Seguí charlando y te lo muestro acá.")
            return
        st.subheader("Piezas")
        st.dataframe([{"Designación": p.get("designacion"), "Cantidad": p.get("cantidad"),
                       "Medidas": p.get("medidas"), "Material": p.get("material")}
                      for p in r.get("piezas", [])], hide_index=True, width="stretch")
        if r.get("herrajes"):
            st.subheader("Herrajes")
            st.dataframe(r["herrajes"], hide_index=True, width="stretch")
        if r.get("placas"):
            st.subheader("Placas")
            st.write(", ".join(r["placas"]))
        for a in r.get("advertencias") or []:
            st.warning(a)


def _decidir(decision: str, comentario: str) -> None:
    ss = st.session_state
    try:
        _aplicar(cliente_api.enviar_decision(ss.proyecto_id, decision, comentario))
    except cliente_api.ErrorAPI as e:
        st.error(str(e))
        return
    st.rerun()


def _aprobacion() -> None:
    st.info("Revisá el despiece del panel lateral y decidí cómo seguir.")
    comentario = st.text_area("¿Qué querés cambiar?", key="comentario")
    c1, c2, c3 = st.columns(3)
    if c1.button("Aprobar", type="primary", width="stretch"):
        _decidir("aprobar", comentario.strip())
    if c2.button("Modificar", width="stretch"):
        if comentario.strip():
            _decidir("modificar", comentario.strip())
        else:
            st.error("Contame qué querés cambiar para poder modificar el despiece.")
    if c3.button("Rechazar", width="stretch"):
        _decidir("rechazar", comentario.strip())


def _finalizado() -> None:
    ss = st.session_state
    if ss.planilla is None:
        try:
            ss.planilla = cliente_api.descargar_planilla(ss.proyecto_id)
        except cliente_api.ErrorAPI as e:
            st.error(str(e))
            return
    st.download_button("Descargar planilla de corte (CSV)", ss.planilla,
                       file_name=f"planilla-{ss.proyecto_id}.csv", mime="text/csv")
    if ss.planos is None:
        try:
            ss.planos = cliente_api.obtener_planos(ss.proyecto_id)
        except cliente_api.ErrorAPI as e:
            st.error(str(e))
            return
    with st.expander("Planos de corte", expanded=True):
        por_material = ss.planos.get("placas_por_material") or {}
        if por_material:
            st.markdown("**Placas necesarias:** " + ", ".join(
                f"{m}: {n}" for m, n in por_material.items()))
        for svg in ss.planos.get("planos", []):
            st.image(svg)


def main() -> None:
    st.set_page_config(page_title="Diseñá tu mueble", page_icon="🪑", layout="wide")
    _inicializar()
    ss = st.session_state
    st.title("Diseñá tu mueble")
    _panel()
    with st.chat_message("assistant"):
        st.write(SALUDO)
    for m in ss.mensajes:
        with st.chat_message("user" if m["rol"] == "usuario" else "assistant"):
            st.write(m["contenido"])
    if ss.estado == "esperando_aprobacion":
        _aprobacion()
        return
    if ss.estado == "finalizado":
        _finalizado()
    if ss.estado in ("finalizado", "descartado"):
        st.info("Este proyecto está cerrado. Para empezar otro, usá «Nuevo proyecto».")
        return
    texto = st.chat_input("Escribí tu mensaje")
    if texto:
        ss.mensajes.append({"rol": "usuario", "contenido": texto})
        try:
            _aplicar(cliente_api.enviar_mensaje(ss.proyecto_id, texto))
        except cliente_api.ErrorAPI as e:
            st.error(str(e))
            return
        st.rerun()


main()
