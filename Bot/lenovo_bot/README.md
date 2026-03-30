# Lenovo Warranty Telegram Bot

Bot de Telegram para consultar garantía de equipos Lenovo por número de serie, validar si cumple mínimo 5 años y guardar resultados en Excel o Google Sheets.

## Estructura

lenovo_bot/
- main.py
- bot/
  - telegram_bot.py
  - handlers.py
- services/
  - scraper.py
  - warranty_checker.py
- storage/
  - excel_handler.py
  - sheets_handler.py
- config/
  - settings.py
- .env
- requirements.txt
- README.md

## Requisitos

- Python 3.10+
- Token de bot de Telegram
- Navegador Chromium para Playwright

## Paso a paso

1. Crear y activar entorno virtual

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Instalar dependencias

```powershell
pip install -r requirements.txt
python -m playwright install chromium
```

3. Crear bot en Telegram con BotFather

- En Telegram, abrir `@BotFather`
- Ejecutar `/newbot`
- Definir nombre y username del bot
- Copiar el token generado

4. Configurar variables en `.env`

- `TELEGRAM_BOT_TOKEN=TU_TOKEN`
- Elegir storage:
  - `STORAGE_BACKEND=excel` para Excel local
  - `STORAGE_BACKEND=sheets` para Google Sheets
  - `STORAGE_BACKEND=both` para ambos

5. Configurar Google Sheets (opcional)

Solo si `STORAGE_BACKEND` incluye `sheets`:

- Crear proyecto en Google Cloud
- Habilitar Google Sheets API
- Crear Service Account
- Descargar JSON de credenciales
- Guardar el archivo en la raíz del proyecto
- Configurar en `.env`:
  - `SHEETS_ENABLED=true`
  - `GOOGLE_SERVICE_ACCOUNT_FILE=google-service-account.json`
  - `GOOGLE_SHEET_NAME=Lenovo Warranty Logs`

## Ejecutar

```powershell
python main.py
```

## Uso del bot

- Enviar `/start`
- Enviar uno o múltiples seriales en el mismo mensaje
- Separadores permitidos: espacios, comas, punto y coma o salto de línea

Ejemplo:

```text
PF123ABC, PF456DEF
PF789GHI
```

Respuesta esperada por serial:

```text
Serial: PF123ABC
Inicio: 2023-05-10
Garantía válida hasta: 2028-05-10
Cumple 5 años: Sí
```

## Datos guardados

- serial_number
- start_date
- end_date
- warranty_years
- meets_5_years
- checked_at

## Notas de operación

- Validación de serial vacío incluida
- Validación de duplicados incluida
- Timeout configurable (`BROWSER_TIMEOUT_MS`)
- Logging en consola para monitoreo
- Si falla Google Sheets, revisar permisos y archivo de credenciales
