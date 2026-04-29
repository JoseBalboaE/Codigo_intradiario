# Nomenclatura básica
- pronóstico bruto: Pronósticos enviados desde DPRON a PCP. Llega un archvio al día con un horizonte de 240 horas.
- pronósticos intradiarios: Pronósticos más actualizados que llegan hora a hora con un horizonte de 48 horas.
- Macro Gen: Archivo que contiene los pronsoticos brutos más limitaciones.
- Dicionario Master: Define rutas y tipos de pronósticos intradiarios que utiliza este código para la búsqueda.

# Codigo intradiario (flujo simple)
Este repositorio genera un **archivo final Excel** con hojas separadas:
- limitaciones: Matriz resultante con los pronosticos intradiarios actualizados sobre los pronosticos brutos.
- diferencias: Contiene las centrales que presentan diferencias entre el pronóstico bruto y la  Macro GEN.
- fv_eo_sum: Contiene el agregado para las centrales solares y eolicas ants y despues de actualizar los pronósticos intradiarios.
- DPRON: Pronósticos intradiarios extraídos directamente del SFTP para cada central.

## Estructura
- src/    codigo fuente
- data/   Dicionario Master
- logs/   Logs

## Archivos clave
- src/main.py  flujo unico y simple
- src/simple_io.py  lectura de Macro Gen y pronóstico bruto
- src/simple_compare.py  comparacion y pegado
- src/intradiario.py   genera una matriz con los pronósticos intradiarios 
- src/configuracion_inicial.py  Rutas y párametros del código
- data/Diccionario Master.xlsx  Dicionario Master


## Flujo simple (1 ejecucion)
1) Lee Macro Gen y pronóstico bruto desde las rutas en configuracion_inicial.py.
2) Genera los pronósticos intradiarios con intradiario.py
3) Lee Macro Gen (MAIN) y filtra:
   - Siempre conserva YEAR/MONTH/DAY/PERIOD.
   - Conserva solo centrales que terminan en _EO o _FV.
   - Elimina filas que empiezan con GEN_ / BAT_ / LOAD_.
   - La fila numerica sin etiqueta se guarda como **HORA_1SEM**.
   - Se elimina la columna 2 (indice 1) en la salida. Contiene la capacidad.
4) Compara pronóstico bruto vs Macro Gen usando **HORA_1SEM** y genera diferencias.
5) Pega el vector de pronósticos intradiarios en la hoja limitaciones exceptuando aquellos en que encontró diferencias.
   **desde el periodo que coincide con la primera Hora de los pronósticos intradiarios**
   y solo para centrales **sin diferencias**.

## Ejecucion
```bash
python -m src.main
```
```bash
python -m src.main --fecha 20260129 --hora 10
```

Si no se entrega fecha/hora, se usa la fecha y hora actual.

## Salidas
- outputs/Pronosticos_Intradiarios_con_limitaciones_YYYYMMDD_HH.xlsx
  - Hoja limitaciones
  - Hoja diferencias
  - Hoja fv_eo_sum
  - Hoja DPRON pronosticos intradiarios puros

