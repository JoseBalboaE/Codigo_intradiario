# -*- coding: utf-8 -*-
"""Intradiario: extrae pronosticos UL/sistema experto/PMGD/coordinados en formato DPRON."""
import os, sys, time, warnings, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import pandas as pd
from src.configuracion_inicial import INTRADIARIO_RUTAS
if not sys.warnoptions:
    warnings.simplefilter("ignore")
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
RUTAS_INTRA = {k: os.path.join(PROJECT_ROOT, v) for k, v in INTRADIARIO_RUTAS.items()}
TIPO = 48
TIPO2 = 48
MAX_BACK = 10
_DEFAULT_MAX_WORKERS = 32
SOURCE_PERIOD_SHIFT_HOURS = {"ul": 1, "sis": 1, "coord": 2}

def _missing(v):
    return v is None or v == "" or (isinstance(v, float) and pd.isna(v))


def _align_series_to_target(serie, delta_hours):
    serie = pd.to_numeric(serie, errors="coerce").reset_index(drop=True)
    if delta_hours > 0:
        pad = pd.Series([float("nan")] * delta_hours)
        serie = pd.concat([pad, serie], ignore_index=True)
    elif delta_hours < 0:
        serie = serie.iloc[-delta_hours:].reset_index(drop=True)
    return serie.reindex(range(TIPO))


def extrae_pronosticos(periodo_inicio_dt):
    data_cols, capacidades, tareas = {}, [], []
    cache, cache_lock = {}, threading.Lock()
    order_map = {"ul": ("ul", "sis", "coord"), "sis": ("sis", "ul", "coord"), "coord": ("coord", "sis", "ul")}
    for central in ("Eolico", "Solar"):
        if central == "Eolico":
            nom1, nom2, nom4 = "Eolico", "eolica", "Eólicas prg 2"
        else:
            nom1, nom2, nom4 = "Solar", "solar", "Solar prg 2"
        carpeta_48 = f"{nom2}-48h"
        datos = pd.read_excel(
            RUTAS_INTRA["diccionario"], engine="openpyxl", sheet_name=nom1
        )
        datos = datos.dropna(subset=["Intradiario"]).reset_index(drop=True)
        datos = datos[datos["Intradiario"] != "Persistencia"].reset_index(drop=True)
        datos.loc[datos["Capacidad"] == "", "Capacidad"] = 0
        cap = datos[["Capacidad", nom4]].copy(); cap.columns = ["Capacidad", "Nombre"]; capacidades.append(cap)
        for _, row in datos.iterrows():
            tipo = str(row.get("Intradiario", "")).strip()
            nombre = str(row.get(nom4, "")).strip()
            if not nombre or row.get("central_name") == "PMGD PFV QUEMADOS":
                continue
            if tipo in ("UL 24h", "PMGD AGRUPADAS"):
                primary = "ul"
            elif tipo == "Sis. Exp. 24h":
                primary = "sis"
            elif tipo == "Coordinado":
                primary = "coord"
            else:
                continue
            cand_map = {}
            if not (_missing(row.get("Carpeta UL")) or _missing(row.get("Nombre archivo UL"))):
                cand_map["ul"] = {"modo": "ul", "carpeta_ul": str(row.get("Carpeta UL", "")), "nombre_ul": str(row.get("Nombre archivo UL", "")), "carpeta_24": carpeta_48}
            if not (_missing(row.get("Nueva Nombre Carpeta Sistema Experto")) or _missing(row.get("Nuevo Nombre Archivo Z"))):
                cand_map["sis"] = {"modo": "sis", "carpeta_sis": str(row.get("Nueva Nombre Carpeta Sistema Experto", "")), "archivo_z": str(row.get("Nuevo Nombre Archivo Z", "")), "carpeta_24": carpeta_48}
            if not (_missing(row.get("Carpeta de Empresas Coordinadoras")) or _missing(row.get("Carpeta de Centrales que pronostica Coordinadoras")) or _missing(row.get("Nombre del archivo Coordinadoras"))):
                cand_map["coord"] = {"modo": "coord", "carpeta_emp": str(row.get("Carpeta de Empresas Coordinadoras", "")), "carpeta_cent": str(row.get("Carpeta de Centrales que pronostica Coordinadoras", "")), "archivo_coord": str(row.get("Nombre del archivo Coordinadoras", "")), "carpeta_24": f"{nom2}-48h"}
            ordered = [cand_map[k] for k in order_map[primary] if k in cand_map]
            if not ordered:
                continue
            tareas.append({"nombre": nombre, "central": central, "aplicar_factor": tipo == "PMGD AGRUPADAS", "factor": float(row.get("Factor PMGD", 1) or 1), "candidates": ordered})
    def _build_path(c, fabr_txt, hora_txt):
        if c["modo"] == "ul":
            return os.path.join(RUTAS_INTRA["ul_base"], c["carpeta_ul"], c["carpeta_24"], f"UL{c['nombre_ul']}HA_forecast_{fabr_txt}_{hora_txt}.csv")
        if c["modo"] == "sis":
            return os.path.join(RUTAS_INTRA["sistema_experto_base"], c["carpeta_sis"], c["carpeta_24"], f"{fabr_txt}{hora_txt}{c['archivo_z']}{TIPO2}h.csv")
        return os.path.join(RUTAS_INTRA["coordinados_base"], c["carpeta_emp"], c["carpeta_cent"], c["carpeta_24"], f"{fabr_txt}{hora_txt}{c['archivo_coord']}{TIPO2}h.csv")
    def _leer_tarea(t):
        try:
            last_path = ""
            expected_path = ""
            for c in t["candidates"]:
                if not c.get("carpeta_24"):
                    continue
                shift_h = SOURCE_PERIOD_SHIFT_HOURS.get(c["modo"], 1)
                expected_file_dt = periodo_inicio_dt - timedelta(hours=shift_h)
                for offset in range(MAX_BACK):
                    dt = expected_file_dt - timedelta(hours=offset)
                    fabr_txt = dt.strftime("%Y%m%d")
                    hora_txt = dt.strftime("%H00") if c["modo"] != "coord" else dt.strftime("%H")
                    path = _build_path(c, fabr_txt, hora_txt)
                    if not expected_path and c is t["candidates"][0] and offset == 0:
                        expected_path = path
                    last_path = path
                    if not os.path.isfile(path):
                        continue
                    if c["modo"] == "ul":
                        col_objetivo = "75% POE(MW)" if t.get("central") == "Solar" else "Active Power(MW)"
                    elif c["modo"] == "sis":
                        col_objetivo = "PowerPred"
                    else:
                        col_objetivo = "P75(MWh)" if t.get("central") == "Solar" else "P50(MWh)"
                    key = (c["modo"], path, col_objetivo)
                    with cache_lock:
                        serie = cache.get(key)
                    if serie is None:
                        if c["modo"] == "ul":
                            ul = pd.read_csv(
                                path,
                                encoding="ISO-8859-1",
                                nrows=TIPO,
                            )
                            if col_objetivo in ul.columns:
                                serie = ul[col_objetivo]
                            else:
                                serie = ul["Active Power(MW)"]
                        elif c["modo"] == "sis":
                            serie = pd.read_csv(
                                path, usecols=["PowerPred"], nrows=TIPO
                            )["PowerPred"]
                        else:
                            coord = pd.read_csv(
                                path,
                                encoding="ISO-8859-1",
                                sep=",",
                                skiprows=3,
                                nrows=TIPO2,
                            )
                            if col_objetivo in coord.columns:
                                serie = coord[col_objetivo]
                            else:
                                serie = coord["P50(MWh)"] if "P50(MWh)" in coord.columns else coord.iloc[:, 3]
                        serie = serie.reset_index(drop=True).reindex(range(TIPO))
                        with cache_lock:
                            cache[key] = serie
                    data_start_dt = dt + timedelta(hours=shift_h)
                    delta_hours = int((data_start_dt - periodo_inicio_dt).total_seconds() // 3600)
                    serie = _align_series_to_target(serie, delta_hours)
                    if t["aplicar_factor"]:
                        serie = serie * t["factor"]
                    return (
                        "ok",
                        t["nombre"],
                        serie,
                        path,
                        c["modo"],
                        c.get("carpeta_24"),
                        expected_path,
                        data_start_dt,
                        delta_hours,
                    )
            return ("missing", t["nombre"], last_path, expected_path)
        except Exception as exc:
            return ("error", t["nombre"], f"{t['nombre']} | {exc}")
    faltantes, errores, encontrados, vacios, usados, alternativos = [], [], [], [], [], []
    if tareas:
        env_workers = os.getenv("INTRADIARIO_MAX_WORKERS")
        max_workers = (
            max(1, int(env_workers))
            if env_workers and str(env_workers).strip().isdigit()
            else _DEFAULT_MAX_WORKERS
        )
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for result in (f.result() for f in [executor.submit(_leer_tarea, t) for t in tareas]):
                estado = result[0]
                nombre = result[1]
                payload = result[2] if len(result) > 2 else None
                if estado == "ok":
                    if payload.notna().sum() == 0:
                        vacios.append(nombre)
                    else:
                        encontrados.append(nombre)
                    data_cols[nombre] = payload
                    usados.append((nombre, result[3], result[4], result[5]))
                    expected = result[6] if len(result) > 6 else ""
                    data_start_dt = result[7] if len(result) > 7 else None
                    delta_h = result[8] if len(result) > 8 else None
                    if expected and result[3] != expected:
                        alternativos.append((nombre, expected, result[3], data_start_dt, delta_h))
                elif estado == "missing":
                    faltantes.append((nombre, payload))
                else:
                    errores.append((nombre, payload))
    data = pd.DataFrame(data_cols) if data_cols else pd.DataFrame()
    data = data.loc[:, ~data.columns.duplicated()]
    capacidades = pd.concat(capacidades, axis=0).dropna()
    cap_map = capacidades.set_index("Nombre")["Capacidad"].to_dict()
    for columna in data.columns:
        if columna in cap_map:
            data[columna] = pd.to_numeric(data[columna], errors="coerce").clip(lower=0, upper=cap_map[columna])
    faltantes_rows = [{"central": n, "ultimo_path_intentado": p} for n, p in faltantes]
    alternativos_rows = [
        {
            "central": n,
            "path_esperado": esp,
            "path_usado": usd,
            "inicio_datos": dts.strftime("%Y-%m-%d %H:%M") if dts else "",
            "delta_h": dh,
        }
        for n, esp, usd, dts, dh in alternativos
    ]
    return data, {
        "faltantes": faltantes_rows,
        "alternativos": alternativos_rows,
    }

def main_intradiario(fecha_base=None):
    current_date_raw = fecha_base or datetime.now()
    current_date = current_date_raw.replace(minute=0, second=0, microsecond=0)
    hora_anterior_date = current_date - timedelta(hours=1)
    periodo_inicio_dt = hora_anterior_date + timedelta(hours=1)
    print("############################################################################")
    print("Se esta ejecutando codigo intradiario para:", periodo_inicio_dt.strftime("%Y-%m-%d %H00"))
    data, info = extrae_pronosticos(periodo_inicio_dt)
    horas = [periodo_inicio_dt + timedelta(hours=h) for h in range(TIPO)]
    fechas = [dt.strftime("%d/%m/%Y") for dt in horas]
    # Convencion operativa: en la salida DPRON la medianoche se representa como 24.
    hora_dia = [24 if dt.hour == 0 else dt.hour for dt in horas]
    hora_1sem = [(dt.isoweekday() - 1) * 24 + dt.hour + 1 for dt in horas]
    base = pd.DataFrame({"Fecha": fechas, "Hora_1sem": hora_1sem, "Hora": hora_dia})
    salida = pd.concat([base, data], axis=1)
    fecha_tag = periodo_inicio_dt.strftime("%Y%m%d")
    hora_tag = periodo_inicio_dt.strftime("%H")
    output_dir = RUTAS_INTRA["output_dir"]
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"DPRON_Pronosticos_{fecha_tag}_{hora_tag}.xlsx")
    df_faltantes = pd.DataFrame(
        info.get("faltantes") or [],
        columns=["central", "ultimo_path_intentado"],
    )
    df_alternativos = pd.DataFrame(
        info.get("alternativos") or [],
        columns=["central", "path_esperado", "path_usado", "inicio_datos", "delta_h"],
    )
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        salida.to_excel(writer, index=False, sheet_name="DPRON")
        df_faltantes.to_excel(writer, index=False, sheet_name="faltantes")
        df_alternativos.to_excel(writer, index=False, sheet_name="alternativos")
    return {
        "path": output_path,
        "fecha": fecha_tag,
        "hora": hora_tag,
        "dt": periodo_inicio_dt,
        "faltantes": info.get("faltantes") or [],
        "alternativos": info.get("alternativos") or [],
    }

if __name__ == "__main__":
    inicio = time.time()
    main_intradiario()
    fin = time.time()
    print(f"La funcion tomo {int(fin - inicio)} segundos en ejecutarse.")
