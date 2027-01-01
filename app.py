import requests
from datetime import datetime, timedelta
import streamlit as st
import math, json, urllib.request, os
from datos import DATOS_DEMO_HOY
from motor import calcular_partido, prob_over, cuota_a_prob, guardar_pick, cargar_picks, ARCHIVO_PICKS

if "pool_parley" not in st.session_state: st.session_state["pool_parley"] = []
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
    st.caption('⚠️ Modo offline/VPN: usando datos locales.')
    partidos = DATOS_DEMO_HOY
    st.sidebar.info("🟡 Modo local (En la nube se conecta solo)")

umbral = st.sidebar.slider("Alertar si la ventaja supera (%):", 0.0, 15.0, 3.0, 0.5)
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["🏆 NBA", "🎯 Props", "📒 Picks", "🧮 Sim NBA", "⚽ Fútbol", "🔥 Parley"])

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
    st.subheader("📒 Mis Picks y Rendimiento")
    picks = cargar_picks()
    if not picks:
        st.info("Aún no has guardado jugadas.")
    else:
        total_p = len(picks)
        ganados = sum(1 for x in picks if x.get("Estado") == "Ganada")
        perdidos = sum(1 for x in picks if x.get("Estado") == "Perdida")
        resueltos = ganados + perdidos
        tasa = (ganados / resueltos * 100) if resueltos > 0 else 0.0
        k1, k2, k3 = st.columns(3)
        k1.metric("Total Jugadas", total_p)
        k2.metric("Ganadas / Perdidas", f"{ganados}G - {perdidos}P")
        k3.metric("% Acierto", f"{tasa:.1f}%")
        st.dataframe(picks, use_container_width=True)
        if st.button("🗑️ Limpiar historial de picks"):
            import os
            if os.path.exists(ARCHIVO_PICKS):
                os.remove(ARCHIVO_PICKS)
            st.rerun()

with tab4:
    st.subheader("🧮 Simulador Pro (Local vs. Visita)")

    @st.cache_data(ttl=3600)
    def cargar_stats_nba():
        db = {}
        try:
            p = "."
            b = "/"
            url = "https:" + b + b + "site" + p + "api" + p + "espn" + p + "com" + b + "apis" + b + "site" + p + "v2" + b + "sports" + p + "basketball" + p + "nba" + p + "teams"
            hdr = {"User-Agent": "Mozilla/5.0 (Linux; Android 13)"}
            res = requests.get(url, headers=hdr, timeout=8).json()
            for t in res["sports"][0]["leagues"][0]["teams"]:
                tm = t["team"]
                nombre = tm["displayName"]
                tid = tm["id"]
                rec, ppg, opp, fg = "20-20", 112.0, 112.0, 46.5
                try:
                    det = requests.get(f"{url}/{tid}", headers=hdr, timeout=5).json()["team"]
                    rec = det.get("record", {}).get("items", [{}])[0].get("summary", "20-20")
                    for st_item in det.get("record", {}).get("items", [{}])[0].get("stats", []):
                        if st_item.get("name") == "avgPointsFor":
                            ppg = float(st_item.get("value", 112.0))
                        elif st_item.get("name") == "avgPointsAgainst":
                            opp = float(st_item.get("value", 112.0))
                except Exception:
                    pass
                db[nombre] = {"rec": rec, "ppg": ppg, "opp": opp, "fg": fg}
        except Exception:
            pass
        if not db:
            respaldo_real = {
                "Oklahoma City Thunder": {"rec": "28-5", "ppg": 116.5, "opp": 103.5, "fg": 47.8},
                "Cleveland Cavaliers": {"rec": "29-4", "ppg": 122.4, "opp": 110.8, "fg": 50.1},
                "Boston Celtics": {"rec": "25-9", "ppg": 118.9, "opp": 108.5, "fg": 46.5},
                "Memphis Grizzlies": {"rec": "23-11", "ppg": 123.1, "opp": 114.2, "fg": 48.6},
                "Houston Rockets": {"rec": "22-11", "ppg": 113.2, "opp": 106.8, "fg": 44.8},
                "New York Knicks": {"rec": "24-10", "ppg": 117.8, "opp": 110.4, "fg": 49.4},
                "Dallas Mavericks": {"rec": "20-14", "ppg": 117.5, "opp": 112.6, "fg": 48.4},
                "Denver Nuggets": {"rec": "19-13", "ppg": 120.2, "opp": 116.8, "fg": 49.8},
                "Los Angeles Lakers": {"rec": "19-14", "ppg": 112.4, "opp": 113.9, "fg": 47.5},
                "LA Clippers": {"rec": "19-15", "ppg": 109.5, "opp": 107.8, "fg": 46.8},
                "Orlando Magic": {"rec": "20-15", "ppg": 105.8, "opp": 103.9, "fg": 44.9},
                "Milwaukee Bucks": {"rec": "17-15", "ppg": 113.8, "opp": 112.1, "fg": 48.2},
                "Miami Heat": {"rec": "17-15", "ppg": 110.9, "opp": 109.8, "fg": 45.7},
                "San Antonio Spurs": {"rec": "17-16", "ppg": 112.6, "opp": 113.1, "fg": 46.2},
                "Minnesota Timberwolves": {"rec": "17-16", "ppg": 109.4, "opp": 107.9, "fg": 46.1},
                "Atlanta Hawks": {"rec": "18-16", "ppg": 117.9, "opp": 118.8, "fg": 46.9},
                "Indiana Pacers": {"rec": "16-18", "ppg": 115.6, "opp": 117.4, "fg": 48.9},
                "Golden State Warriors": {"rec": "16-16", "ppg": 112.1, "opp": 111.5, "fg": 45.2},
                "Phoenix Suns": {"rec": "15-17", "ppg": 112.3, "opp": 114.2, "fg": 47.1},
                "Detroit Pistons": {"rec": "15-18", "ppg": 111.8, "opp": 113.6, "fg": 46.7},
                "Chicago Bulls": {"rec": "15-19", "ppg": 117.4, "opp": 120.9, "fg": 47.2},
                "Sacramento Kings": {"rec": "15-19", "ppg": 115.8, "opp": 115.2, "fg": 47.6},
                "Philadelphia 76ers": {"rec": "13-19", "ppg": 107.4, "opp": 110.8, "fg": 44.8},
                "Brooklyn Nets": {"rec": "13-21", "ppg": 107.9, "opp": 113.8, "fg": 44.9},
                "Portland Trail Blazers": {"rec": "11-22", "ppg": 108.1, "opp": 116.4, "fg": 44.7},
                "Toronto Raptors": {"rec": "8-26", "ppg": 111.6, "opp": 118.9, "fg": 46.3},
                "Utah Jazz": {"rec": "8-25", "ppg": 111.4, "opp": 119.8, "fg": 45.6},
                "Charlotte Hornets": {"rec": "7-25", "ppg": 106.4, "opp": 113.5, "fg": 43.1},
                "New Orleans Pelicans": {"rec": "5-29", "ppg": 107.2, "opp": 118.6, "fg": 44.2},
                "Washington Wizards": {"rec": "6-26", "ppg": 108.9, "opp": 121.4, "fg": 44.5}
            }
            db = respaldo_real
        return db

    stats_db = cargar_stats_nba()
    lista_eq = sorted(list(stats_db.keys()))

    impacto_bajas = {
        "Equipo Completo (0 pts)": 0.0,
        "1 Titular fuera (-3.5 pts)": -3.5,
        "Estrella principal fuera (-6.5 pts)": -6.5,
        "2+ Titulares / Estrella + Titular (-9.0 pts)": -9.0
    }

    impacto_fatiga = {
        "Descansado (1+ días)": 0.0,
        "Back-to-Back en Casa (Jugó ayer -2.5)": -2.5,
        "Back-to-Back Visita + Viaje (-4.5)": -4.5
    }

    c1, c2 = st.columns(2)
    with c1:
        eq_local = st.selectbox("1️⃣ Local (Arriba)", lista_eq, index=lista_eq.index("Utah Jazz") if "Utah Jazz" in lista_eq else 0)
        cuota_local = st.number_input("Cuota 1 (Local)", value=4.00, min_value=1.01, step=0.05)
        baja_loc = st.selectbox("🚑 Bajas Local", list(impacto_bajas.keys()), index=0)
        fat_loc = st.selectbox("😴 Descanso Local", list(impacto_fatiga.keys()), index=0)
    with c2:
        eq_visita = st.selectbox("2️⃣ Visitante (Abajo)", lista_eq, index=lista_eq.index("Boston Celtics") if "Boston Celtics" in lista_eq else 1)
        cuota_visita = st.number_input("Cuota 2 (Visita)", value=1.29, min_value=1.01, step=0.05)
        baja_vis = st.selectbox("🚑 Bajas Visita", list(impacto_bajas.keys()), index=0)
        fat_vis = st.selectbox("😴 Descanso Visita", list(impacto_fatiga.keys()), index=0)

    linea_manual = st.number_input("🎯 Línea Total Casa (Over/Under)", value=224.5, step=0.5)

    d_loc = stats_db[eq_local]
    d_vis = stats_db[eq_visita]

    ppg_loc_adj = round(d_loc["ppg"] + impacto_bajas[baja_loc] + impacto_fatiga[fat_loc], 1)
    ppg_vis_adj = round(d_vis["ppg"] + impacto_bajas[baja_vis] + impacto_fatiga[fat_vis], 1)

    st.caption(f"📊 **{eq_local}** ({d_loc['rec']} | Anota: {ppg_loc_adj} / Recibe: {d_loc['opp']:.1f}) vs **{eq_visita}** ({d_vis['rec']} | Anota: {ppg_vis_adj} / Recibe: {d_vis['opp']:.1f})")

    p_sim = {
        "home_record": d_loc["rec"], "away_record": d_vis["rec"],
        "home_fg": d_loc["fg"], "away_fg": d_vis["fg"],
        "home_ppg": ppg_loc_adj, "away_ppg": ppg_vis_adj
    }
    prob_loc, prob_vis, _ = calcular_partido(p_sim)
    tot_ia = round(((ppg_loc_adj + d_vis["opp"]) / 2.0) + ((ppg_vis_adj + d_loc["opp"]) / 2.0), 1)

    prob_casa_loc = 1.0 / cuota_local
    prob_casa_vis = 1.0 / cuota_visita
    vent_loc = (prob_loc - prob_casa_loc) * 100
    vent_vis = (prob_vis - prob_casa_vis) * 100

    def kelly_cuarto(prob, cuota):
        b = cuota - 1.0
        q = 1.0 - prob
        k = ((b * prob) - q) / b
        return min(max(k * 0.25 * 100, 0.0), 5.0)

    st.markdown("---")
    pts_loc_proy = (ppg_loc_adj + d_vis["opp"]) / 2.0 + 1.5
    pts_vis_proy = (ppg_vis_adj + d_loc["opp"]) / 2.0 - 1.5
    spread_ia = round(pts_vis_proy - pts_loc_proy, 1)
    fav_spread = f"{eq_local.split()[-1]} {-abs(spread_ia)}" if spread_ia > 0 else f"{eq_visita.split()[-1]} {-abs(spread_ia)}"

    m1, m2, m3 = st.columns(3)
    m1.metric(f"🏠 {eq_local.split()[-1]}", f"{prob_loc*100:.1f}%", f"{vent_loc:+.1f}% vs cuota")
    m2.metric(f"✈️ {eq_visita.split()[-1]}", f"{prob_vis*100:.1f}%", f"{vent_vis:+.1f}% vs cuota")
    dif_puntos = round(abs((prob_loc - prob_vis) * 14.0), 1)
    fav_nom = eq_local.split()[-1] if prob_loc >= prob_vis else eq_visita.split()[-1]
    dog_nom = eq_visita.split()[-1] if prob_loc >= prob_vis else eq_local.split()[-1]
    handicap_seguro = max(int(dif_puntos - 3.5), 1) + 0.5
    m3.metric("📊 Total IA", f"{tot_ia} pts", f"{fav_nom} gana por ~{dif_puntos} pts")

    if vent_loc >= 3.0:
        stake_k = kelly_cuarto(prob_loc, cuota_local)
        st.success(f"✅ VENTAJA EN LOCAL ({eq_local}): IA ve {prob_loc*100:.1f}% vs {prob_casa_loc*100:.1f}% cuota (+{vent_loc:.1f}%).\n\n💰 Gestión Kelly (25%): Sugiere arriesgar **{stake_k:.2f}%** de tu bankroll.")
    elif vent_vis >= 3.0:
        stake_k = kelly_cuarto(prob_vis, cuota_visita)
        st.success(f"✅ VENTAJA EN VISITA ({eq_visita}): IA ve {prob_vis*100:.1f}% vs {prob_casa_vis*100:.1f}% cuota (+{vent_vis:.1f}%).\n\n💰 Gestión Kelly (25%): Sugiere arriesgar **{stake_k:.2f}%** de tu bankroll.")
    else:
        st.warning("⚠️ Ninguna cuota supera el 3% de ventaja matemática tras ajustar bajas.")

    st.markdown(f"""
    <div style="background-color:#161B22; border-left:5px solid #A855F7; padding:14px 16px; border-radius:10px; margin-top:10px; margin-bottom:12px;">
        <div style="color:#FFFFFF; font-size:16px; font-weight:bold; margin-bottom:8px;">
            📏 Guía de Hándicap (Ventaja de Puntos)
        </div>
        <div style="color:#F8FAFC; font-size:15px; line-height:1.7;">
            La IA proyecta que <b style="color:#00E676;">{fav_nom}</b> ganará por unos <b>{dif_puntos} pts</b>.<br>
            • <b>Si vas con el Favorito:</b> <span style="color:#00E676; font-weight:bold;">{fav_nom} -{handicap_seguro}</span> <span style="color:#94A3B8;">(gana por {int(handicap_seguro)+1}+ pts)</span><br>
            • <b>Si cubres al No Favorito:</b> <span style="color:#FACC15; font-weight:bold;">{dog_nom} +{int(dif_puntos + 4.5) + 0.5}</span> <span style="color:#94A3B8;">(puede perder hasta por {int(dif_puntos + 4.5)} pts)</span>
        </div>
    </div>
    """, unsafe_allow_html=True)




    st.markdown("---")
    st.subheader("⏱️ Proyección Estadística 1er Cuarto (1Q) y 1ra Mitad")
    pts_loc_1q = round(((ppg_loc_adj + d_vis["opp"]) / 2.0) * 0.255, 1)
    pts_vis_1q = round(((ppg_vis_adj + d_loc["opp"]) / 2.0) * 0.255, 1)
    tot_1q = round(pts_loc_1q + pts_vis_1q, 1)
    tot_1h = round(tot_ia * 0.506, 1)
    linea_segura_1q = int(tot_1q - 2.5) + 0.5

    q1, q2, q3 = st.columns(3)
    q1.metric("1Q Local / Visita", f"{pts_loc_1q} / {pts_vis_1q}", "Pts esperados 1Q")
    q2.metric("Total 1er Cuarto", f"{tot_1q} pts", f"Sug. Over {linea_segura_1q}")
    q3.metric("Total 1ra Mitad", f"{tot_1h} pts", "50.6% del partido")
    st.caption(f"📈 Cálculo basado en ritmo ofensivo/defensivo titular (factor 1Q: 25.5% sin rotaciones de banca).")

    st.markdown("---")
    st.subheader("🔥 Complementos para Subir Cuota (Figuras del Partido)")
    figuras_equipo = {
        "Atlanta Hawks": ("Trae Young", 23.5, 3.2, 11.8),
        "Boston Celtics": ("Jayson Tatum", 28.4, 8.8, 5.6),
        "Brooklyn Nets": ("Cam Thomas", 24.5, 3.4, 3.3),
        "Charlotte Hornets": ("LaMelo Ball", 29.5, 5.3, 7.4),
        "Chicago Bulls": ("Zach LaVine", 22.8, 4.5, 4.3),
        "Cleveland Cavaliers": ("Donovan Mitchell", 24.0, 4.5, 4.7),
        "Dallas Mavericks": ("Luka Doncic", 29.1, 8.4, 8.1),
        "Denver Nuggets": ("Nikola Jokic", 30.8, 12.8, 9.8),
        "Detroit Pistons": ("Cade Cunningham", 24.1, 6.6, 9.4),
        "Golden State Warriors": ("Stephen Curry", 22.8, 4.9, 6.4),
        "Houston Rockets": ("Alperen Sengun", 19.1, 10.5, 5.0),
        "Indiana Pacers": ("Tyrese Haliburton", 18.2, 3.7, 8.8),
        "LA Clippers": ("James Harden", 21.8, 6.1, 8.1),
        "Los Angeles Lakers": ("LeBron James", 23.8, 7.7, 8.9),
        "Memphis Grizzlies": ("Ja Morant", 21.4, 4.3, 7.6),
        "Miami Heat": ("Tyler Herro", 23.9, 5.5, 5.1),
        "Milwaukee Bucks": ("Giannis Antetokounmpo", 32.1, 11.6, 6.1),
        "Minnesota Timberwolves": ("Anthony Edwards", 25.6, 5.7, 4.1),
        "New Orleans Pelicans": ("Zion Williamson", 22.7, 7.2, 4.8),
        "New York Knicks": ("Jalen Brunson", 25.4, 3.0, 7.6),
        "Oklahoma City Thunder": ("Shai Gilgeous-Alexander", 31.2, 5.5, 6.2),
        "Orlando Magic": ("Franz Wagner", 24.4, 5.6, 5.7),
        "Philadelphia 76ers": ("Tyrese Maxey", 25.5, 3.5, 5.4),
        "Phoenix Suns": ("Kevin Durant", 27.3, 6.4, 4.2),
        "Portland Trail Blazers": ("Anfernee Simons", 18.6, 2.7, 4.9),
        "Sacramento Kings": ("De'Aaron Fox", 26.5, 5.0, 6.2),
        "San Antonio Spurs": ("Victor Wembanyama", 25.2, 10.6, 3.9),
        "Toronto Raptors": ("Scottie Barnes", 20.1, 8.1, 6.6),
        "Utah Jazz": ("Lauri Markkanen", 19.8, 6.2, 1.8),
        "Washington Wizards": ("Jordan Poole", 21.2, 2.8, 4.9)
    }

    for etiqueta, eq_nom in [("🏠 Local", eq_local), ("✈️ Visita", eq_visita)]:
        nom_j, p_avg, r_avg, a_avg = figuras_equipo.get(eq_nom, ("Figura Equipo", 20.0, 6.0, 4.0))
        l_pts = max(int(p_avg - 3.5), 10) + 0.5
        l_reb = max(int(r_avg - 1.5), 2) + 0.5
        l_ast = max(int(a_avg - 1.2), 1) + 0.5 if a_avg >= 2.5 else 1.5
        borde = "#00E676" if "Visita" in etiqueta else "#38BDF8"
        st.markdown(f"""
        <div style="background-color:#161B22; border-left:5px solid {borde}; padding:14px 16px; border-radius:10px; margin-bottom:12px;">
            <div style="color:#FFFFFF; font-size:16px; font-weight:bold; margin-bottom:8px;">
                {etiqueta} — <span style="color:{borde};">{nom_j}</span> <span style="color:#CBD5E1; font-size:13px;">({eq_nom})</span>
            </div>
            <div style="color:#F8FAFC; font-size:15px; line-height:1.7;">
                🏀 <b>Puntos:</b> <span style="color:#00E676; font-weight:bold;">Más de {l_pts}</span> <span style="color:#94A3B8;">(Prom: {p_avg})</span><br>
                🧲 <b>Rebotes:</b> <span style="color:#FACC15; font-weight:bold;">Más de {l_reb}</span> <span style="color:#94A3B8;">(Prom: {r_avg})</span><br>
                🎯 <b>Asistencias:</b> <span style="color:#38BDF8; font-weight:bold;">Más de {l_ast}</span> <span style="color:#94A3B8;">(Prom: {a_avg})</span>
            </div>
        </div>
        """, unsafe_allow_html=True)


    st.markdown("---")
    st.subheader("🤖 Constructor Automático (Bet Builder)")

    # Determinar equipo base con mayor probabilidad
    if prob_loc >= prob_vis:
        eq_base, prob_base, cuota_base, tag_base = eq_local, prob_loc, cuota_local, "Local"
    else:
        eq_base, prob_base, cuota_base, tag_base = eq_visita, prob_vis, cuota_visita, "Visita"

    nom_est, p_avg, r_avg, a_avg = figuras_equipo.get(eq_base, ("Figura", 20.0, 6.0, 4.0))
    l_pts = max(int(p_avg - 3.5), 10) + 0.5
    l_reb = max(int(r_avg - 1.5), 2) + 0.5
    l_ast = max(int(a_avg - 1.2), 1) + 0.5 if a_avg >= 2.5 else 1.5

    # Lógica estadística según margen esperado
    if prob_base >= 0.78:
        prop_elegido = f"{nom_est}: Más de {l_reb} Rebotes (Prom: {r_avg})"
        razon_prop = "Alta probabilidad de ventaja amplia; los rebotes se aseguran antes de posibles rotaciones finales."
    else:
        prop_elegido = f"{nom_est}: Más de {l_pts} Puntos (Prom: {p_avg})"
        razon_prop = "Partido competitivo esperado; la figura principal jugará minutos completos."

    dif_tot = tot_ia - linea_manual
    if dif_tot >= 3.5:
        extra_ritmo = f"⏱️ Total 1er Cuarto: Más de {linea_segura_1q} pts (Proy. 1Q: {tot_1q})"
    elif dif_tot <= -3.5:
        extra_ritmo = f"📉 Total Partido: Menos de {linea_manual + 3.5} pts (Proy. IA: {tot_ia})"
    else:
        extra_ritmo = f"🎯 Total Partido: Más de {int(tot_ia - 6.5) + 0.5} pts (Línea alternativa segura)"

    st.markdown(f"""
    <div style="background-color:#111827; border:2px solid #FACC15; padding:16px; border-radius:12px; margin-bottom:12px;">
        <div style="color:#FACC15; font-size:16px; font-weight:bold; margin-bottom:10px;">
            📋 Estructura Estadística Sugerida ({eq_base})
        </div>
        <div style="color:#FFFFFF; font-size:15px; line-height:1.8;">
            1️⃣ <b>Base:</b> <span style="color:#00E676; font-weight:bold;">Gana {eq_base}</span> <span style="color:#94A3B8;">({prob_base*100:.1f}% prob. | Cuota @{cuota_base})</span><br>
            2️⃣ <b>Jugador:</b> <span style="color:#FACC15; font-weight:bold;">{prop_elegido}</span><br>
            3️⃣ <b>Ritmo:</b> <span style="color:#38BDF8; font-weight:bold;">{extra_ritmo}</span>
        </div>
        <div style="color:#94A3B8; font-size:13px; margin-top:10px; border-top:1px solid #334155; padding-top:8px;">
            💡 <b>Criterio:</b> {razon_prop}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button(f"⭐ Guardar Combinada ({eq_base.split()[-1]} + Prop + Ritmo)"):
        guardar_pick(datetime.now().strftime("%Y-%m-%d"), f"{eq_visita} @ {eq_local}", f"Bet Builder: {eq_base} | {prop_elegido.split(' (')[0]}", cuota_base, f"{prob_base*100:.1f}%", "Combinada")
        st.toast("✅ Combinada guardada en Mis Picks")

    st.markdown("---")
    c_g1, c_g2 = st.columns(2)
    with c_g1:
        if st.button(f"💾 Guardar {eq_local.split()[-1]} (@{cuota_local})"):
            guardar_pick(datetime.now().strftime("%Y-%m-%d"), f"{eq_visita} @ {eq_local}", f"Gana {eq_local}", cuota_local, f"{prob_loc*100:.1f}%", f"{vent_loc:+.1f}%")
            st.toast("✅ Guardado en Mis Picks")
    with c_g2:
        if st.button(f"💾 Guardar {eq_visita.split()[-1]} (@{cuota_visita})"):
            guardar_pick(datetime.now().strftime("%Y-%m-%d"), f"{eq_visita} @ {eq_local}", f"Gana {eq_visita}", cuota_visita, f"{prob_vis*100:.1f}%", f"{vent_vis:+.1f}%")
            st.toast("✅ Guardado en Mis Picks")


with tab5:
    st.subheader("⚽ Fútbol Pro (Poisson + Remates + Goleadores)")
    import math
    from futbol_data import LIGAS_FUTBOL

    liga_sel = st.selectbox("🌍 Selecciona la Liga", list(LIGAS_FUTBOL.keys()))
    eqs_liga = sorted(list(LIGAS_FUTBOL[liga_sel].keys()))

    contexto_f = {
        "Partido Normal (1.0x)": 1.0,
        "🔒 Clásico / Partido Cerrado (-20% goles)": 0.80,
        "🚑 Goleador Estrella Fuera (-15% goles)": 0.85,
        "🔥 Partido Abierto / Necesidad (+12% goles)": 1.12
    }

    cf1, cf2 = st.columns(2)
    with cf1:
        f_loc = st.selectbox("1️⃣ Local (1)", eqs_liga, index=0)
        c_1 = st.number_input("Cuota Local (1)", value=1.95, min_value=1.01, step=0.05)
    with cf2:
        f_vis = st.selectbox("2️⃣ Visitante (2)", eqs_liga, index=1 if len(eqs_liga) > 1 else 0)
        c_2 = st.number_input("Cuota Visita (2)", value=3.80, min_value=1.01, step=0.05)

    cf3, cf4 = st.columns(2)
    with cf3:
        c_x = st.number_input("Cuota Empate (X)", value=3.40, min_value=1.01, step=0.05)
    with cf4:
        ctx_sel = st.selectbox("🧠 Contexto / Bajas", list(contexto_f.keys()), index=0)

    mult_ctx = contexto_f[ctx_sel]
    gf_l, gc_l, gol_l_def, prob_gol_l, tiros_l = LIGAS_FUTBOL[liga_sel][f_loc]
    gf_v, gc_v, gol_v_def, prob_gol_v, tiros_v = LIGAS_FUTBOL[liga_sel][f_vis]
    cg1, cg2 = st.columns(2)
    with cg1:
        gol_l = st.text_input("👟 Goleador Local (Editable)", value=gol_l_def)
    with cg2:
        gol_v = st.text_input("👟 Goleador Visita (Editable)", value=gol_v_def)

    lam_loc = ((gf_l + gc_v) / 2.0) * 1.12 * mult_ctx
    lam_vis = ((gf_v + gc_l) / 2.0) * 0.92 * mult_ctx
    tot_goles = round(lam_loc + lam_vis, 2)

    def poisson_p(lam, k):
        return (math.exp(-lam) * (lam ** k)) / math.factorial(k)

    p_1 = p_x = p_2 = p_over15 = p_over25 = p_btts = 0.0
    for i in range(8):
        for j in range(8):
            prob_ij = poisson_p(lam_loc, i) * poisson_p(lam_vis, j)
            if i > j: p_1 += prob_ij
            elif i == j: p_x += prob_ij
            else: p_2 += prob_ij
            if (i + j) >= 2: p_over15 += prob_ij
            if (i + j) >= 3: p_over25 += prob_ij
            if i >= 1 and j >= 1: p_btts += prob_ij

    p_gol_1t = 1.0 - math.exp(-(tot_goles * 0.44)); p_gol_loc05 = 1.0 - math.exp(-lam_loc); p_gol_vis05 = 1.0 - math.exp(-lam_vis)
    tiros_tot_loc = round(lam_loc * 3.1, 1)
    tiros_tot_vis = round(lam_vis * 3.1, 1)

    st.caption(f"📊 xG Ajustado: **{f_loc}** ({lam_loc:.2f}) vs **{f_vis}** ({lam_vis:.2f}) | Total: **{tot_goles} goles**")

    fm1, fm2, fm3 = st.columns(3)
    fm1.metric(f"1️⃣ {f_loc}", f"{p_1*100:.1f}%", f"{(p_1 - 1/c_1)*100:+.1f}% vs cuota")
    fm2.metric("🤝 Empate (X)", f"{p_x*100:.1f}%", f"{(p_x - 1/c_x)*100:+.1f}% vs cuota")
    fm3.metric(f"2️⃣ {f_vis}", f"{p_2*100:.1f}%", f"{(p_2 - 1/c_2)*100:+.1f}% vs cuota")

    st.markdown(f"""
    <div style="background-color:#161B22; border-left:5px solid #38BDF8; padding:14px 16px; border-radius:10px; margin-top:10px; margin-bottom:12px;">
        <div style="color:#FFFFFF; font-size:16px; font-weight:bold; margin-bottom:8px;">
            ⚽ Mercados de Goles y Remates (Poisson)
        </div>
        <div style="color:#F8FAFC; font-size:15px; line-height:1.7;">
            ⏱️ <b>Gol en 1er Tiempo (+0.5 1T):</b> <span style="color:#00E676; font-weight:bold;">{p_gol_1t*100:.1f}%</span><br>
            🔥 <b>Más de 1.5 Goles Partido:</b> <span style="color:#00E676; font-weight:bold;">{p_over15*100:.1f}%</span><br>
            🎯 <b>Más de 2.5 Goles Partido:</b> <span style="color:#FACC15; font-weight:bold;">{p_over25*100:.1f}%</span><br>
            ⚔️ <b>Ambos Anotan (BTTS):</b> <span style="color:#38BDF8; font-weight:bold;">{p_btts*100:.1f}%</span><br>
            🥅 <b>Remates al Arco Proyectados:</b> {f_loc} <b style="color:#FACC15;">~{tiros_tot_loc}</b> | {f_vis} <b style="color:#00E676;">~{tiros_tot_vis}</b>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("👟 Goleadores y Remates al Arco (Subir Cuota)")
    cg1, cg2 = st.columns(2)
    gol_l = cg1.text_input("Goleador Local", value=gol_l)
    gol_v = cg2.text_input("Goleador Visita", value=gol_v)
    for tag_f, eq_f, nom_g, p_gol, t_prom, lam_eq in [
        ("🏠 Local", f_loc, gol_l, prob_gol_l, tiros_l, lam_loc),
        ("✈️ Visita", f_vis, gol_v, prob_gol_v, tiros_v, lam_vis)
    ]:
        prob_anota_adj = min(round(p_gol * (lam_eq / 1.55) * 100, 1), 78.0)
        tiros_seg = 1.5 if t_prom >= 1.8 else 0.5
        borde_f = "#00E676" if "Visita" in tag_f else "#38BDF8"
        st.markdown(f"""
        <div style="background-color:#161B22; border-left:5px solid {borde_f}; padding:14px 16px; border-radius:10px; margin-bottom:10px;">
            <div style="color:#FFFFFF; font-size:16px; font-weight:bold; margin-bottom:6px;">
                {tag_f} — <span style="color:{borde_f};">{nom_g}</span> <span style="color:#CBD5E1; font-size:13px;">({eq_f})</span>
            </div>
            <div style="color:#F8FAFC; font-size:15px; line-height:1.7;">
                🎯 <b>Remates al Arco:</b> <span style="color:#FACC15; font-weight:bold;">Más de {tiros_seg}</span> <span style="color:#94A3B8;">(Prom: {t_prom}/partido)</span><br>
                ⚽ <b>Prob. Anotar Gol:</b> <span style="color:#00E676; font-weight:bold;">{prob_anota_adj}%</span> <span style="color:#94A3B8;">(Referencia partido)</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    if p_1 >= 0.56:
        base_f = f"Gana {f_loc} (1)"
        prob_f, cuota_f = p_1, c_1
    elif p_2 >= 0.54:
        base_f = f"Gana {f_vis} (2)"
        prob_f, cuota_f = p_2, c_2
    elif p_1 >= p_2:
        base_f = f"Doble Oportunidad: {f_loc} o Empate (1X)"
        prob_f, cuota_f = (p_1 + p_x), c_1
    else:
        base_f = f"Doble Oportunidad: {f_vis} o Empate (X2)"
        prob_f, cuota_f = (p_2 + p_x), c_2

    gol_sug = f"Más de 1.5 Goles Partido ({p_over15*100:.1f}%)" if p_over15 >= 0.76 else (f"{f_loc}: Más de 0.5 Goles ({p_gol_loc05*100:.1f}%)" if p_1 >= p_2 else f"{f_vis}: Más de 0.5 Goles ({p_gol_vis05*100:.1f}%)")
    fig_bb = f"{gol_l}: +0.5 Remate al arco" if f_loc in base_f else f"{gol_v}: +0.5 Remate al arco"

    st.markdown(f"""
    <div style="background-color:#111827; border:2px solid #FACC15; padding:16px; border-radius:12px; margin-bottom:12px;">
        <div style="color:#FACC15; font-size:16px; font-weight:bold; margin-bottom:10px;">
            📋 Bet Builder Fútbol Pro ({f_loc} vs {f_vis})
        </div>
        <div style="color:#FFFFFF; font-size:15px; line-height:1.8;">
            1️⃣ <b>Resultado:</b> <span style="color:#00E676; font-weight:bold;">{base_f}</span> <span style="color:#94A3B8;">({prob_f*100:.1f}% prob.)</span><br>
            2️⃣ <b>Goles:</b> <span style="color:#FACC15; font-weight:bold;">{gol_sug}</span><br>
            3️⃣ <b>Jugador:</b> <span style="color:#38BDF8; font-weight:bold;">{fig_bb}</span><br>
            4️⃣ <b>Marcador probable:</b> <span style="color:#FFFFFF; font-weight:bold;">{round(lam_loc)} - {round(lam_vis)}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button(f"⭐ Guardar Fútbol Pro: {f_loc} vs {f_vis}"):
        guardar_pick(datetime.now().strftime("%Y-%m-%d"), f"{f_loc} vs {f_vis}", f"{base_f} + {gol_sug.split(' (')[0]} + {fig_bb}", cuota_f, f"{prob_f*100:.1f}%", "Fútbol Pro")
        st.toast("✅ Jugada de Fútbol Pro guardada en Mis Picks")



with tab6:
    st.subheader("🔥 Generador Estadístico de Parley (NBA + Fútbol)")
    st.caption("Arma combinadas con los partidos que evalúas en Sim NBA y Fútbol Pro.")

    # Añadir las selecciones actuales de NBA y Fútbol que tienes abiertas en las otras pestañas
    pool = []
    try:
        pool.append({"dep": "🏀 NBA", "partido": f"{eq_local} vs {eq_visita}", "pick": f"Gana {eq_base}", "prob": prob_base, "cuota": cuota_base})
        pool.append({"dep": "🏀 NBA", "partido": f"{eq_local} vs {eq_visita}", "pick": prop_elegido.split(" (")[0], "prob": 0.74, "cuota": 1.45})
    except Exception:
        pass

    try:
        pool.append({"dep": "⚽ Fútbol", "partido": f"{f_loc} vs {f_vis}", "pick": base_f, "prob": prob_f, "cuota": cuota_f})
        pool.append({"dep": "⚽ Fútbol", "partido": f"{f_loc} vs {f_vis}", "pick": gol_sug.split(" (")[0], "prob": p_over15 if p_over15 >= 0.68 else 0.72, "cuota": 1.32})
        pool.append({"dep": "⚽ Fútbol", "partido": f"{f_loc} vs {f_vis}", "pick": fig_bb, "prob": 0.78, "cuota": 1.35})
    except Exception:
        pass

    # Guardar en memoria de sesión para ir acumulando varios partidos del día
    for item in pool:
        if not any(x["pick"] == item["pick"] and x["partido"] == item["partido"] for x in st.session_state["pool_parley"]):
            st.session_state["pool_parley"].append(item)

    lista_activa = st.session_state["pool_parley"]

    c_p1, c_p2 = st.columns([3, 1])
    with c_p1:
        num_legs = st.slider("Cantidad de selecciones:", min_value=2, max_value=max(2, min(6, len(lista_activa))), value=min(3, max(2, len(lista_activa))))
    with c_p2:
        if st.button("🗑️ Limpiar"):
            st.session_state["pool_parley"] = []
            st.rerun()

    enfoque = st.radio("Enfoque:", ["🛡️ Conservador (Mayor Probabilidad)", "⚖️ Balanceado (Mejor Cuota)"], horizontal=True)

    if "Conservador" in enfoque:
        elegidos = sorted(lista_activa, key=lambda x: x["prob"], reverse=True)[:num_legs]
    else:
        elegidos = sorted(lista_activa, key=lambda x: (x["prob"] * x["cuota"]), reverse=True)[:num_legs]

    prob_total = 1.0
    cuota_total = 1.0
    filas = []
    for i_p, it in enumerate(elegidos, 1):
        prob_total *= it["prob"]
        cuota_total *= it["cuota"]
        filas.append(f'<div style="margin-bottom:8px; padding-bottom:6px; border-bottom:1px solid #334155;"><span style="color:#38BDF8; font-weight:bold;">{i_p}. [{it["dep"]}] {it["partido"]}</span><br>👉 <span style="color:#00E676; font-weight:bold;">{it["pick"]}</span> <span style="color:#FACC15;">({it["prob"]*100:.1f}% | @{it["cuota"]})</span></div>')

    cuerpo_html = "".join(filas)
    html_box = f'<div style="background-color:#111827; border:2px solid #00E676; padding:16px; border-radius:12px; margin-top:10px; margin-bottom:12px;"><div style="color:#00E676; font-size:17px; font-weight:bold; margin-bottom:12px;">🔥 Parley Estadístico ({len(elegidos)} Selecciones)</div><div style="color:#FFFFFF; font-size:14px; line-height:1.6;">{cuerpo_html}</div><div style="color:#F8FAFC; font-size:15px; margin-top:10px; background-color:#1E293B; padding:10px; border-radius:8px;">📊 <b>Probabilidad Combinada:</b> <span style="color:#00E676; font-weight:bold;">{prob_total*100:.1f}%</span><br>💵 <b>Cuota Combinada Est.:</b> <span style="color:#FACC15; font-weight:bold;">@{cuota_total:.2f}</span></div></div>'
    st.markdown(html_box, unsafe_allow_html=True)

    if st.button("💾 Guardar este Parley en Mis Picks"):
        resumen_p = " + ".join([x["pick"] for x in elegidos])
        guardar_pick(datetime.now().strftime("%Y-%m-%d"), f"Parley {len(elegidos)} Patas", resumen_p, round(cuota_total, 2), f"{prob_total*100:.1f}%", "Parley Pro")
        st.toast("✅ Parley guardado en Mis Picks")
