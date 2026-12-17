# Organizador Windows

Aplicación de escritorio local en español para Windows 10/11 de 64 bits. Analiza carpetas vacías, previsualiza la organización de archivos por año y tipo, busca archivos, calcula tamaños, detecta duplicados SHA-256 y mantiene un historial con opción para deshacer.

## Requisitos

- Python 3.10 o posterior para ejecutar desde el código fuente.
- Windows 10/11 de 64 bits.
- Los paquetes listados en `requirements.txt`.

La aplicación no necesita Internet una vez instaladas sus dependencias. Puede trabajar con carpetas locales, unidades montadas y carpetas sincronizadas por Google Drive para escritorio, OneDrive, Dropbox u otros clientes. Para Google Drive, instale e inicie sesión en Google Drive para escritorio y elija una carpeta disponible en el Explorador (Mi unidad transmitida o duplicada). No se conecta directamente a carpetas web.

El cliente de nube debe mantener la unidad/carpeta montada y permitir el acceso al usuario de Windows. Los archivos transmitidos pueden descargarse al leerlos; las operaciones sobre archivos sin conexión, bloqueados o no autorizados mostrarán el error informado por Windows o por el cliente de nube. La aplicación no intenta saltarse esos permisos. No se recomienda ejecutarla como administrador: las rutas a Windows y a programas se excluyen deliberadamente.

## Ejecutar desde el código fuente

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

## Pruebas

```powershell
python -m unittest discover -s tests -v
```

Las pruebas usan directorios temporales; no operan sobre carpetas reales del usuario.

## Crear el ejecutable

En Windows, con las dependencias instaladas:

```powershell
pyinstaller --clean --noconfirm OrganizadorWindows.spec
```

El ejecutable independiente se genera en `dist\OrganizadorWindows.exe`; no requiere que Python esté instalado en el equipo destino. El archivo `.spec` utiliza el icono personalizado de `assets\organizador.ico`. Para compilar el instalador opcional, abra `installer.iss` con Inno Setup después de generar el ejecutable.

## Instalar desde PowerShell

En PowerShell, puedes instalar y abrir la versión publicada ejecutando:

```powershell
irm https://raw.githubusercontent.com/deivis1998/orgraznizador_Carpeta/main/install.ps1 | iex
```

El script descarga el ejecutable a `%LOCALAPPDATA%\Programs\OrganizadorWindows`, comprueba su SHA-256 antes de instalarlo, agrega esa carpeta al `PATH` del usuario y abre la aplicación. Después, puedes iniciarla desde PowerShell con `organizador`. No requiere permisos de administrador. Como `irm | iex` ejecuta un script remoto, úsalo solo si confías en el repositorio; también puedes descargar `install.ps1` y revisarlo antes de ejecutarlo.

## Uso y protecciones

- Seleccione una carpeta o unidad desde **Carpetas vacías**. Solo se listan carpetas sin ningún elemento. La eliminación solicita confirmación y usa `rmdir`, nunca una eliminación recursiva.
- En **Organizar archivos**, analice primero; inspeccione y seleccione destinos antes de confirmar. Se mueve el archivo, no se elimina. Se puede organizar por fecha de modificación o creación, creando primero una carpeta por año y luego una carpeta por mes, por ejemplo `2024\05 - Mayo\Documentos`. La separación por categoría es opcional. Los nombres repetidos reciben un sufijo y nunca se sobrescriben.
- En **Eliminar por fecha**, filtre la búsqueda para mostrar archivos y carpetas, solo archivos o solo carpetas; defina un rango inclusivo, elija fecha de creación o modificación, analice y marque manualmente los elementos. La confirmación envía los elementos a la Papelera de Windows; una carpeta seleccionada incluye todo su contenido aunque los elementos internos tengan otras fechas. No se envían carpetas que contengan elementos ocultos, del sistema o enlaces simbólicos.
- La copia de seguridad es opcional; su ubicación debe estar fuera de la carpeta de origen.
- En **Organizar archivos**, use **Deshacer última organización** para devolver los archivos a sus ubicaciones originales. En **Historial**, también puede seleccionar una operación y usar **Deshacer** para restaurar archivos o recrear carpetas vacías. Si el nombre original está ocupado, se usa un nombre alternativo. Vaciar el historial borra también la opción de deshacer.
- Carpetas de Windows, de programas instalados, elementos ocultos y elementos de sistema se omiten. Se aceptan las carpetas sincronizadas y unidades montadas de proveedores de nube; las carpetas inaccesibles generan avisos con el error de acceso.
- Las operaciones se registran localmente en `%LOCALAPPDATA%\OrganizadorWindows`.

La aplicación no cambia archivos sin una acción confirmada. La creación de carpetas de destino y las copias de seguridad solo ocurren al confirmar la organización.
