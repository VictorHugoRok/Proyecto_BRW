# Tecnologías y funcionamiento de BRW

Este proyecto permite buscar en un índice de Apache Solr que
se alimenta con páginas rastreadas, archivos importados y un corpus de demostración.

Integrantes:

| Nombre | Foto |
|--------|------|
| Ek Raigoza Carlos Roberto | ![foto](https://github.com/CarlosEkRaigoza/BRIW-2026/raw/main/fotos/Carlos_E.png) |
| Johnson Dorantes Tyrone Julian | ![foto](https://github.com/CarlosEkRaigoza/BRIW-2026/raw/main/fotos/Tyron_J.jpeg) |
| Rosado Koyoc Victor Hugo | ![foto](https://github.com/CarlosEkRaigoza/BRIW-2026/raw/main/fotos/Victor_R.jpeg) |


## 1. Tecnologías

| Tecnología | Uso en el proyecto |
|---|---|
| Angular y TypeScript | Construyen la interfaz de búsqueda y el panel de administración. |
| Nginx | Sirve la aplicación web y reenvía las solicitudes `/api` al backend. |
| FastAPI y Python | Exponen la API de búsqueda y administración, validan consultas y coordinan rastreos e importaciones. |
| Apache Solr | Mantiene el índice, ejecuta las búsquedas y proporciona puntuación, facetas, sugerencias y resaltado. |
| Apache Tika | Extrae texto de archivos PDF, DOCX, XLSX y PPTX antes de indexarlos. |
| Scrapy | Descarga y procesa las páginas web solicitadas desde el panel. |
| SQLite | Guarda el historial y estado de los trabajos de rastreo. No almacena los documentos del buscador. |
| Docker Compose | Inicia y conecta los servicios, configura sus redes y conserva los datos en volúmenes. |

El frontend se publica en `http://127.0.0.1:8080`. Solr y Tika se comunican con
el backend dentro de la red de Docker y no necesitan exponerse directamente al navegador.

## 2. Cómo funciona el buscador

1. La interfaz envía la consulta y los filtros seleccionados a la API de FastAPI.
2. La API valida y transforma la consulta. Admite operadores `AND`, `OR` y `NOT`,
   paréntesis y frases entre comillas; los términos consecutivos se combinan con `AND`.
3. Solr analiza el texto en español: normaliza mayúsculas y vocales acentuadas,
   conserva la distinción de la `ñ`, aplica palabras vacías y derivación lingüística.
   También puede expandir sinónimos.
4. Solr busca en título, palabras clave, descripción y contenido. Los campos tienen
   pesos distintos para que, por ejemplo, una coincidencia en el título influya más
   en la relevancia que una coincidencia en el contenido. Los resultados se ordenan
   con BM25.
5. La API devuelve resultados paginados, fragmentos con términos resaltados y
   facetas para filtrar por dominio, categoría, idioma, tipo y fecha.

## 3. Cómo funciona el crawler

1. Desde **Administración → Rastreo**, se envía una URL semilla con límites de páginas
   y profundidad. FastAPI registra el trabajo y ejecuta Scrapy.
2. El crawler consulta `robots.txt` antes de rastrear, hace solicitudes de forma
   secuencial y limita el tamaño y el tiempo de descarga.
3. Solo sigue enlaces del mismo origen y dentro de la ruta de la semilla. Respeta los
   límites elegidos, no sigue redirecciones y restringe las conexiones a direcciones
   públicas.
4. De las respuestas HTML extrae el título, ciertos metadatos y el texto principal
   (`main` o `article`; si no existen, usa `body`), omitiendo elementos como scripts,
   estilos y navegación.
5. FastAPI indexa en Solr las páginas con contenido útil. SQLite conserva el estado,
   el número de documentos, las exclusiones de `robots.txt` y los errores del trabajo.
