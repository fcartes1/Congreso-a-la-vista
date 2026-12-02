# Congreso a la Vista

Una app gratuita para saber qué hacen las diputadas, diputados, senadoras y senadores de Chile.

Escribes tu comuna y ves quiénes te representan.
También ves cómo votaron.

Los textos están escritos en lectura fácil.

## Qué hace este repositorio

- **index.html** es la app. Es una sola página web.
- **data/** guarda los datos. La app los lee al abrirse.
- **scripts/actualizar.py** es el programa que trae los datos nuevos.
- **.github/workflows/actualizar.yml** es la tarea automática. Corre todos los días.
- **tests/** tiene pruebas del programa.

## Cómo funciona la actualización diaria

1. Cada mañana, GitHub ejecuta el programa.
2. El programa lee los datos abiertos de la Cámara y del Senado.
3. Revisa que cada lista de votos sume igual que el total oficial.
4. Trae los nombres de los proyectos, quién los firmó y si es moción o mensaje (data/proyectos.json).
5. Trae la asistencia a la Sala de la Cámara (data/asistencia.json).
6. Guarda los datos nuevos en la carpeta data.
7. GitHub publica la app con los datos al día.

Si una fuente falla, el programa no borra nada.
Se quedan los datos del día anterior.

## Cómo publicar la app (se hace una sola vez)

1. Entra a tu repositorio en GitHub.
2. Toca **Settings**.
3. En el menú, toca **Pages**.
4. En **Source**, elige **GitHub Actions**.
5. Toca **Actions** arriba.
6. Elige **Actualizar datos y publicar**.
7. Toca **Run workflow**.

La primera vez puede tardar hasta 1 hora.
El programa tiene que leer todas las votaciones desde marzo de 2026.

Cuando termine, la app queda en:
`https://TU-USUARIO.github.io/congreso-a-la-vista/`

## Si algo falla

1. Abre **Actions** y toca la ejecución con una cruz roja.
2. Copia el mensaje de error.
3. El archivo **data/meta.json** también dice qué parte falló.

## Votaciones importantes

Las votaciones explicadas en lectura fácil están en **data/destacadas.json**.
Cada una tiene un título, una explicación corta, las fuentes y el voto de cada persona.
Para agregar una, copia una existente y cambia los datos.
Revisa siempre que los votos sumen igual que el total oficial.

## Probar en tu computador

```
python3 -m unittest discover -s tests
python3 scripts/actualizar.py
python3 -m http.server 8000
```

Después abre `http://localhost:8000` en el navegador.

## Reglas de la app

- Todas las personas aparecen de la misma forma.
- No hay notas ni rankings.
- Cada dato dice de dónde viene.
- No hay publicidad, cuentas ni rastreo.

## Fuentes

- Datos abiertos de la Cámara de Diputadas y Diputados: opendata.camara.cl
- Datos abiertos del Senado: tramitacion.senado.cl/wspublico
- Votaciones importantes: VotoVisible, CNN Chile y BioBioChile, revisadas con los totales oficiales.
- Recomendaciones de lectura fácil: CEDETi UC.

## Videos de 1 minuto

Hay un video vertical por cada parlamentario. Todos usan la misma plantilla y solo datos de la carpeta data.

Para crearlos:

1. Entra a la pestaña **Actions**.
2. Elige **Crear videos de 1 minuto** y toca **Run workflow**.
3. Escribe `todas`, o los códigos de las personas separados por espacios.
4. Al terminar, baja el archivo **videos** que aparece al final de esa ejecución.

También se pueden crear en un computador con `python3 video/generar_video.py luis-malla-valenzuela`.
Necesita Python, Pillow y ffmpeg. La letra es Fira Sans (licencia libre OFL, incluida en video/fuentes).
