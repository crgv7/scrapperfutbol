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

def scrape_lineups(driver, url, match_date, opponent):
    """Visita el Match Report y extrae las alineaciones"""
    print(f"  -> Extrayendo alineaciones de: {url}")
    try:
        driver.get(url)
        time.sleep(4) # Esperar a que cargue la página
        html_content = driver.page_source
        soup = BeautifulSoup(html_content, 'html.parser')
        
        lineups_data = []
        
        # Las alineaciones están en divs con class 'lineup'
        lineup_divs = soup.find_all('div', class_='lineup')
        for div in lineup_divs:
            table = div.find('table')
            if not table:
                continue
            
            # El primer tr th tiene el nombre del equipo y la formación
            team_header = table.find('tr').find('th')
            team_name_raw = team_header.get_text(strip=True) if team_header else "Desconocido"
            team_name = team_name_raw.split('(')[0].strip() # 'Real Madrid (4-3-3)' -> 'Real Madrid'
            
            is_starter = True
            
            for tr in table.find_all('tr')[1:]: # Omitir la primera fila (header del equipo)
                th = tr.find('th')
                if th and 'Bench' in th.get_text():
                    is_starter = False
                    continue
                
                tds = tr.find_all('td')
                if len(tds) >= 2:
                    player_name = tds[1].get_text(strip=True)
                    a_tag = tds[1].find('a')
                    if a_tag:
                        player_name = a_tag.get_text(strip=True)
                    
                    lineups_data.append({
                        'Match_Date': match_date,
                        'Opponent': opponent,
                        'Team': team_name,
                        'Player_Name': player_name,
                        'Is_Starter': is_starter,
                        'Match_URL': url
                    })
                    
        return lineups_data
    except Exception as e:
        print(f"  ⚠️ Error al extraer alineación: {e}")
        return []

def scrape_matchlogs(driver, url, season_name):
    print(f"\n--- Extrayendo tabla 'matchlogs_for' para {season_name} ---")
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

    # 2. Buscar la tabla con id='matchlogs_for'
    table = soup.find('table', id='matchlogs_for')
    if not table:
        print("❌ No se encontró la tabla con id='matchlogs_for'")
        # Mostrar ids de tablas disponibles para depuración
        available = [t.get('id') for t in soup.find_all('table') if t.get('id')]
        print(f"IDs disponibles: {available}")
        return

    print("✅ Tabla 'matchlogs_for' encontrada. Extrayendo datos...")

    try:
        # Extraer URLs de Match Report antes de pasarlo a Pandas
        url_map = {}
        tbody = table.find('tbody')
        if tbody:
            for tr in tbody.find_all('tr'):
                date_th = tr.find('th', {'data-stat': 'date'})
                match_report_td = tr.find('td', {'data-stat': 'match_report'})
                if date_th and match_report_td:
                    date_text = date_th.get_text(strip=True)
                    a_tag = match_report_td.find('a')
                    if a_tag and a_tag.has_attr('href'):
                        href = a_tag['href']
                        if href.startswith('/'):
                            href = "https://fbref.com" + href
                        url_map[date_text] = href

        # Convertir tabla HTML a DataFrame
        df = pd.read_html(io.StringIO(str(table)))[0]
        df = clean_fbref_columns(df)

        # Mapear URLs a una nueva columna (Match_Report_URL)
        if 'Date' in df.columns:
            df['Match_Report_URL'] = df['Date'].map(url_map)


        # Eliminar filas vacías o repetidas de encabezado si existen
        df = df.dropna(how='all')
        # Si la primera fila contiene valores idénticos a los encabezados, se elimina
        if len(df) > 0 and df.iloc[0].equals(df.columns):
            df = df.iloc[1:]

        # Guardar CSV en el directorio raíz
        output_file = f"matchlogs_for_{season_name}.csv"
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"✅ Datos guardados en: {output_file}")
        print(f"📊 Dimensiones: {df.shape[0]} filas, {df.shape[1]} columnas")
        
        # --- NUEVO: Extraer alineaciones de cada partido ---
        print("\n--- Extrayendo alineaciones para cada partido ---")
        all_lineups = []
        
        for index, row in df.iterrows():
            match_url = row.get('Match_Report_URL')
            match_date = row.get('Date')
            opponent = row.get('Opponent')
            
            # Solo extraer si hay URL y el partido ya se jugó
            if pd.notna(match_url) and str(match_url).startswith('http'):
                lineups = scrape_lineups(driver, match_url, match_date, opponent)
                all_lineups.extend(lineups)
                time.sleep(4) # Pausa amigable entre peticiones para evitar bloqueos
                
        if all_lineups:
            lineups_df = pd.DataFrame(all_lineups)
            lineups_file = f"lineups_{season_name}.csv"
            lineups_df.to_csv(lineups_file, index=False, encoding='utf-8-sig')
            print(f"✅ Alineaciones guardadas en: {lineups_file} ({len(lineups_df)} registros)")

        
    except Exception as e:
        print(f"❌ Error al procesar la tabla: {e}")

if __name__ == "__main__":
    temporadas = {
        "2024-2025": "https://fbref.com/en/squads/53a2f082/2024-2025/Real-Madrid-Stats",
        "2025-2026": "https://fbref.com/en/squads/53a2f082/2025-2026/Real-Madrid-Stats"
    }

    print("Iniciando navegador...")
    options = uc.ChromeOptions()
    driver = uc.Chrome(options=options)

    try:
        for season, url in temporadas.items():
            scrape_matchlogs(driver, url, season)
            if season != list(temporadas.keys())[-1]:
                print("\n⏳ Esperando 10 segundos antes de la siguiente temporada...")
                time.sleep(10)
                driver.delete_all_cookies()
    except KeyboardInterrupt:
        print("\n⚠️ Proceso interrumpido por el usuario.")
    finally:
        driver.quit()
        print("🎉 Proceso finalizado.")