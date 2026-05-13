import pandas as pd
from bs4 import BeautifulSoup, Comment
import os
import io
import time
import undetected_chromedriver as uc

def clean_fbref_columns(df):
    """Limpia encabezados multinivel de FBref"""
    if isinstance(df.columns, pd.MultiIndex):
        new_columns = []
        for col in df.columns:
            clean_col = [c for c in col if not c.startswith('Unnamed')]
            new_columns.append('_'.join(clean_col).strip())
        df.columns = new_columns
    return df

def scrape_standard_stats(driver, url, season_name):
    print(f"\n--- Extrayendo tabla 'stats_standard_combined' para {season_name} ---")
    print(f"URL: {url}")

    try:
        driver.get(url)
        print("\n" + "="*50)
        print("⏸️  NAVEGADOR PAUSADO ⏸️")
        print("Resuelve Cloudflare si aparece y espera que cargue la página.")
        print("="*50)
        while True:
            respuesta = input("👉 Ingresa 'y' y presiona ENTER: ").strip().lower()
            if respuesta == 'y':
                break
        html_content = driver.page_source
    except Exception as e:
        print(f"⚠️ Error al navegar: {e}")
        return

    soup = BeautifulSoup(html_content, 'html.parser')

    # 1. Descomentar todas las tablas ocultas en comentarios
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if '<table' in comment:
            try:
                table_soup = BeautifulSoup(comment, 'html.parser')
                comment.replace_with(table_soup)
            except:
                pass

    # 2. Buscar la tabla
    table = soup.find('table', id='stats_standard_combined')
    if not table:
        print("❌ No se encontró la tabla con id='stats_standard_combined'")
        # Mostrar ids de tablas disponibles para depuración
        available = [t.get('id') for t in soup.find_all('table') if t.get('id')]
        print(f"IDs disponibles: {available}")
        
        # Opcional: Buscar alguna tabla que empiece por stats_standard
        fallback_table = soup.find('table', id=lambda x: x and str(x).startswith('stats_standard'))
        if fallback_table:
            print(f"✅ Se usará tabla alternativa: {fallback_table.get('id')}")
            table = fallback_table
        else:
            return

    print("✅ Tabla encontrada. Extrayendo datos...")

    try:
        # Convertir tabla HTML a DataFrame
        df = pd.read_html(io.StringIO(str(table)))[0]
        df = clean_fbref_columns(df)

        # Eliminar filas vacías
        df = df.dropna(how='all')
        
        # Eliminar filas intercaladas que solo repiten los encabezados
        if 'Player' in df.columns:
            df = df[df['Player'] != 'Player']

        # Guardar CSV
        output_file = f"stats_standard_{season_name}.csv"
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"✅ Datos guardados en: {output_file}")
        print(f"📊 Dimensiones: {df.shape[0]} filas, {df.shape[1]} columnas")
        
    except Exception as e:
        print(f"❌ Error al procesar la tabla: {e}")

if __name__ == "__main__":
    temporadas = {
        "2019-2020": "https://fbref.com/en/squads/53a2f082/2019-2020/Real-Madrid-Stats",
        "2020-2021": "https://fbref.com/en/squads/53a2f082/2020-2021/Real-Madrid-Stats",
        "2021-2022": "https://fbref.com/en/squads/53a2f082/2021-2022/Real-Madrid-Stats",
        "2022-2023": "https://fbref.com/en/squads/53a2f082/2022-2023/Real-Madrid-Stats",
        "2023-2024": "https://fbref.com/en/squads/53a2f082/2023-2024/Real-Madrid-Stats"
    }

    print("Iniciando navegador...")
    options = uc.ChromeOptions()
    driver = uc.Chrome(options=options)

    try:
        for season, url in temporadas.items():
            scrape_standard_stats(driver, url, season)
            if season != list(temporadas.keys())[-1]:
                print("\n⏳ Esperando 10 segundos antes de la siguiente temporada...")
                time.sleep(10)
                driver.delete_all_cookies()
    except KeyboardInterrupt:
        print("\n⚠️ Proceso interrumpido por el usuario.")
    finally:
        driver.quit()
        print("🎉 Proceso finalizado.")