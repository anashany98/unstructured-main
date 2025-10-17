import streamlit as st
import pdfplumber
import pandas as pd
import sqlite3
import json
from io import BytesIO

st.set_page_config(page_title="Extractor Visual de Tablas", layout="wide")
st.title("📊 Extractor Visual de Tablas desde PDF (Multiformato)")
st.write("Sube un PDF, detecta sus tablas y selecciona qué columnas exportar en diferentes formatos.")

uploaded_file = st.file_uploader("📄 Sube un archivo PDF", type=["pdf"])

def sanitize_columns(raw_cols, max_cols=50):
    """Limpia los encabezados de tabla y evita duplicados o vacíos."""
    clean = []
    seen = {}
    for i, c in enumerate(raw_cols):
        if c is None or str(c).strip() == "":
            c = f"Col_{i+1}"
        c = str(c).replace("\n", " ").strip()
        if c in seen:
            seen[c] += 1
            c = f"{c}_{seen[c]}"
        else:
            seen[c] = 1
        clean.append(c)
    return clean[:max_cols]

def dataframe_to_xml(df):
    """Convierte un DataFrame a XML simple."""
    xml_data = ['<root>']
    for _, row in df.iterrows():
        xml_data.append('  <record>')
        for field in df.columns:
            value = str(row[field]).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            xml_data.append(f'    <{field}>{value}</{field}>')
        xml_data.append('  </record>')
    xml_data.append('</root>')
    return "\n".join(xml_data)

def dataframe_to_db(df):
    """Guarda el DataFrame en una base de datos SQLite en memoria y devuelve el binario."""
    conn = sqlite3.connect(":memory:")
    df.to_sql("tabla", conn, index=False, if_exists="replace")
    backup = BytesIO()
    for line in conn.iterdump():
        backup.write(f"{line}\n".encode("utf-8"))
    backup.seek(0)
    conn.close()
    return backup.getvalue()

if uploaded_file:
    with pdfplumber.open(BytesIO(uploaded_file.read())) as pdf:
        all_tables = []
        for page_num, page in enumerate(pdf.pages, start=1):
            try:
                tables = page.extract_tables()
                for table_index, table in enumerate(tables, start=1):
                    if not table or len(table) < 2:
                        continue
                    headers = sanitize_columns(table[0])
                    filtered_rows = [
                        row[:len(headers)]
                        for row in table[1:]
                        if any(cell and str(cell).strip() for cell in row)
                    ]
                    df = pd.DataFrame(filtered_rows, columns=headers)
                    if not df.empty:
                        all_tables.append((page_num, table_index, df))
            except Exception as e:
                st.error(f"❌ Error en página {page_num}: {e}")

        if not all_tables:
            st.warning("⚠️ No se detectaron tablas legibles en el PDF.")
        else:
            st.success(f"✅ Se detectaron {len(all_tables)} tablas útiles.")
            for page_num, table_index, df in all_tables:
                st.subheader(f"📄 Página {page_num} — Tabla {table_index}")
                st.caption(f"Columnas: {len(df.columns)} — Filas: {len(df)}")

                selected_cols = st.multiselect(
                    f"Selecciona columnas (pág {page_num}, tabla {table_index})",
                    df.columns.tolist(),
                    default=df.columns.tolist(),
                    key=f"{page_num}_{table_index}"
                )
                df_sel = df[selected_cols]
                st.dataframe(df_sel.head(20))

                # --- FORMATO CSV ---
                csv = df_sel.to_csv(index=False).encode("utf-8")
                st.download_button(
                    f"⬇️ Descargar CSV (p{page_num}-t{table_index})",
                    data=csv,
                    file_name=f"tabla_p{page_num}_t{table_index}.csv",
                    mime="text/csv",
                    key=f"csv_{page_num}_{table_index}"
                )

                # --- FORMATO EXCEL ---
                excel_buffer = BytesIO()
                with pd.ExcelWriter(excel_buffer, engine="xlsxwriter") as writer:
                    df_sel.to_excel(writer, index=False, sheet_name="Hoja1")
                excel_buffer.seek(0)
                st.download_button(
                    f"⬇️ Descargar Excel (p{page_num}-t{table_index})",
                    data=excel_buffer,
                    file_name=f"tabla_p{page_num}_t{table_index}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"xlsx_{page_num}_{table_index}"
                )

                # --- FORMATO JSON ---
                json_data = df_sel.to_json(orient="records", force_ascii=False, indent=2)
                st.download_button(
                    f"⬇️ Descargar JSON (p{page_num}-t{table_index})",
                    data=json_data,
                    file_name=f"tabla_p{page_num}_t{table_index}.json",
                    mime="application/json",
                    key=f"json_{page_num}_{table_index}"
                )

                # --- FORMATO XML ---
                xml_data = dataframe_to_xml(df_sel)
                st.download_button(
                    f"⬇️ Descargar XML (p{page_num}-t{table_index})",
                    data=xml_data,
                    file_name=f"tabla_p{page_num}_t{table_index}.xml",
                    mime="application/xml",
                    key=f"xml_{page_num}_{table_index}"
                )

                # --- FORMATO BASE DE DATOS (SQLite dump) ---
                db_bytes = dataframe_to_db(df_sel)
                st.download_button(
                    f"⬇️ Descargar Base de Datos (p{page_num}-t{table_index})",
                    data=db_bytes,
                    file_name=f"tabla_p{page_num}_t{table_index}.sql",
                    mime="application/x-sqlite3",
                    key=f"db_{page_num}_{table_index}"
                )
