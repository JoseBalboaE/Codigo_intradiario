import os

RUTAS = {
    "inputs": "tests/inputs",
    "outputs": "AUTO",
    "nas_base": r"\\nas-cen1\DPID\1-Productivo_PID",
}

INTRADIARIO_RUTAS = {
    "diccionario": "data/Diccionario Master.xlsx",
    "ul_base": r"\\10.0.19.97\pronosticos\pronosticos\184_true-power",
    "sistema_experto_base": r"\\10.0.19.97\pronosticos\uploads2",
    "coordinados_base": r"\\10.0.19.97\pronosticos\pronosticos",
    "output_dir": "tests/inputs",
}

PARAMETROS = {
    "coordinador_filename": "Coordinador_Gen_v2.5.xlsm",
    "coordinador_sheet": "MAIN",
    "coordinador_start_row": 8,
    "coordinador_max_col": 73,
    "coordinador_max_row": 2000,
    "coordinador_empty_break": 2,
    "comparar_tolerancia": 1,
    "comparar_ignorar": {"suffix": "_FV", "horas": [5,6,7,22,23,24]},
    "pegado_fv_horas_vacias": [23, 24],
    "centrales_vetadas": [
        "HORIZONTE_NORTE_EO",
        "KALLPA_EO",
        "HORIZONTE_SUR_EO",
        "ANTOFAGASTA_EO",
        "MALLECO_NORTE_EO",
        "MALLECO_SUR_EO",
        "MARIA_ELENA_FV",
        "GABRIELA_FV"
    ],
}


def nas_input_dir(fecha_yyyymmdd: str) -> str:
    ano = fecha_yyyymmdd[:4]
    mes = fecha_yyyymmdd[4:6]
    dia = fecha_yyyymmdd[6:8]
    return os.path.join(
        RUTAS["nas_base"],
        ano,
        f"PID_{ano}{mes}",
        f"PID_{ano}{mes}{dia}",
        "Macros",
        "Input",
    )
