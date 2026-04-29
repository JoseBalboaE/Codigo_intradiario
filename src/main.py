import argparse
import os
import time
import tempfile
from datetime import datetime

from src.configuracion_inicial import PARAMETROS, RUTAS, nas_input_dir
from src.simple_io import (
    read_coordinador,
    write_limitaciones,
    read_period_map,
    read_pcp_map,
    read_dpron_vector,
)
from src.simple_compare import compare_pcp_vs_limitaciones, aplicar_reemplazo


def _nas_path(fecha, filename):
    return os.path.join(nas_input_dir(fecha), filename)


def _sum_fv(rows):
    if not rows:
        return []
    header_row = None
    for r in rows:
        if r and isinstance(r[0], str) and r[0].strip().upper() in {"HORA_1SEM", "PERIOD"}:
            header_row = r
            break
    if not header_row:
        return []
    idxs = [i for i in range(1, len(header_row)) if str(header_row[i]).strip()]
    if not idxs:
        return []
    sums = [0.0] * len(idxs)
    for r in rows:
        if not r or not isinstance(r[0], str) or not r[0].endswith("_FV"):
            continue
        for j, i in enumerate(idxs):
            if i >= len(r):
                continue
            try:
                val = float(r[i])
            except (ValueError, TypeError):
                continue
            sums[j] += val
    return sums


def _sum_type(rows_in, suffix):
    header_row = None
    for r in rows_in:
        if r and isinstance(r[0], str) and r[0].strip().upper() in {"HORA_1SEM", "PERIOD"}:
            header_row = r
            break
    if not header_row:
        return []
    idxs = [i for i in range(1, len(header_row)) if str(header_row[i]).strip()]
    if not idxs:
        return []
    sums = [0.0] * len(idxs)
    for r in rows_in:
        if not r or not isinstance(r[0], str) or not r[0].endswith(suffix):
            continue
        for j, i in enumerate(idxs):
            if i >= len(r):
                continue
            try:
                val = float(r[i])
            except (ValueError, TypeError):
                continue
            sums[j] += val
    return sums


def _coerce_numeric_cell(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return val
    if isinstance(val, str):
        txt = val.strip()
        if not txt:
            return val
        try:
            if "." in txt or "," in txt:
                return float(txt.replace(",", "."))
            return int(txt)
        except ValueError:
            return val
    return val


def main():
    parser = argparse.ArgumentParser(description="Flujo simple para pronosticos con limitaciones.")
    parser.add_argument("--fecha", default=None, help="YYYYMMDD (default: hoy)")
    parser.add_argument("--hora", default=None, help="HH (default: hora actual)")
    parser.add_argument("--inputs-dir", default=RUTAS["inputs"])
    parser.add_argument(
        "--outputs-dir",
        default=RUTAS["outputs"],
        help="Ruta de salida. Usa 'AUTO' para E:\\1-Productivo_PID\\YYYY\\PID_YYYYMM\\PID_YYYYMMDD\\Macros\\Forecasts_intra_day",
    )
    args = parser.parse_args()

    now = datetime.now()
    fecha = args.fecha or now.strftime("%Y%m%d")
    hora = args.hora if args.hora is not None else now.strftime("%H")

    coord_local = os.path.join(args.inputs_dir, PARAMETROS["coordinador_filename"])
    dpron_sin_local = os.path.join(args.inputs_dir, f"DPRON_Pronosticos_{fecha}.xlsx")
    dpron_con_local = os.path.join(
        args.inputs_dir, f"DPRON_Pronosticos_{fecha}_{str(hora).zfill(2)}.xlsx"
    )
    coord_path = coord_local if os.path.isfile(coord_local) else _nas_path(fecha, PARAMETROS["coordinador_filename"])
    dpron_sin = dpron_sin_local if os.path.isfile(dpron_sin_local) else _nas_path(fecha, f"DPRON_Pronosticos_{fecha}.xlsx")
    dpron_con = dpron_con_local if os.path.isfile(dpron_con_local) else _nas_path(fecha, f"DPRON_Pronosticos_{fecha}_{str(hora).zfill(2)}.xlsx")
    raw_out = str(args.outputs_dir).strip().strip('"')
    if raw_out.upper() == "AUTO" or raw_out == "":
        outputs_dir = os.path.join(
            "E:\\",
            "1-Productivo_PID",
            fecha[:4],
            f"PID_{fecha[:6]}",
            f"PID_{fecha}",
            "Macros",
            "Forecasts_intra_day",
        )
    else:
        outputs_dir = raw_out
    out_xlsx = None

    temp_dpron = None
    intra_faltantes = []
    intra_alternativos = []
    if not os.path.isfile(dpron_con_local) and not os.path.isfile(dpron_con):
        from src.intradiario import main_intradiario
        fecha_base = datetime.strptime(f"{fecha} {str(hora).zfill(2)}", "%Y%m%d %H")
        resultado = main_intradiario(fecha_base)
        dpron_con = resultado["path"]
        temp_dpron = dpron_con
        intra_faltantes = resultado.get("faltantes") or []
        intra_alternativos = resultado.get("alternativos") or []
        # Usa la fecha/hora realmente generada por intradiario para el nombre final
        fecha = resultado.get("fecha", fecha)
        hora = resultado.get("hora", hora)

    out_xlsx = os.path.join(
        outputs_dir,
        f"Pronosticos_Intradiarios_con_limitaciones_{fecha}_{str(hora).zfill(2)}.xlsx",
    )

    t0 = time.perf_counter()
    rows = read_coordinador(coord_path)
    temp_limit = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8", suffix=".csv", delete=False
        ) as f:
            temp_limit = f.name
        write_limitaciones(rows, temp_limit)
        rows, horas_disp, hour_to_index = read_period_map(temp_limit)
    finally:
        if temp_limit and os.path.isfile(temp_limit):
            try:
                os.remove(temp_limit)
            except OSError:
                pass
    pcp_map = read_pcp_map(dpron_sin)
    dif = compare_pcp_vs_limitaciones(rows, horas_disp, hour_to_index, pcp_map)

    rows_before = [list(r) for r in rows]

    dpron_vectors, start_hora, start_fecha, filas_omitidas = read_dpron_vector(dpron_con)
    dif_centrales = {c for c, _ in dif}
    centrales_vetadas = set(PARAMETROS.get("centrales_vetadas") or [])

    reemplazadas = aplicar_reemplazo(
        rows,
        dif_centrales,
        dpron_vectors,
        start_hora,
        start_fecha=start_fecha,
        centrales_vetadas=centrales_vetadas,
    )

    def _count_tipo(items, suffix):
        return sum(1 for c in items if c.endswith(suffix))

    t_total = time.perf_counter() - t0
    total_dif = len(dif_centrales)
    total_upd = len(reemplazadas)

    print(f"Centrales excluidas por limitaciones: {total_dif}")
    print(f"Centrales actualizadas: {total_upd}")
    print(f"Actualizadas EO: {_count_tipo(reemplazadas, '_EO')}")
    print(f"Actualizadas FV: {_count_tipo(reemplazadas, '_FV')}")
    print(
        "Centrales vetadas: "
        + (", ".join(sorted(centrales_vetadas)) if centrales_vetadas else "(ninguna)")
    )


    # promedio FV antes/despues + diferencia
    fv_sum_before = _sum_fv(rows_before)
    fv_sum_after = _sum_fv(rows)
    eo_sum_before = _sum_type(rows_before, "_EO")
    eo_sum_after = _sum_type(rows, "_EO")

    # export single xlsx with multiple sheets
    try:
        import pandas as pd
    except ImportError:
        pd = None
    if pd is not None:
        os.makedirs(outputs_dir, exist_ok=True)
        coerced_rows = []
        for r in rows:
            if not r:
                coerced_rows.append(r)
                continue
            new_r = [r[0]]
            for v in r[1:]:
                new_r.append(_coerce_numeric_cell(v))
            coerced_rows.append(new_r)
        df_limit = pd.DataFrame(coerced_rows)
        dif_rows = [
            {"central": c, "horas": "|".join(str(h) for h in hs)}
            for c, hs in dif
        ]
        fv_rows = []
        for i, (a, b, eob, eoa) in enumerate(
            zip(fv_sum_before, fv_sum_after, eo_sum_before, eo_sum_after), start=1
        ):
            diff = None if a is None or b is None else b - a
            diff_eo = None if eob is None or eoa is None else eoa - eob
            fv_rows.append(
                {
                    "idx": i,
                    "fv_sum_before": a,
                    "fv_sum_after": b,
                    "fv_diff": diff,
                    "eo_sum_before": eob,
                    "eo_sum_after": eoa,
                    "eo_diff": diff_eo,
                }
            )
        df_dif = pd.DataFrame(dif_rows)
        df_fv = pd.DataFrame(fv_rows)
        df_dpron_con = pd.read_excel(dpron_con, sheet_name="DPRON", engine="openpyxl")
        if filas_omitidas:
            df_dpron_con = df_dpron_con.iloc[filas_omitidas:].reset_index(drop=True)
        if not intra_faltantes:
            try:
                df_faltantes_src = pd.read_excel(dpron_con, sheet_name="faltantes", engine="openpyxl")
                intra_faltantes = df_faltantes_src.to_dict(orient="records")
            except Exception:
                intra_faltantes = []
        if not intra_alternativos:
            try:
                df_alt_src = pd.read_excel(dpron_con, sheet_name="alternativos", engine="openpyxl")
                intra_alternativos = df_alt_src.to_dict(orient="records")
            except Exception:
                intra_alternativos = []
        df_faltantes = pd.DataFrame(
            intra_faltantes,
            columns=["central", "ultimo_path_intentado"],
        )
        df_alternativos = pd.DataFrame(
            intra_alternativos,
            columns=["central", "path_esperado", "path_usado", "inicio_datos", "delta_h"],
        )
        with pd.ExcelWriter(out_xlsx, engine="openpyxl") as writer:
            df_limit.to_excel(writer, index=False, header=False, sheet_name="limitaciones")
            df_dif.to_excel(writer, index=False, sheet_name="diferencias")
            df_fv.to_excel(writer, index=False, sheet_name="fv_eo_sum")
            df_dpron_con.to_excel(writer, index=False, sheet_name="DPRON")
            df_faltantes.to_excel(writer, index=False, sheet_name="faltantes")
            df_alternativos.to_excel(writer, index=False, sheet_name="alternativos")
        print(f"Archivo final: {out_xlsx}")
    else:
        print("pandas no disponible: no se pudo generar XLSX final.")


    if temp_dpron and os.path.isfile(temp_dpron):
        try:
            os.remove(temp_dpron)
        except OSError:
            pass
    RED = "\x1b[31m"
    GREEN = "\x1b[32m"
    RESET = "\x1b[0m"
    print("Primeras 24 horas (FV y EO sum before/after/diff):")
    print("Hora | FV Before | FV After | FV Diff | EO Before | EO After | EO Diff")
    for i, (a, b, eob, eoa) in enumerate(zip(fv_sum_before, fv_sum_after, eo_sum_before, eo_sum_after), start=1):
        if i > 24:
            break
        diff = None if a is None or b is None else b - a
        diff_eo = None if eob is None or eoa is None else eoa - eob
        a_out = "" if a is None else f"{a:.0f}"
        b_out = "" if b is None else f"{b:.0f}"
        d_out = "" if diff is None else f"{diff:.0f}"
        eob_out = "" if eob is None else f"{eob:.0f}"
        eoa_out = "" if eoa is None else f"{eoa:.0f}"
        de_out = "" if diff_eo is None else f"{diff_eo:.0f}"
        color = ""
        if diff is not None:
            if diff > 0:
                color = GREEN
            elif diff < 0:
                color = RED
        color_eo = ""
        if diff_eo is not None:
            if diff_eo > 0:
                color_eo = GREEN
            elif diff_eo < 0:
                color_eo = RED
        print(
            f"{i:02d}   | {a_out:>9} | {b_out:>8} | {color}{d_out:>7}{RESET if color else ''} | "
            f"{eob_out:>9} | {eoa_out:>8} | {color_eo}{de_out:>7}{RESET if color_eo else ''}"
        )
    print(f"Tiempo total: {t_total:.2f}s")

if __name__ == "__main__":
    main()
