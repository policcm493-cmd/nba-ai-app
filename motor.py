import numpy as np
import math
import csv, os
import os
from datetime import datetime

ARCHIVO_PICKS = "mis_picks.csv"

def calcular_partido(p):
    w_h, l_h = map(int, p["home_record"].split("-"))
    w_a, l_a = map(int, p["away_record"].split("-"))
    pct_h = w_h / max((w_h + l_h), 1)
    pct_a = w_a / max((w_a + l_a), 1)
    diff = ((pct_h - pct_a) * 26) + ((p["home_fg"] - p["away_fg"]) * 0.5) + 2.0
    prob_h = 1 / (1 + np.exp(-0.15 * diff))
    total_ia = round((p["home_ppg"] + p["away_ppg"]) * 0.985, 1)
    return round(prob_h, 4), round(1 - prob_h, 4), total_ia

def prob_over(proyeccion, linea, std):
    z = (linea - proyeccion) / max(std, 0.5)
    prob_under = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return round(1 - prob_under, 4)

def cuota_a_prob(cuota):
    return abs(cuota) / (abs(cuota) + 100) if cuota < 0 else 100 / (cuota + 100)

def guardar_pick(fecha, partido, jugada, momio, prob_ia, ventaja):
    existe = os.path.exists(ARCHIVO_PICKS)
    with open(ARCHIVO_PICKS, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not existe:
            w.writerow(["Fecha", "Partido", "Jugada", "Momio", "Prob_IA", "Ventaja", "Estado"])
        w.writerow([fecha, partido, jugada, momio, prob_ia, ventaja, "Pendiente"])

def cargar_picks():
    if os.path.exists(ARCHIVO_PICKS):
        with open(ARCHIVO_PICKS, "r", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    return []
