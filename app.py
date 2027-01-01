from datetime import datetime, timedelta
import streamlit as st
import math, json, urllib.request, os
from datos import DATOS_DEMO_HOY
from motor import calcular_partido, prob_over, cuota_a_prob, guardar_pick, cargar_picks, ARCHIVO_PICKS

st.set_page_config(page_title="NBA IA Pro", page_icon="🏀", layout="wide")
st.title("🏀 Pronósticos NBA & Player Props")
st.caption("Actualización diaria automática • Probabilidad real vs. Cuota de casa")

@st.cache_data(ttl=600)
def obtener_cartelera_en_vivo(fecha_str=None):
    url = "".join(["https://", "site.api.", "espn", ".com/apis/site/v2/sports/basketball/nba/scoreboard"]) + (f"?dates={fecha_str}" if fecha_str else "")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        data = json.loads(r.read().decode())
    lista = []
    mapa_cat = {"pointsPerGame": ("Puntos", 5.5), "reboundsPerGame": ("Rebotes", 2.7), "assistsPerGame": ("Asistencias", 2.3)}
    for ev in data.get("events", []):
        comp = ev["competitions"][0]
        h = next(c for c in comp["competitors"] if c["homeAway"] == "home")
        a = next(c for c in comp["competitors"] if c["homeAway"] == "away")
        h_ab, a_ab = h["team"]["abbreviation"], a["team"]["abbreviation"]
        get_st = lambda tm, nm, df: next((float(s["displayValue"]) for s in tm.get("statistics", []) if s.get("name") == nm), df)
        odds = comp.get("odds", [])
        ml_h = int(odds[0]["moneyline"]["home"]["close"]["odds"].replace("+", "")) if odds and "moneyline" in odds[0] else -110
        ml_a = int(odds[0]["moneyline"]["away"]["close"]["odds"].replace("+", "")) if odds and "moneyline" in odds[0] else -110
        props = []
        for tm, eq, rv in [(h, h_ab, a_ab), (a, a_ab, h_ab)]:
            for lg in tm.get("leaders", []):
                if lg.get("name") in mapa_cat and lg.get("leaders"):
                    cn, sd = mapa_cat[lg["name"]]
                    props.append({"jugador": lg["leaders"][0]["athlete"]["displayName"], "equipo": eq, "rival": rv, "cat": cn, "prom": round(float(lg["leaders"][0]["value"]), 1), "std": sd})
        lista.append({
            "id": ev["id"], "home_name": h["team"]["displayName"], "home_abbr": h_ab,
            "home_record": h.get("records", [{"summary": "15-15"}])[0]["summary"], "home_ppg": get_st(h, "avgPoints", 112.0), "home_fg": get_st(h, "fieldGoalPct", 46.0),
            "away_name": a["team"]["displayName"], "away_abbr": a_ab,
            "away_record": a.get("records", [{"summary": "15-15"}])[0]["summary"], "away_ppg": get_st(a, "avgPoints", 112.0), "away_fg": get_st(a, "fieldGoalPct", 46.0),
            "status": ev["status"]["type"]["shortDetail"], "odds_detail": odds[0].get("details", "N/A") if odds else "N/A",
            "over_under": odds[0].get("overUnder", 225.0) if odds else 225.0, "ml_home": ml_h, "ml_away": ml_a, "props": props
        })
    return lista

fecha_cal = st.date_input("📅 Selecciona la fecha de la jornada:", value=datetime.now().date())
fecha_elegida = fecha_cal.strftime("%Y%m%d")
try:
    partidos = obtener_cartelera_en_vivo(fecha_elegida)
    st.sidebar.success("🟢 Conectado en vivo (Auto-actualizable)")
except Exception as e:
    st.error(f'Error conexión: {e}')
    partidos = DATOS_DEMO_HOY
    st.sidebar.info("🟡 Modo local (En la nube se conecta solo)")

umbral = st.sidebar.slider("Alertar si la ventaja supera (%):", 0.0, 15.0, 3.0, 0.5)
tab1, tab2, tab3 = st.tabs(["🏆 Partidos", "🎯 Jugadores (Props)", "📒 Mis Picks"])

with tab1:
    for p in partidos:
        prob_h, prob_a, total_ia = calcular_partido(p)
        diff_tot = round(total_ia - float(p["over_under"]), 1)
        fav = p["home_abbr"] if prob_h >= 0.5 else p["away_abbr"]
        with st.container(border=True):
            st.markdown(f"### {p['away_name']} ({p['away_record']}) 🆚 {p['home_name']} ({p['home_record']})")
            st.caption(f"🕒 {p['status']}  |  📊 Línea: **{p['odds_detail']}**  |  🎯 Total Casa: **{p['over_under']} pts**")
            m1, m2, m3 = st.columns(3)
            m1.metric("Ganador según IA", fav, f"{max(prob_h, prob_a)*100:.1f}% probabilidad")
            m2.metric("Total Puntos IA", f"{total_ia} pts", f"{diff_tot:+.1f} vs casa")
            lado = m3.radio("¿A quién evalúas?", [p["home_abbr"], p["away_abbr"]], horizontal=True, key=f"r_{p['id']}")
            m_def = p["ml_home"] if lado == p["home_abbr"] else p["ml_away"]
            p_sel = prob_h if lado == p["home_abbr"] else prob_a
            momio = m3.number_input("Momio casa:", value=m_def, step=5, key=f"m_{p['id']}")
            edge = (p_sel - cuota_a_prob(momio)) * 100
            c_res, c_btn = st.columns([3, 1])
            if edge >= umbral:
                c_res.success(f"✅ **BUENA APUESTA en {lado}:** IA ve {p_sel*100:.1f}% vs {cuota_a_prob(momio)*100:.1f}% casa (**+{edge:.1f}% ventaja**).")
            else:
                c_res.warning(f"⚠️ **No conviene {lado}:** Ventaja insuficiente ({edge:+.1f}%).")
            if c_btn.button("💾 Guardar Pick", key=f"s1_{p['id']}"):
                guardar_pick(f"{p['away_abbr']} @ {p['home_abbr']}", f"Ganador: {lado}", momio, p_sel, edge)
                st.toast(f"Pick guardado: {lado}")

with tab2:
    with st.expander("➕ Simulador Libre (Cualquier jugador + Ajuste por Lesionados)"):
        sc1, sc2, sc3, sc4 = st.columns(4)
        s_nom = sc1.text_input("Jugador:", "Jaylen Brown")
        s_cat = sc2.selectbox("Estadística:", ["Puntos", "Rebotes", "Asistencias"])
        s_prom = sc3.number_input("Promedio real:", value=22.5, step=0.5)
        s_lesion = sc4.selectbox("¿Falta estrella?", ["No", "Sí (+12% uso)", "Juego rápido (+6%)"])
        sc5, sc6, sc7 = st.columns(3)
        s_linea = sc5.number_input("Línea casa:", value=23.5, step=0.5)
        s_momio = sc6.number_input("Momio:", value=-110, step=5)
        mult = 1.12 if "12%" in s_lesion else (1.06 if "6%" in s_lesion else 1.0)
        proy_l = round(s_prom * mult, 1)
        p_ov = prob_over(proy_l, s_linea, {"Puntos": 5.5, "Rebotes": 2.7, "Asistencias": 2.3}[s_cat])
        e_ov, e_un = (p_ov - cuota_a_prob(s_momio)) * 100, ((1 - p_ov) - cuota_a_prob(s_momio)) * 100
        sc7.metric("Proyección IA", f"{proy_l}", f"Over {p_ov*100:.1f}% | Under {(1-p_ov)*100:.1f}%")
        if e_ov >= umbral: st.success(f"✅ Conviene **OVER {s_linea}** en {s_nom} (+{e_ov:.1f}%)")
        elif e_un >= umbral: st.success(f"✅ Conviene **UNDER {s_linea}** en {s_nom} (+{e_un:.1f}%)")
        else: st.info("⚖️ Línea justa")

    st.divider()
    f1, f2 = st.columns(2)
    cat_f = f1.selectbox("Ver estadística:", ["Todas", "Puntos", "Rebotes", "Asistencias"])
    part_f = f2.selectbox("Ver partido:", ["Todos"] + [f"{p['away_abbr']} @ {p['home_abbr']}" for p in partidos])
    for p in partidos:
        match = f"{p['away_abbr']} @ {p['home_abbr']}"
        if part_f != "Todos" and part_f != match: continue
        _, _, tot_ia = calcular_partido(p)
        for i, pr in enumerate(p.get("props", [])):
            if cat_f != "Todas" and pr["cat"] != cat_f: continue
            proy = round(pr["prom"] * (tot_ia / 220.0), 1)
            l_def = math.floor(pr["prom"]) + 0.5
            with st.container(border=True):
                c1, c2, c3 = st.columns([2.2, 1.5, 2.3])
                c1.markdown(f"#### {pr['jugador']} ({pr['equipo']} vs {pr['rival']})")
                c1.write(f"📌 **{pr['cat']}** | Promedio: **{pr['prom']}** → IA: **{proy}**")
                l_in = c2.number_input("Línea Casa:", value=float(l_def), step=0.5, key=f"l_{p['id']}_{i}")
                m_in = c2.number_input("Momio:", value=-110, step=5, key=f"m_{p['id']}_{i}")
                po = prob_over(proy, l_in, pr["std"])
                eo, eu = (po - cuota_a_prob(m_in)) * 100, ((1 - po) - cuota_a_prob(m_in)) * 100
                if eo >= umbral: c3.success(f"✅ **OVER {l_in}** ({po*100:.1f}% | **+{eo:.1f}%**)")
                elif eu >= umbral: c3.success(f"✅ **UNDER {l_in}** ({(1-po)*100:.1f}% | **+{eu:.1f}%**)")
                else: c3.info(f"⚖️ **No jugar** — Over: {po*100:.1f}% | Under: {(1-po)*100:.1f}%")

with tab3:
    df_p = cargar_picks()
    if not df_p: st.info("Aún no has guardado jugadas.")
    else:
        st.dataframe(df_p, use_container_width=True)
        if st.button("🗑️ Borrar historial"):
            if os.path.exists(ARCHIVO_PICKS): os.remove(ARCHIVO_PICKS); st.rerun()
