from src.configuracion_inicial import PARAMETROS

COORD_HEADERS = {"YEAR", "MONTH", "DAY", "PERIOD"}


def compare_pcp_vs_limitaciones(rows, horas_disp, hour_to_index, pcp_map):
    dif = []
    tol = PARAMETROS["comparar_tolerancia"]
    ignorar = PARAMETROS.get("comparar_ignorar") or {}
    sufijo = str(ignorar.get("suffix") or "")
    horas_ignorar = set(ignorar.get("horas") or [])

    for row in rows:
        if not row:
            continue
        label = str(row[0]).strip()
        if not label or label.upper() in COORD_HEADERS:
            continue
        if label not in pcp_map:
            continue
        horas_dif = []
        for h in horas_disp:
            idx = hour_to_index[h]
            try:
                lim_val = float(row[idx]) if idx < len(row) else None
            except (ValueError, TypeError):
                lim_val = None
            pcp_val = pcp_map[label].get(h)
            if lim_val is None and pcp_val is None:
                continue
            if lim_val is None or pcp_val is None or abs(lim_val - pcp_val) > tol:
                horas_dif.append(h)
        if horas_dif:
            if sufijo and label.endswith(sufijo) and set(horas_dif).issubset(horas_ignorar):
                continue
            dif.append((label, horas_dif))
    return dif


def aplicar_reemplazo(rows, dif_centrales, dpron_vectors, start_hora, start_fecha=None, centrales_vetadas=None):
    def _parse_int_cell(row, idx):
        if row is None or idx >= len(row):
            return None
        try:
            return int(str(row[idx]).strip())
        except (ValueError, TypeError):
            return None

    period_row = next(r for r in rows if r and str(r[0]).strip().upper() == "PERIOD")
    year_row = next((r for r in rows if r and str(r[0]).strip().upper() == "YEAR"), None)
    month_row = next((r for r in rows if r and str(r[0]).strip().upper() == "MONTH"), None)
    day_row = next((r for r in rows if r and str(r[0]).strip().upper() == "DAY"), None)

    period_indices = []
    for idx, cell in enumerate(period_row):
        if idx == 0:
            continue
        try:
            int(str(cell).strip())
            period_indices.append(idx)
        except (ValueError, TypeError):
            continue

    if start_hora is not None:
        start_idx = None
        if start_fecha is not None and year_row and month_row and day_row:
            for idx in period_indices:
                period = _parse_int_cell(period_row, idx)
                if period != start_hora:
                    continue
                yy = _parse_int_cell(year_row, idx)
                mm = _parse_int_cell(month_row, idx)
                dd = _parse_int_cell(day_row, idx)
                if yy == start_fecha.year and mm == start_fecha.month and dd == start_fecha.day:
                    start_idx = idx
                    break
        if start_idx is None:
            for idx in period_indices:
                period = _parse_int_cell(period_row, idx)
                if period == start_hora:
                    start_idx = idx
                    break
        if start_idx is not None:
            period_indices = [i for i in period_indices if i >= start_idx]

    vetadas = set(centrales_vetadas or [])
    fv_horas_vacias = set(PARAMETROS.get("pegado_fv_horas_vacias") or [23, 24])
    reemplazadas = set()
    for row in rows:
        if not row:
            continue
        label = str(row[0]).strip()
        if label in dif_centrales or label in vetadas:
            continue
        if label not in dpron_vectors:
            continue
        vector = dpron_vectors[label]
        for dest_idx, val in zip(period_indices, vector):
            periodo = _parse_int_cell(period_row, dest_idx)
            if label.endswith("_FV") and periodo in fv_horas_vacias:
                if dest_idx < len(row):
                    row[dest_idx] = 0
                    reemplazadas.add(label)
                continue
            if val is None:
                continue
            if dest_idx < len(row):
                row[dest_idx] = val
                reemplazadas.add(label)
    return reemplazadas

