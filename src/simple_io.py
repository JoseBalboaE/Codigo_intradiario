import csv
import os
from datetime import date, datetime

from src.configuracion_inicial import PARAMETROS

COORD_HEADERS = {"YEAR", "MONTH", "DAY", "PERIOD"}


def read_coordinador(path, sheet_name=None):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ImportError("Se requiere openpyxl para leer Coordinador.") from exc

    sheet_name = sheet_name or PARAMETROS["coordinador_sheet"]
    wb = load_workbook(path, data_only=True, read_only=True, keep_links=False)
    if sheet_name not in wb.sheetnames:
        raise ValueError(f"La hoja {sheet_name} no existe en el Coordinador.")
    ws = wb[sheet_name]

    rows = []
    empty_count = 0
    found_any = False
    last_row = PARAMETROS["coordinador_start_row"] + PARAMETROS["coordinador_max_row"] - 1
    for row in ws.iter_rows(
        min_row=PARAMETROS["coordinador_start_row"],
        max_row=last_row,
        min_col=1,
        max_col=PARAMETROS["coordinador_max_col"],
        values_only=True,
    ):
        first_val = row[0] if row else None
        if first_val is None:
            if not found_any:
                continue
            empty_count += 1
            if empty_count >= PARAMETROS["coordinador_empty_break"]:
                break
            continue
        found_any = True
        empty_count = 0
        rows.append(list(row))
    return rows


def write_limitaciones(rows, output_csv):
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for row in rows:
            if not row:
                continue
            # drop column 2 (index 1) if present
            if len(row) > 1:
                row = list(row)
                row.pop(1)
            label = str(row[0]).strip()
            if not label:
                # Keep header-like rows with numeric columns (e.g. Hora_1sem).
                if any(isinstance(v, (int, float)) for v in row[1:]):
                    row = list(row)
                    row[0] = "HORA_1SEM"
                    writer.writerow(row)
                continue
            if label.startswith("GEN_") or label.startswith("BAT_") or label.startswith("LOAD_"):
                continue
            if label.upper() in COORD_HEADERS or label.endswith("_FV") or label.endswith("_EO"):
                writer.writerow(row)


def read_period_map(limitaciones_csv):
    with open(limitaciones_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hora_row = None
    for r in rows:
        if not r:
            continue
        label = str(r[0]).strip()
        if label.upper() == "HORA_1SEM":
            hora_row = r
            break
    if hora_row is None:
        hora_row = next(r for r in rows if r and str(r[0]).strip().upper() == "PERIOD")
    hour_to_index = {}
    for idx, cell in enumerate(hora_row):
        if idx == 0:
            continue
        try:
            period = int(str(cell).strip())
        except (ValueError, TypeError):
            continue
        if period not in hour_to_index:
            hour_to_index[period] = idx
    horas_disp = sorted(hour_to_index.keys())
    return rows, horas_disp, hour_to_index


def read_dpron_vector(dpron_con_hora_path):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ImportError("Se requiere openpyxl para leer DPRON con hora.") from exc

    def _hora_normalizada(value):
        try:
            h = int(str(value).strip())
        except (ValueError, TypeError):
            return None
        return 24 if h == 0 else h

    def _fecha_obj(value):
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if hasattr(value, "date"):
            try:
                return value.date()
            except Exception:
                pass
        txt = str(value).strip()
        if not txt:
            return None
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(txt, fmt).date()
            except ValueError:
                continue
        return None

    wb = load_workbook(dpron_con_hora_path, read_only=True, data_only=True)
    ws = wb["DPRON"]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    idx = {name: i for i, name in enumerate(header) if name}
    centrales = [c for c in header if c not in {"Fecha", "Hora_1sem", "Hora"}]
    data = {c: [] for c in centrales}

    fecha_idx = idx.get("Fecha")
    hora_idx = idx.get("Hora")

    filas = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        h = row[hora_idx] if hora_idx is not None and hora_idx < len(row) else None
        fecha = row[fecha_idx] if fecha_idx is not None and fecha_idx < len(row) else None
        filas.append((row, _fecha_obj(fecha), _hora_normalizada(h)))

    # Regla 1:
    # si la primera fila viene con hora 24, se omite del pegado.
    # Esto cubre ejecuciones donde el vector arranca en 00:00 (representado como 24).
    filas_omitidas = 0
    if filas:
        _, _, hora1 = filas[0]
        if hora1 == 24:
            filas = filas[1:]
            filas_omitidas += 1

    # Regla 2:
    # si vienen 23 y luego 24 en filas 1 y 2 (fechas distintas), se omiten ambas.
    if len(filas) >= 2:
        _, fecha1, hora1 = filas[0]
        _, fecha2, hora2 = filas[1]
        if hora1 == 23 and hora2 == 24 and fecha1 is not None and fecha2 is not None and fecha1 != fecha2:
            filas = filas[2:]
            filas_omitidas += 2

    start_hora = filas[0][2] if filas else None
    start_fecha = filas[0][1] if filas else None
    for row, _, _ in filas:
        for c in centrales:
            i = idx[c]
            data[c].append(row[i] if i < len(row) else None)

    return data, start_hora, start_fecha, filas_omitidas


def read_pcp_map(dpron_sin_hora_path):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ImportError("Se requiere openpyxl para leer DPRON sin hora.") from exc

    wb = load_workbook(dpron_sin_hora_path, read_only=True, data_only=True)
    ws = wb["DPRON"]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    idx = {name: i for i, name in enumerate(header) if name}
    hora_idx = idx.get("Hora_1sem")
    centrales = [c for c in header if c not in {"Fecha", "Hora_1sem", "Hora"}]
    data = {c: {} for c in centrales}

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        try:
            h = int(str(row[hora_idx]).strip()) if hora_idx is not None else None
        except (ValueError, TypeError):
            h = None
        if h is None:
            continue
        for c in centrales:
            i = idx[c]
            if i < len(row):
                try:
                    val = float(row[i])
                except (ValueError, TypeError):
                    val = None
                data[c][h] = val
    return data
